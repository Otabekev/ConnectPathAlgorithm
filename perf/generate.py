"""
Generate LARGE random professional networks for the timing experiments.

These are the "larger generated networks" from the plan. They are used only to
measure SPEED; correctness is checked on the hand-made seed network and on
random graphs small enough for brute force (tests/).

Model (uniform attachment): people join one at a time, and each new person
connects to `degree` people who joined before them, chosen at random, with a
random strength 1..10.
  * The network is always CONNECTED: everyone links back to someone earlier.
    That matters for timing, because a search toward an unreachable person
    stops early and would make the algorithms look faster than they are.
  * E ~= degree * V, so the average person has about 2 * degree connections
    and E grows in proportion to V, as in a real sparse social network.
  * Early joiners collect more connections (mild "hubs"), as real networks do.
A fixed seed always produces the same network, so results are reproducible.

Usage, to write a database the app can run on:
    .venv/Scripts/python -m perf.generate --people 5000
    $env:CONNECTPATH_DB = "data/generated_5000.db"; .venv/Scripts/python -m uvicorn app.main:app

This is data generation (plumbing), not one of the graded algorithms.
"""
import argparse
import random
from pathlib import Path

from engine.db import PROJECT_ROOT, get_connection, reset_schema

FIRST_NAMES = [
    "Alex", "Amira", "Ben", "Carlos", "Chen", "Dana", "David", "Elif", "Emma", "Farid",
    "Grace", "Hassan", "Ines", "Ivan", "Jae", "Jonas", "Kemal", "Lara", "Leila", "Liam",
    "Maya", "Mehmet", "Mina", "Noah", "Olga", "Omar", "Priya", "Rafael", "Sofia", "Tariq",
    "Uma", "Victor", "Wei", "Yara", "Zane", "Zeynep",
]
LAST_NAMES = [
    "Ahmed", "Becker", "Costa", "Demir", "Evans", "Fischer", "Garcia", "Haddad", "Ito",
    "Jensen", "Khan", "Lee", "Moreau", "Novak", "Okafor", "Park", "Quinn", "Rossi",
    "Silva", "Tanaka", "Usman", "Varga", "Wang", "Xu", "Yilmaz", "Zhou",
]
TITLES = [
    "AI Engineer", "ML Engineer", "Data Scientist", "Software Engineer", "Backend Engineer",
    "Frontend Engineer", "Product Manager", "Engineering Manager", "Recruiter",
    "Research Scientist", "DevOps Engineer", "Security Engineer", "UX Designer", "CTO",
]
COMPANIES = [
    "Samsung", "Google", "Meta", "OpenAI", "Amazon", "Microsoft", "Apple", "NVIDIA",
    "Nexora", "Brightwave", "Quantica", "Northstar Labs",
]


def generate_network(people, degree=3, seed=0):
    """Return (companies, people, connections) tuples in the same format as
    data/seed_network.py, so Graph.from_records() can load them directly."""
    if people < 1 or degree < 1:
        raise ValueError("people and degree must be >= 1")
    rng = random.Random(seed)
    companies = [(i + 1, name) for i, name in enumerate(COMPANIES)]
    persons = []
    for pid in range(1, people + 1):
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        persons.append((pid, name, rng.choice(TITLES), rng.randint(1, len(companies))))

    connections = []
    for pid in range(2, people + 1):
        wanted = degree if degree < pid - 1 else pid - 1    # can't link to more people than exist
        chosen = []
        while len(chosen) < wanted:
            other = rng.randint(1, pid - 1)
            if other not in chosen:
                chosen.append(other)
        for other in chosen:                                # other < pid always
            connections.append((other, pid, rng.randint(1, 10)))
    return companies, persons, connections


def write_database(path, companies, people, connections):
    """Write a generated network to a SQLite file using the app's schema."""
    conn = get_connection(path)
    try:
        reset_schema(conn)
        conn.executemany("INSERT INTO companies (id, name) VALUES (?, ?)", companies)
        conn.executemany("INSERT INTO people (id, name, title, company_id) VALUES (?, ?, ?, ?)", people)
        conn.executemany(
            "INSERT INTO connections (id, person_a_id, person_b_id, strength) VALUES (?, ?, ?, ?)",
            [(i, a, b, s) for i, (a, b, s) in enumerate(connections, start=1)],
        )
        conn.commit()
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Generate a large random ConnectPath network.")
    parser.add_argument("--people", type=int, default=5000)
    parser.add_argument("--degree", type=int, default=3, help="links each new person makes (avg connections ~= 2x this)")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--out", type=Path, default=None, help="default: data/generated_<people>.db")
    args = parser.parse_args(argv)

    out = args.out or PROJECT_ROOT / "data" / f"generated_{args.people}.db"
    companies, people, connections = generate_network(args.people, args.degree, args.seed)
    write_database(out, companies, people, connections)
    print(f"Wrote {len(people)} people and {len(connections)} connections "
          f"(avg {2 * len(connections) / len(people):.1f} per person) to {out}")
    print(f'Run the app on it:  $env:CONNECTPATH_DB = "{out}"; .venv\\Scripts\\python -m uvicorn app.main:app')


if __name__ == "__main__":
    main()
