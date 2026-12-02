"""Shared test helpers. Test code may use any Python feature (including
sorted()) — it acts as an independent check on the hand-written engine."""
from data.seed_network import COMPANIES, CONNECTIONS, PEOPLE
from engine.graph import Graph

YOU, ALI, TIM, BOB, FRED = 1, 2, 3, 4, 5
LEO = 24  # isolated on purpose


def seed_graph():
    return Graph.from_records(COMPANIES, PEOPLE, CONNECTIONS)


def brute_force(graph, source):
    """INDEPENDENT ORACLE: walk every simple path from source by plain recursion.

    Shares no code with the engine. Returns, per reachable endpoint:
      best_cost[t]  lowest total cost (11 - strength per edge)
      best_hops[t]  fewest hops
      all_paths[t]  list of (cost, path_tuple) for every simple path to t
    """
    best_cost, best_hops, all_paths = {}, {}, {}

    def walk(node, path, on_path, cost):
        hops = len(path) - 1
        if node not in best_cost or cost < best_cost[node]:
            best_cost[node] = cost
        if node not in best_hops or hops < best_hops[node]:
            best_hops[node] = hops
        all_paths.setdefault(node, []).append((cost, tuple(path)))
        for nxt, strength in graph.neighbors(node).items():
            if nxt not in on_path:
                path.append(nxt)
                on_path.add(nxt)
                walk(nxt, path, on_path, cost + (11 - strength))
                path.pop()
                on_path.remove(nxt)

    walk(source, [source], {source}, 0)
    return best_cost, best_hops, all_paths


def is_valid_simple_route(graph, path, source, target):
    """True if path starts/ends correctly, uses real connections, and has no repeats."""
    if not path or path[0] != source or path[-1] != target:
        return False
    if len(set(path)) != len(path):
        return False
    for a, b in zip(path, path[1:]):
        if graph.strength(a, b) is None:
            return False
    return True
