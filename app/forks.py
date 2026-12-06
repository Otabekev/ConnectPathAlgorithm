"""Fork permissions and additive materialization of authorized snapshots."""
import logging
import sqlite3

from fastapi import HTTPException

from app.import_csv import optional_linkedin_url, parse_import
from app.personal import merge_records, prune_relationships, record_fork_profile, restore_fork_profiles, settings

logger = logging.getLogger(__name__)

SCOPE = "Shareable direct LinkedIn connections (name, company, position and profile URL)"


def authorize_import(conn, draft, account):
    if draft.kind != "linkedin":
        raise ValueError("Only your own LinkedIn connections export can be shared")
    owner = conn.execute("SELECT profile_url FROM profiles WHERE id = ?", (draft.owner_id,)).fetchone()
    if owner is None or owner[0] != account["linkedin_url"]:
        raise ValueError("Select your account profile as the contributor for a shareable export")
    people, _, _, _ = parse_import(draft.kind, draft.people_csv, draft.edges_csv)
    for person in people:
        url = optional_linkedin_url(person["profile_url"] or "")
        if url and url != account["linkedin_url"]:
            conn.execute(
                "INSERT INTO shareable_connections VALUES (?,?,?,?) ON CONFLICT(url) "
                "DO UPDATE SET name=excluded.name, company=excluded.company, position=excluded.position",
                (url, person["name"], person["company"], person["position"]),
            )
    conn.execute("UPDATE share_version SET version = version + 1")


def find_member(accounts, store, account, person_id):
    with store.connect() as conn:
        profile = conn.execute("SELECT profile_url FROM profiles WHERE id = ?", (person_id,)).fetchone()
        if profile is None:
            raise HTTPException(404, "Unknown network profile")
        url = optional_linkedin_url(profile["profile_url"] or "")
    if not url or url == account["linkedin_url"]:
        return None
    with accounts.connect() as conn:
        return conn.execute(
            "SELECT id, EXISTS (SELECT 1 FROM account_links WHERE viewer = ? AND member = a.id) AS linked, "
            "(SELECT CASE WHEN m.request_id IS NOT NULL THEN 'removed' WHEN r.request_id IS NOT NULL THEN 'revoked' ELSE f.status END "
            "FROM fork_requests f LEFT JOIN fork_revocations r ON r.request_id=f.id LEFT JOIN fork_removals m ON m.request_id=f.id "
            "WHERE f.requester=? AND f.recipient=a.id ORDER BY f.id DESC LIMIT 1) AS status "
            "FROM accounts a WHERE linkedin_url = ?", (account["id"], account["id"], url),
        ).fetchone()


def sync(accounts, viewer, request_id=None):
    store = accounts.store(viewer)
    # Acquire the permission lock before any graph writes. An in-flight sync
    # either finishes before revocation or sees the revocation and skips it.
    with accounts.connect(write=True) as conn:
        forks = conn.execute(
            "SELECT f.id, a.id AS contributor_id, a.name, a.linkedin_url, r.request_id AS revoked "
            "FROM fork_requests f JOIN accounts a ON a.id=f.recipient "
            "LEFT JOIN fork_revocations r ON r.request_id=f.id "
            "WHERE f.requester=? AND f.status='approved' ORDER BY f.id",
            (viewer,),
        ).fetchall()
        active = [fork for fork in forks if fork["revoked"] is None]
        revoked = [fork["id"] for fork in forks if fork["revoked"] is not None]
        if not forks:
            if request_id is not None:
                raise HTTPException(404, "Approved fork not found")
            return
        initialize_provenance(store)
        # Rebuild retained grants before purging historical shared-only profiles.
        # A manual sync also reconciles revocations elsewhere in the same graph.
        for fork in active:
            materialize(accounts, store, fork)
        if revoked:
            purge_revoked(store, revoked)
        if request_id is not None and not any(fork["id"] == request_id for fork in active):
            raise HTTPException(404, "Approved fork not found")


def initialize_provenance(store):
    with store.connect() as conn:
        if conn.execute("SELECT 1 FROM fork_provenance_initialized").fetchone():
            return
    with store.connect(write=True) as conn:
        # Older copies recorded edge provenance but did not tag copied profiles.
        # Keep profiles backed by independent relationship or dataset evidence.
        conn.execute("""
            INSERT OR IGNORE INTO fork_only_profiles
            SELECT p.id FROM profiles p
            WHERE (EXISTS (
                SELECT 1 FROM evidence e WHERE e.origin LIKE 'fork:%'
                AND (e.source=p.id OR e.target=p.id)
            ) OR EXISTS (SELECT 1 FROM fork_sync s WHERE s.hub_id=p.id))
            AND NOT EXISTS (
                SELECT 1 FROM evidence e WHERE e.origin NOT LIKE 'fork:%'
                AND (e.source=p.id OR e.target=p.id)
            )
            AND NOT EXISTS (SELECT 1 FROM identities i WHERE i.person_id=p.id)
            AND NOT EXISTS (SELECT 1 FROM settings s WHERE s.owner_id=p.id)
        """)
        conn.execute("INSERT INTO fork_provenance_initialized VALUES (1)")


