"""
Route helpers shared by every pathfinding algorithm.

A Route is the answer an algorithm gives: the chain of people, its total cost,
and its number of hops (introductions).
"""
from dataclasses import dataclass

from engine.graph import COST_BASE
from engine.merge_sort import merge_sort


@dataclass(frozen=True)
class Route:
    path: tuple      # person ids, source first, target last
    cost: int        # sum of edge costs (11 - strength per connection)
    hops: int        # number of introductions = len(path) - 1

    @property
    def average_strength(self):
        """Mean relationship strength along the route (None for a 0-hop route).
        Because cost = sum(11 - s), the sum of strengths = 11 * hops - cost."""
        if self.hops == 0:
            return None
        return (COST_BASE * self.hops - self.cost) / self.hops


def edge_key(a, b):
    """One id for an undirected edge: the same for (a, b) and (b, a)."""
    return (a, b) if a < b else (b, a)


def reconstruct_path(prev, source, target):
    """Walk the predecessor links back from target to source.

    prev[x] = the person before x on the best route found (prev[source] = None).
    Returns the path as a list (source first), or None if target was not reached.
    """
    if target not in prev:
        return None
    backwards = []
    node = target
    while node is not None:
        backwards.append(node)
        node = prev[node]
    path = []                                   # reverse by hand
    for i in range(len(backwards) - 1, -1, -1):
        path.append(backwards[i])
    if path[0] != source:                       # defensive: wrong prev map
        return None
    return path


def path_cost(graph, path):
    total = 0
    for i in range(len(path) - 1):
        total += graph.cost(path[i], path[i + 1])
    return total


def make_route(graph, path):
    return Route(tuple(path), path_cost(graph, path), len(path) - 1)


def rank_routes(routes):
    """Cheapest first, ties broken by fewer hops (our stable merge sort)."""
    return merge_sort(routes, key=_route_key)


def _route_key(route):
    return (route.cost, route.hops)
