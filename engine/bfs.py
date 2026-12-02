"""
Breadth-First Search — the route with the FEWEST introductions (hops).

Uses our hand-written LinkedQueue (FIFO).

Idea: explore the network in rings. First everyone 1 hop from the source, then
everyone 2 hops away, and so on. Because the queue is first-in-first-out, every
person is first discovered through a fewest-hops chain, so the first time we
reach the target we have a minimum-hop route.

BFS ignores relationship strength completely; every connection counts as 1 hop.
That is exactly why its answer can differ from Dijkstra's (page 1 of the plan:
You -> Ali -> Tim is shortest, but You -> Bob -> Fred -> Tim is stronger).

Time  O(V + E): each person is enqueued at most once, and each connection is
      examined at most twice (once from each end).
Space O(V) for the queue, the hop counts and the predecessor map.
"""
from engine.linked_queue import LinkedQueue
from engine.paths import make_route, reconstruct_path


def bfs(graph, source, target=None):
    """Single-source BFS.

    Returns (hops, prev):
        hops[p] = fewest hops from source to p      (reachable people only)
        prev[p] = the person before p on that route (prev[source] = None)
    If target is given, the search stops as soon as the target is discovered,
    and only the entries needed for the target's route are guaranteed.
    """
    if source not in graph:
        raise KeyError(f"unknown person {source}")
    hops = {source: 0}          # doubles as the "visited" set
    prev = {source: None}
    if source == target:
        return hops, prev
    queue = LinkedQueue()
    queue.enqueue(source)
    while not queue.is_empty():
        u = queue.dequeue()
        for v in graph.neighbors(u):
            if v not in hops:               # first discovery = fewest hops
                hops[v] = hops[u] + 1
                prev[v] = u
                if v == target:
                    return hops, prev       # early exit
                queue.enqueue(v)
    return hops, prev


def bfs_route(graph, source, target):
    """Fewest-hops Route from source to target, or None if there is no path."""
    if target not in graph:
        raise KeyError(f"unknown person {target}")
    _, prev = bfs(graph, source, target)
    path = reconstruct_path(prev, source, target)
    return None if path is None else make_route(graph, path)
