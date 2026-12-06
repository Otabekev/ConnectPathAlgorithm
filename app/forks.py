"""Fork permissions and additive materialization of authorized snapshots."""
import logging
import sqlite3

from fastapi import HTTPException

from app.import_csv import optional_linkedin_url, parse_import
from app.personal import merge_records, settings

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
            "(SELECT status FROM fork_requests WHERE requester = ? AND recipient = a.id ORDER BY id DESC LIMIT 1) AS status "
            "FROM accounts a WHERE linkedin_url = ?", (account["id"], account["id"], url),
        ).fetchone()


def approved_forks(accounts, viewer, request_id=None):
    with accounts.connect() as conn:
        rows = conn.execute(
            "SELECT f.id, a.id AS contributor_id, a.name, a.linkedin_url FROM fork_requests f "
            "JOIN accounts a ON a.id=f.recipient WHERE f.requester=? AND f.status='approved' "
            "AND (? IS NULL OR f.id=?) ORDER BY f.id",
            (viewer, request_id, request_id),
        ).fetchall()
    return rows


def sync(accounts, viewer, request_id=None):
    forks = approved_forks(accounts, viewer, request_id)
    if request_id is not None and not forks:
        raise HTTPException(404, "Approved fork not found")
    store = accounts.store(viewer)
    for fork in forks:
        materialize(accounts, store, fork)


def materialize(accounts, store, fork):
    with accounts.store(fork["contributor_id"]).connect() as source:
        version = source.execute("SELECT version FROM share_version").fetchone()[0]
        with store.connect() as target:
            saved = target.execute("SELECT version,hub_id FROM fork_sync WHERE request_id=?", (fork["id"],)).fetchone()
        if saved and saved["version"] >= version and saved["hub_id"] is not None:
            return
        contacts = source.execute("SELECT * FROM shareable_connections ORDER BY url").fetchall()

    with store.connect(write=True) as target:
        saved = target.execute("SELECT version,hub_id FROM fork_sync WHERE request_id=?", (fork["id"],)).fetchone()
        if saved and saved["version"] >= version and saved["hub_id"] is not None:
            return
        hub = target.execute("SELECT id FROM profiles WHERE profile_url=?", (fork["linkedin_url"],)).fetchone()
        if hub is None:
            # A user can delete their local copy of a profile. Recreate only the
            # contributor profile, with no inferred edge to the network owner.
            hub_id = target.execute("INSERT INTO profiles(name,profile_url) VALUES (?,?)",
                                    (fork["name"], fork["linkedin_url"])).lastrowid
        else:
            hub_id = hub["id"]
        owner_id = settings(target)["owner_id"]
        owner_url = target.execute("SELECT profile_url FROM profiles WHERE id=?", (owner_id,)).fetchone()
        people = [
            {"key": str(row), "row": row, "name": contact["name"], "company": contact["company"],
             "position": contact["position"], "profile_url": contact["url"], "connected_on": None}
            for row, contact in enumerate(contacts, 1)
            if not owner_url or contact["url"] != owner_url[0]
        ]
        origin = f"fork:{fork['id']}"
        report = merge_records(target, "linkedin", None, (people, [], {}, []), None, hub_id, origin=origin)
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
            "SELECT requester,id FROM fork_requests WHERE recipient=? AND status='approved'",
            (contributor,),
        ).fetchall()
    for fork in forks:
        try:
            sync(accounts, fork["requester"], fork["id"])
        except (sqlite3.Error, ValueError):
            logger.exception("Fork %s could not sync. The next network read can retry.", fork["id"])
