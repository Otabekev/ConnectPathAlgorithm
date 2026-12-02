"""
Dijkstra's algorithm — the route with the LOWEST TOTAL COST.
(cost of a connection = 11 - strength, so strong relationships are cheap)

Uses our hand-written MinHeap as the priority queue.

Idea: grow a set of SETTLED people whose cheapest cost is final. Repeatedly:
  1. pop the unsettled person u with the smallest known cost from the heap;
  2. settle u;
  3. RELAX each connection u-v: if going through u reaches v more cheaply than
     anything found so far, record the new cost and predecessor and push v.

Why it is correct: every cost is positive. When u comes off the heap, every
other unsettled person already costs at least as much as u, so no route
through them could reach u more cheaply later. u's cost is final.

Lazy deletion: instead of a "decrease-key" operation, we push a NEW heap entry
whenever a cost improves, and skip outdated (stale) entries when they are
popped (`if u in settled: continue`). Simpler, and still O((V + E) log V).

Time  O((V + E) log V)     Space O(V + E): the heap can hold one entry per relaxation.

blocked_nodes / blocked_edges let Yen's K-shortest-paths re-run Dijkstra with
parts of the network temporarily removed, without copying or changing the graph.
"""
from engine.graph import COST_BASE
from engine.min_heap import MinHeap
from engine.paths import edge_key, make_route, reconstruct_path

_NONE = frozenset()


def dijkstra(graph, source, target=None, blocked_nodes=_NONE, blocked_edges=_NONE):
    """Single-source Dijkstra.

    Returns (dist, prev):
        dist[p] = lowest total cost from source to p
        prev[p] = the person before p on that route (prev[source] = None)
    With target=None every reachable person is settled and dist is final for all.
    With a target the search stops once the target is settled; then only the
    target's entry is guaranteed final.
    blocked_edges holds edge_key(a, b) pairs.
    """
    if source not in graph:
        raise KeyError(f"unknown person {source}")
    dist = {source: 0}
    prev = {source: None}
    settled = set()
    heap = MinHeap()
    heap.push(0, source)
    while not heap.is_empty():
        d, u = heap.pop()
        if u in settled:                    # stale entry: u already settled
            continue
        settled.add(u)
        if u == target:
            break
        for v, strength in graph.neighbors(u).items():
            if v in settled or v in blocked_nodes:
                continue
            if blocked_edges and edge_key(u, v) in blocked_edges:
                continue
            new_cost = d + (COST_BASE - strength)
            if v not in dist or new_cost < dist[v]:     # relaxation
                dist[v] = new_cost
                prev[v] = u
                heap.push(new_cost, v)
    return dist, prev


def dijkstra_route(graph, source, target, blocked_nodes=_NONE, blocked_edges=_NONE):
    """Lowest-cost Route from source to target, or None if there is no path."""
    if target not in graph:
        raise KeyError(f"unknown person {target}")
    _, prev = dijkstra(graph, source, target, blocked_nodes, blocked_edges)
    path = reconstruct_path(prev, source, target)
    return None if path is None else make_route(graph, path)
