"""
Load the demo network (hand-made core + generated people) into SQLite.

Usage (from the project root):
    .venv/Scripts/python load_seed.py

It rebuilds the database from scratch every run (drops + recreates tables),
inserts the 500-person network from data/network.py, then prints a summary
and a few sanity checks so we can confirm the data is correct.

This script is plumbing/data-loading, not an algorithm.
"""
from engine.db import DB_PATH, get_connection, reset_schema
from data.network import build_network


def normalize(a: int, b: int) -> tuple[int, int]:
    """Store each undirected edge once with the smaller id first (schema CHECK)."""
    return (a, b) if a < b else (b, a)


def load() -> None:
    """Rebuild the on-disk database (connectpath.db) from the seed file."""
    conn = get_connection()
    try:
        load_into(conn, verbose=True)
    finally:
        conn.close()


def load_into(conn, verbose: bool = False) -> None:
    """Load the demo network into an open connection (tests pass ':memory:')."""
    COMPANIES, PEOPLE, CONNECTIONS = build_network()
    reset_schema(conn)
    conn.executemany("INSERT INTO companies (id, name) VALUES (?, ?)", COMPANIES)
    conn.executemany(
        "INSERT INTO people (id, name, title, company_id) VALUES (?, ?, ?, ?)",
        PEOPLE,
    )
    edges = []
    seen = set()
    for idx, (a, b, strength) in enumerate(CONNECTIONS, start=1):
        if a == b:
            raise ValueError(f"self-loop in CONNECTIONS: person {a}")
        key = normalize(a, b)
        if key in seen:
            raise ValueError(f"duplicate connection: {key}")
        seen.add(key)
        edges.append((idx, key[0], key[1], strength))
    conn.executemany(
        "INSERT INTO connections (id, person_a_id, person_b_id, strength) "
        "VALUES (?, ?, ?, ?)",
        edges,
    )
    conn.commit()
    if verbose:
        summarize(conn)


def summarize(conn) -> None:
    def scalar(sql):
        return conn.execute(sql).fetchone()[0]

    print(f"Database built at: {DB_PATH}")
    print(f"  companies   : {scalar('SELECT COUNT(*) FROM companies')}")
    print(f"  people      : {scalar('SELECT COUNT(*) FROM people')}")
    print(f"  connections : {scalar('SELECT COUNT(*) FROM connections')}")

    print("\nMost connected people:")
    rows = conn.execute(
        """
        SELECT p.id, p.name, COUNT(c.id) AS degree
        FROM people p
        LEFT JOIN connections c
          ON p.id = c.person_a_id OR p.id = c.person_b_id
        GROUP BY p.id, p.name
        ORDER BY degree DESC, p.id
        """
    ).fetchall()
    for r in rows[:10]:
        flag = "  <-- isolated (no path)" if r["degree"] == 0 else ""
        print(f"  {r['id']:>2}  {r['name']:<14} {r['degree']}{flag}")

    print("\nSanity checks:")
    _check(conn, "Leo Martin (id 24) is isolated",
           "SELECT COUNT(*) FROM connections WHERE person_a_id=24 OR person_b_id=24", 0)
    _check(conn, "Tim Park (id 3) is well connected (>=5 links)",
           "SELECT COUNT(*) >= 5 FROM connections WHERE person_a_id=3 OR person_b_id=3", 1)
    _check(conn, "page-1 edge You-Ali has strength 3",
           "SELECT strength FROM connections WHERE person_a_id=1 AND person_b_id=2", 3)
    _check(conn, "all strengths within 1..10",
           "SELECT COUNT(*) FROM connections WHERE strength < 1 OR strength > 10", 0)


def _check(conn, label, sql, expected) -> None:
    got = conn.execute(sql).fetchone()[0]
    mark = "OK " if got == expected else "FAIL"
    print(f"  [{mark}] {label}  (got {got}, expected {expected})")


if __name__ == "__main__":
    load()