def purge_revoked(store, request_ids):
    with store.connect() as conn:
        applied = [request_id for request_id in request_ids if conn.execute(
            "SELECT 1 FROM fork_sync WHERE request_id=?", (request_id,),
        ).fetchone()]
    if not applied:
        return
    with store.connect(write=True) as conn:
        for request_id in applied:
            origin = f"fork:{request_id}"
            edges = conn.execute("SELECT source,target FROM evidence WHERE origin=?", (origin,)).fetchall()
            conn.execute("DELETE FROM evidence WHERE origin=?", (origin,))
            prune_relationships(conn, edges)
            conn.execute("DELETE FROM fork_profile_details WHERE request_id=?", (request_id,))
            conn.execute("DELETE FROM fork_sync WHERE request_id=?", (request_id,))

        conn.execute("""
            DELETE FROM profiles
            WHERE id IN (SELECT person_id FROM fork_only_profiles)
            AND NOT EXISTS (SELECT 1 FROM fork_profile_details d WHERE d.person_id=profiles.id)
        """)
        restore_fork_profiles(conn)


def materialize(accounts, store, fork):
    with accounts.store(fork["contributor_id"]).connect() as source:
        version = source.execute("SELECT version FROM share_version").fetchone()[0]
        with store.connect() as target:
            saved = target.execute(
                "SELECT s.version,s.hub_id FROM fork_sync s JOIN fork_profile_details d "
                "ON d.request_id=s.request_id AND d.person_id=s.hub_id WHERE s.request_id=?",
                (fork["id"],),
            ).fetchone()
        if saved and saved["version"] >= version and saved["hub_id"] is not None:
            return
        contacts = source.execute("SELECT * FROM shareable_connections ORDER BY url").fetchall()

    with store.connect(write=True) as target:
        hub = target.execute("SELECT id FROM profiles WHERE profile_url=?", (fork["linkedin_url"],)).fetchone()
        if hub is None:
            # A user can delete their local copy of a profile. Recreate only the
            # contributor profile, with no inferred edge to the network owner.
            hub_id = target.execute("INSERT INTO profiles(name,profile_url) VALUES (?,?)",
                                    (fork["name"], fork["linkedin_url"])).lastrowid
            target.execute("INSERT INTO fork_only_profiles VALUES (?)", (hub_id,))
        else:
            hub_id = hub["id"]
        record_fork_profile(target, fork["id"], hub_id, fork["name"])
        owner_id = settings(target)["owner_id"]
        owner_url = target.execute("SELECT profile_url FROM profiles WHERE id=?", (owner_id,)).fetchone()
        people = [
            {"key": str(row), "row": row, "name": contact["name"], "company": contact["company"],
             "position": contact["position"], "profile_url": contact["url"], "connected_on": None}
            for row, contact in enumerate(contacts, 1)
            if not owner_url or contact["url"] != owner_url[0]
        ]
        origin = f"fork:{fork['id']}"
        report = merge_records(target, "linkedin", None, (people, [], {}, []), None, hub_id, fork_id=fork["id"])
        if report["errors"]:
            raise ValueError("A shared profile could not be merged")
        count = target.execute("SELECT COUNT(*) FROM evidence WHERE origin=?", (origin,)).fetchone()[0]
        target.execute(
            "INSERT INTO fork_sync(request_id,version,hub_id,connection_count) VALUES (?,?,?,?) "
            "ON CONFLICT(request_id) DO UPDATE SET version=excluded.version, hub_id=excluded.hub_id, "
            "connection_count=excluded.connection_count, synced_at=CURRENT_TIMESTAMP",
            (fork["id"], version, hub_id, count),
        )


def publish(accounts, contributor):
    with accounts.connect() as conn:
        forks = conn.execute(
            "SELECT f.requester,f.id FROM fork_requests f LEFT JOIN fork_revocations r ON r.request_id=f.id "
            "WHERE f.recipient=? AND f.status='approved' AND r.request_id IS NULL",
            (contributor,),
        ).fetchall()
    for fork in forks:
        try:
            sync(accounts, fork["requester"])
        except (sqlite3.Error, ValueError):
            logger.exception("Fork %s could not sync. The next network read can retry.", fork["id"])
