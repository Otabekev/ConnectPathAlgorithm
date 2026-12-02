"""
Graph — the professional network.

Representation: an ADJACENCY MAP (the hash-map form of an adjacency list):

    _adj[person_id] = {neighbor_id: strength, ...}

  * list one person's connections in O(degree)
  * look up the strength of one connection in O(1) on average
  * memory O(V + E), which suits a sparse social network. (An adjacency
    MATRIX would need O(V^2) cells, almost all of them empty.)

Connections are UNDIRECTED (a mutual professional connection), so
add_connection(a, b) stores the edge in both directions.

Edge cost used by the "best route" algorithms:

    cost = COST_BASE - strength = 11 - strength
    strength 10 (very strong) -> cost 1        strength 1 (weak) -> cost 10

Every cost is positive (1..10), which Dijkstra's algorithm requires.
"""
from dataclasses import dataclass

COST_BASE = 11
MIN_STRENGTH = 1
MAX_STRENGTH = 10


@dataclass(frozen=True)
class Person:
    id: int
    name: str
    title: str | None
    company: str | None


class Graph:
    def __init__(self):
        self._adj = {}          # person_id -> {neighbor_id: strength}
        self.people = {}        # person_id -> Person
        self._edge_count = 0

    # ---- building ----------------------------------------------------------
    def add_person(self, person):
        if person.id in self.people:
            raise ValueError(f"duplicate person id {person.id}")
        self.people[person.id] = person
        self._adj[person.id] = {}

    def add_connection(self, a, b, strength):
        if a not in self._adj or b not in self._adj:
            raise KeyError(f"unknown person in connection ({a}, {b})")
        if a == b:
            raise ValueError("a person cannot be connected to themselves")
        if not (MIN_STRENGTH <= strength <= MAX_STRENGTH):
            raise ValueError(f"strength must be 1..10, got {strength}")
        if b in self._adj[a]:
            raise ValueError(f"duplicate connection ({a}, {b})")
        self._adj[a][b] = strength       # undirected: store both directions
        self._adj[b][a] = strength
        self._edge_count += 1

    # ---- queries -----------------------------------------------------------
    def __contains__(self, person_id):
        return person_id in self._adj

    def __len__(self):
        return len(self._adj)

    @property
    def edge_count(self):
        return self._edge_count

    def neighbors(self, person_id):
        """{neighbor_id: strength} for one person (do not modify it)."""
        return self._adj[person_id]

    def degree(self, person_id):
        return len(self._adj[person_id])

    def strength(self, a, b):
        """Strength of the a-b connection, or None if they are not connected."""
        return self._adj[a].get(b)

    def cost(self, a, b):
        """Cost of moving along the a-b connection (11 - strength)."""
        s = self._adj[a].get(b)
        if s is None:
            raise KeyError(f"no connection between {a} and {b}")
        return COST_BASE - s

    # ---- loaders -----------------------------------------------------------
    @classmethod
    def from_records(cls, companies, people, connections):
        """Build from plain tuples (the format used in data/seed_network.py)."""
        company_name = {cid: name for cid, name in companies}
        g = cls()
        for pid, name, title, company_id in people:
            g.add_person(Person(pid, name, title, company_name.get(company_id)))
        for a, b, strength in connections:
            g.add_connection(a, b, strength)
        return g

    @classmethod
    def from_db(cls, conn):
        """Build from the database. ORDER BY only makes the load order
        deterministic (same as the seed file); it is not part of any algorithm."""
        g = cls()
        people = conn.execute(
            "SELECT p.id, p.name, p.title, c.name AS company "
            "FROM people p LEFT JOIN companies c ON c.id = p.company_id "
            "ORDER BY p.id"
        ).fetchall()
        for r in people:
            g.add_person(Person(r["id"], r["name"], r["title"], r["company"]))
        edges = conn.execute(
            "SELECT person_a_id, person_b_id, strength FROM connections ORDER BY id"
        ).fetchall()
        for r in edges:
            g.add_connection(r["person_a_id"], r["person_b_id"], r["strength"])
        return g
