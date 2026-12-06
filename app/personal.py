"""Local personal-network persistence and transactional import merging."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3
import unicodedata

from app.import_csv import DEFAULT_STRENGTH, parse_import
from app.network import NetworkService, _timed
from engine.bfs import bfs, bfs_route
from engine.db import get_connection
from engine.dfs import connected_components, dfs_routes
from engine.graph import COST_BASE, Graph, Person
from engine.merge_sort import merge_sort
from engine.paths import edge_key, make_route, rank_routes, reconstruct_path

ROOT = Path(__file__).resolve().parents[1]
PERSONAL_DB = ROOT / "private_network" / "network.db"
SCHEMA = (ROOT / "data" / "personal.sql").read_text(encoding="utf-8")


def _search_key(value):
    text = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join("".join(c if c.isalnum() or unicodedata.category(c).startswith("M") else " "
                            for c in text).split())


def _match_rank(value, query):
    text = _search_key(value)
    if text == query:
        return 0
    if text.startswith(query):
        return 1
    return 2 if query in text else 3


class PersonalStore:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def connect(self, *, write=False, preview=False):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = get_connection(self.path)
        try:
            conn.executescript(SCHEMA)
            conn.execute("BEGIN IMMEDIATE" if write or preview else "BEGIN")
            yield conn
            if write:
                conn.execute("UPDATE settings SET revision = revision + 1")
                conn.commit()
        finally:
            conn.close()

    def network(self):
        graph = Graph()
        with self.connect() as conn:
            owner = settings(conn)["owner_id"]
            for row in conn.execute("SELECT * FROM profiles ORDER BY id"):
                graph.add_person(Person(row["id"], row["name"], row["position"], row["company"]))
            for row in conn.execute("SELECT * FROM relationships ORDER BY source, target"):
                graph.add_connection(row["source"], row["target"], COST_BASE - 1)
        return PersonalNetwork(graph, owner)


class PersonalNetwork(NetworkService):
    def __init__(self, graph, owner):
        super().__init__(graph)
        self.default_source_id = owner

    def route_out(self, route):
        result = super().route_out(route)
        if result is not None:
            result["average_strength"] = None
        return result

    def routes(self, source, target, k, max_hops, max_routes):
        src, dst = self.require(source), self.require(target)
        shortest, t_bfs = _timed(bfs_route, self.graph, source, target)
        explored, t_dfs = _timed(dfs_routes, self.graph, source, target, max_hops, max_routes)
        ranked, t_sort = _timed(rank_routes, explored)
        alternatives = [route for route in ranked if shortest and route.path != shortest.path][:k]
        return {
            "source": self.person_out(source), "target": self.person_out(target),
            "reachable": shortest is not None,
            "message": ("Shortest route by number of known connections." if shortest else
                        f"No known route between {src.name} and {dst.name}."),
            "shortest": self.route_out(shortest), "strongest": None, "same_route": False,
            "alternatives": [self.route_out(route) for route in alternatives],
            "dfs": {"max_hops": max_hops, "max_routes": max_routes, "found": len(explored),
                    "truncated": len(explored) >= max_routes,
                    "routes": [self.route_out(route) for route in ranked]},
            "timings_ms": {"bfs": t_bfs, "dfs": t_dfs, "merge_sort": t_sort},
        }

    def search(self, source, query):
        self.require(source)
        hops, prev = bfs(self.graph, source)
        q = _search_key(query)
        scores = ((min(_match_rank(p.company, q), _match_rank(p.title, q)), p)
                  for p in self.graph.people.values() if q and p.id != source)
        matches = merge_sort(((rank, p) for rank, p in scores if rank < 3),
                             key=lambda item: (item[0], hops.get(item[1].id, float("inf")),
                                               item[1].name.casefold(), item[1].id))
        results = []
        for rank, (_, person) in enumerate(matches, 1):
            path = reconstruct_path(prev, source, person.id)
            distance = hops.get(person.id)
            results.append({"rank": rank, "person": self.person_out(person.id), "hops": distance,
                            "cost": distance, "reachable": path is not None,
                            "route": self.route_out(make_route(self.graph, path)) if path else None})
        return {"source": self.person_out(source), "query": query, "total": len(results),
                "reachable": sum(r["reachable"] for r in results), "results": results,
                "timings_ms": {}}

    def network(self, source=None):
        source = self.default_source_id if source is None else source
        result = super().network(source)
        result["stats"].update(
            components=len(connected_components(self.graph)),
            direct=sum(node["hops"] == 1 for node in result["nodes"]),
            indirect=sum((node["hops"] or 0) > 1 for node in result["nodes"]),
        )
        return result


def settings(conn):
    return conn.execute("SELECT owner_id, revision FROM settings").fetchone()


def require_person(conn, person_id):
    if conn.execute("SELECT 1 FROM profiles WHERE id = ?", (person_id,)).fetchone() is None:
        raise ValueError(f"Unknown person {person_id}")


def add_evidence(conn, a, b, origin, date=None, contributor=None):
    a, b = edge_key(a, b)
    existing = conn.execute(
        "SELECT 1 FROM relationships WHERE source = ? AND target = ?", (a, b)
    ).fetchone()
    if existing is None:
        conn.execute("INSERT INTO relationships VALUES (?, ?, ?, 1)", (a, b, DEFAULT_STRENGTH))
    conn.execute("INSERT OR IGNORE INTO evidence VALUES (?, ?, ?, ?)", (a, b, origin, date))
    if contributor is not None:
        conn.execute("INSERT OR IGNORE INTO evidence_contributors VALUES (?, ?, ?, ?)",
                     (a, b, origin, contributor))
    if date:
        conn.execute("UPDATE evidence SET connected_on = COALESCE(connected_on, ?) "
                     "WHERE source = ? AND target = ? AND origin = ?", (date, a, b, origin))
    return existing


def merge_import(conn, kind, dataset, people_csv, edges_csv, owner_key, owner_id):
    """Stage a merge on this transaction. The caller decides whether to commit."""
    parsed = parse_import(kind, people_csv, edges_csv)
    return merge_records(conn, kind, dataset, parsed, owner_key, owner_id)


def merge_records(conn, kind, dataset, parsed, owner_key, owner_id, *, origin=None):
    people, edges, missing, errors = parsed
    origin = origin or f"{kind}:{dataset}"
    linkedin = kind == "linkedin"
    if linkedin and owner_id is not None:
        require_person(conn, owner_id)
    resolved, dates = {}, {}
    duplicates, duplicate_edges, conflicts = [], 0, []
    for profile in people:
        key, url = profile["key"], profile["profile_url"]
        external = None if linkedin else conn.execute(
            "SELECT person_id FROM identities WHERE dataset = ? AND external_id = ?", (dataset, key)
        ).fetchone()
        by_url = conn.execute("SELECT id FROM profiles WHERE profile_url = ?", (url,)).fetchone() if url else None
        if external and by_url and external[0] != by_url[0]:
            errors.append(f"People row {profile['row']}: dataset ID and URL identify different profiles")
            continue
        match = external or by_url
        fields = ("company", "position", "profile_url")
        if match:
            person_id = match[0]
            old = conn.execute("SELECT * FROM profiles WHERE id = ?", (person_id,)).fetchone()
            if external and url and old["profile_url"] and url != old["profile_url"]:
                errors.append(f"People row {profile['row']}: dataset ID has a different saved profile URL")
                continue
            duplicates.append({"row": profile["row"], "name": profile["name"],
                               "reason": "dataset ID" if external else "profile URL"})
            for field in ("name", *fields):
                if old[field] and profile[field] and old[field] != profile[field]:
                    conflicts.append(f"People row {profile['row']}: kept saved {field}")
            conn.execute("UPDATE profiles SET company = COALESCE(company, ?), "
                         "position = COALESCE(position, ?), profile_url = COALESCE(profile_url, ?) WHERE id = ?",
                         tuple(profile[field] for field in fields) + (person_id,))
        else:
            person_id = conn.execute(
                "INSERT INTO profiles(name, company, position, profile_url) VALUES (?, ?, ?, ?)",
                (profile["name"], *(profile[field] for field in fields)),
            ).lastrowid
        if not linkedin:
            conn.execute("INSERT OR IGNORE INTO identities VALUES (?, ?, ?)", (dataset, key, person_id))
        resolved[key] = person_id
        dates[key] = profile["connected_on"]
    if linkedin:
        if owner_id is None:
            errors.append("Select the account owner's profile before importing LinkedIn connections")
        else:
            conn.execute("UPDATE settings SET owner_id = COALESCE(owner_id, ?)", (owner_id,))
            for key, person in resolved.items():
                if person == owner_id:
                    conflicts.append(f"People row {key}: skipped self-connection")
    elif owner_key:
        if owner_key not in resolved:
            errors.append("Starting person ID must identify a valid row in the people file")
        else:
            conn.execute("UPDATE settings SET owner_id = ?", (resolved[owner_key],))
    known = []
    if linkedin and owner_id is not None:
        known.extend((owner_id, person, dates[key])
                     for key, person in resolved.items() if person != owner_id)
    for a, b, row in edges:
        if a not in resolved or b not in resolved or resolved[a] == resolved[b]:
            errors.append(f"Relationships row {row}: endpoints must resolve to distinct valid profiles")
        else:
            known.append((resolved[a], resolved[b], None))
    for a, b, date in known:
        existing = add_evidence(conn, a, b, origin, date, contributor=owner_id if linkedin else None)
        if existing is not None:
            duplicate_edges += 1
    return {"valid_profiles": len(resolved), "valid_relationships": len(known),
            "duplicate_candidates": duplicates, "duplicate_relationships": duplicate_edges,
            "missing": missing,
            "invalid_rows": sum(error.startswith(("People row ", "Relationships row ")) for error in errors),
            "errors": errors, "conflicts": conflicts}
