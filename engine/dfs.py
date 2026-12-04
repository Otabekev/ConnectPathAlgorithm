"""
Depth-First Search — list ALTERNATIVE routes within a fixed hop limit.

Uses our hand-written Stack instead of recursion.

Idea: follow one chain of connections as deep as allowed, then back up and try
the next branch. Every time a chain reaches the target, that chain is a
complete route. Routes are SIMPLE: nobody appears twice in one route, so there
is no going round in circles.

Why there is a limit: the number of simple routes can grow EXPONENTIALLY with
route length, so we cap the hops per route (max_hops) and the number of routes
returned (max_routes). That is the "fixed search limit" from the plan. DFS
returns routes in exploration order, not cost order; pass them through
paths.rank_routes (merge sort), or use Yen's algorithm when you need the
truly cheapest K routes.

Time  O(b^d) in the worst case, where b = average connections per person and
      d = max_hops. Each stack entry carries its own path (O(d) to copy).
Space O(b * d) stack entries.

Neighbors are pushed in REVERSE order so they are explored in natural order:
a stack pops the last thing pushed first.
"""
from engine.paths import make_route
from engine.stack import Stack


def connected_components(graph):
    """Partition an undirected graph, including vertices with no edges."""
    visited = set()
    components = []
    for start in graph.people:
        if start in visited:
            continue
        component = []
        stack = Stack()
        stack.push(start)
        visited.add(start)
        while not stack.is_empty():
            person = stack.pop()
            component.append(person)
            for neighbor in graph.neighbors(person):
                if neighbor not in visited:
                    visited.add(neighbor)
                    stack.push(neighbor)
        components.append(component)
    return components


def dfs_routes(graph, source, target, max_hops=4, max_routes=50):
    """Simple routes from source to target with at most max_hops connections,
    in DFS discovery order, stopping after max_routes routes."""
    if source not in graph or target not in graph:
        raise KeyError(f"unknown person in ({source}, {target})")
    if max_hops < 0 or max_routes < 1:
        raise ValueError("max_hops must be >= 0 and max_routes >= 1")
    found = []
    stack = Stack()
    stack.push((source, [source]))
    while not stack.is_empty():
        node, path = stack.pop()
        if node == target:
            found.append(make_route(graph, path))
            if len(found) >= max_routes:
                break
            continue                        # a route ends at the target
        if len(path) - 1 >= max_hops:       # hop budget used up
            continue
        nbrs = [v for v in graph.neighbors(node)]
        for i in range(len(nbrs) - 1, -1, -1):
            v = nbrs[i]
            if v in path:                   # keep the route simple
                continue
            stack.push((v, path + [v]))
    return found
