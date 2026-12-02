"""
Yen's K-shortest-paths — the K cheapest LOOPLESS routes, best first.

Built entirely on our own Dijkstra (with blocked nodes/edges) and MinHeap.

Why we need it: DFS lists routes in exploration order and has to be capped, so
it can miss good routes or show weak ones first. Yen's algorithm returns routes
in guaranteed cost order: the 1st is the Dijkstra route, the 2nd is the
cheapest route that differs from the 1st, and so on.

Idea: any new route must branch off an already-accepted route somewhere.
For the most recently accepted route A[k-1], try each of its nodes as the
SPUR NODE:
  * ROOT PATH = the part of A[k-1] from the source up to the spur node.
  * Block the next edge of every accepted route that starts with this same
    root, so we cannot simply rediscover an old route.
  * Block the root's other nodes, so the new route stays loopless.
  * Run Dijkstra from the spur node to the target on what remains; that gives
    the SPUR PATH. Candidate = root path + spur path.
Every candidate goes into a min-heap keyed by (cost, hops); the cheapest one
becomes the next accepted route.

Example (seed network, You -> Tim):
  A[0] = You, Bob, Fred, Tim (cost 7). Spur at Bob with root "You, Bob" and the
  Bob-Fred edge blocked: Dijkstra finds Bob, Lena, Tim. Candidate:
  You, Bob, Lena, Tim (cost 15). The other spur nodes add more candidates, and
  the cheapest becomes A[1].

Time  O(K * L * (V + E) log V), where L = route length (spur nodes per round).
Space O(K * L) candidate routes.
"""
from engine.dijkstra import dijkstra_route
from engine.min_heap import MinHeap
from engine.paths import edge_key, make_route


def k_shortest_routes(graph, source, target, k=3):
    """Up to k loopless Routes from source to target, cheapest first."""
    if k < 1:
        raise ValueError("k must be >= 1")
    first = dijkstra_route(graph, source, target)
    if first is None:
        return []
    accepted = [first]
    candidates = MinHeap()
    seen = {first.path}              # every route ever accepted or queued

    while len(accepted) < k:
        last = accepted[-1].path
        for i in range(len(last) - 1):              # every node except the target
            spur = last[i]
            root = last[: i + 1]

            blocked_edges = set()
            for route in accepted:
                p = route.path
                if len(p) > i + 1 and p[: i + 1] == root:
                    blocked_edges.add(edge_key(p[i], p[i + 1]))
            blocked_nodes = set(root[:-1])          # root nodes except the spur

            spur_route = dijkstra_route(graph, spur, target, blocked_nodes, blocked_edges)
            if spur_route is None:
                continue
            full = root[:-1] + spur_route.path
            if full in seen:
                continue
            seen.add(full)
            candidate = make_route(graph, full)
            candidates.push((candidate.cost, candidate.hops), candidate)

        if candidates.is_empty():                   # no more routes exist
            break
        _, best = candidates.pop()
        accepted.append(best)
    return accepted
