"""
Search: find people by NAME (BST) and by COMPANY / JOB TITLE, with the matches
RANKED by how easy they are to reach (merge sort).

Ranking score (the "defined score" from the plan), compared in this order:
  1. total introduction cost of the best route (Dijkstra)   lower is better
  2. fewest hops to reach them (BFS)                        lower is better
  3. name, alphabetically                                   tie-break
People with no route at all get cost = hops = infinity, so they sort to the
bottom and are reported as unreachable instead of being silently dropped
(demo Case 3).

Cost of one search: one Dijkstra and one BFS from the source (shared by every
match), a linear scan to find the m matches, then an O(m log m) merge sort.
"""
from dataclasses import dataclass

from engine.bfs import bfs
from engine.bst import BST
from engine.dijkstra import dijkstra
from engine.graph import Person
from engine.merge_sort import merge_sort
from engine.paths import Route, make_route, reconstruct_path

INF = float("inf")


# ---- name search (BST) -----------------------------------------------------
def build_name_index(graph):
    """Insert every person's name into a BST: O(n log n) on average."""
    index = BST()
    for pid, person in graph.people.items():
        index.insert(person.name, pid)
    return index


def search_by_name(index, graph, prefix):
    """People whose name starts with `prefix`, alphabetically (case-insensitive)."""
    return [graph.people[pid] for pid in index.prefix_search(prefix)]


# ---- company / title search, ranked (merge sort) ---------------------------
@dataclass(frozen=True)
class RankedMatch:
    person: Person
    cost: float              # Dijkstra cost of the best route (INF if none)
    hops: float              # BFS fewest hops (INF if none)
    route: Route | None      # the lowest-cost route itself

    @property
    def reachable(self):
        return self.route is not None


def search_and_rank(graph, source, query):
    """Everyone whose job title or company contains `query` (case-insensitive),
    ranked by the score described at the top of this file."""
    q = query.strip().lower()
    if not q:
        return []
    dist, prev = dijkstra(graph, source)     # costs to everyone, computed once
    hops, _ = bfs(graph, source)             # hop counts to everyone, once
    matches = []
    for pid, person in graph.people.items():
        if pid == source:
            continue
        title = (person.title or "").lower()
        company = (person.company or "").lower()
        if q not in title and q not in company:
            continue
        if pid in dist:
            route = make_route(graph, reconstruct_path(prev, source, pid))
            matches.append(RankedMatch(person, dist[pid], hops[pid], route))
        else:
            matches.append(RankedMatch(person, INF, INF, None))
    return merge_sort(matches, key=_match_key)


def _match_key(m):
    return (m.cost, m.hops, m.person.name.lower())
