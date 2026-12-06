"""
Response shapes for the API (Pydantic models).

They do two jobs: FastAPI checks every response against them, and they appear
as documentation at /docs, where every endpoint can also be tried by hand.
Plumbing only; no algorithms here.
"""
from pydantic import BaseModel


class PersonOut(BaseModel):
    id: int
    name: str
    title: str | None
    company: str | None
    degree: int                      # number of direct connections


class EdgeOut(BaseModel):
    source: int
    target: int
    strength: int                    # 1..10, as stored
    cost: int                        # 11 - strength, what Dijkstra minimizes


class RouteOut(BaseModel):
    people: list[PersonOut]          # in order: source first, target last
    hops: int
    cost: int
    average_strength: float | None   # None for a 0-hop route
    edges: list[EdgeOut]             # one per step, in order


class DfsOut(BaseModel):
    max_hops: int
    max_routes: int
    found: int
    truncated: bool                  # True if DFS stopped at max_routes
    routes: list[RouteOut]           # ranked cheapest first (merge sort)


class RoutesOut(BaseModel):
    source: PersonOut
    target: PersonOut
    reachable: bool
    message: str
    shortest: RouteOut | None        # BFS: fewest introductions
    strongest: RouteOut | None       # Dijkstra: lowest total cost
    same_route: bool                 # BFS and Dijkstra agree
    alternatives: list[RouteOut]     # Yen's K cheapest, best first
    dfs: DfsOut                      # every route within the hop limit
    timings_ms: dict[str, float]


class ConnectionOut(BaseModel):
    person: PersonOut
    strength: int
    cost: int


class PersonDetailOut(PersonOut):
    connections: list[ConnectionOut]  # strongest first


class GraphStats(BaseModel):
    people: int
    connections: int
    companies: int
    default_source_id: int | None    # the profile named "You", if present
    direct: int | None = None
    indirect: int | None = None
    components: int | None = None


class GraphNodeOut(PersonOut):
    hops: int | None                 # BFS distance from `source_id` (None: unreachable / no source)


class GraphOut(BaseModel):
    source_id: int | None            # the profile the hop levels are measured from
    nodes: list[GraphNodeOut]
    edges: list[EdgeOut]
    stats: GraphStats


class RankedMatchOut(BaseModel):
    rank: int
    person: PersonOut
    reachable: bool
    cost: int | None                 # None when there is no path
    hops: int | None
    route: RouteOut | None


class SearchOut(BaseModel):
    source: PersonOut
    query: str
    total: int
    reachable: int
    results: list[RankedMatchOut]
    timings_ms: dict[str, float]
