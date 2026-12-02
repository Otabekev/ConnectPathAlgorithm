"""
Terminal demo of the three presentation cases, using the hand-written engine on
the seeded database. (The web UI arrives in Phase 4; this proves the engine.)

    .venv/Scripts/python demo.py
"""
import sys

from engine.bfs import bfs_route
from engine.db import DB_PATH, get_connection
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra_route
from engine.graph import Graph
from engine.paths import rank_routes
from engine.search import build_name_index, search_and_rank, search_by_name
from engine.yen import k_shortest_routes


def chain(graph, route):
    return " -> ".join(graph.people[p].name for p in route.path)


def describe(graph, route):
    avg = route.average_strength
    avg_txt = "-" if avg is None else f"{avg:.1f}"
    return f"{chain(graph, route)}\n      {route.hops} hops | cost {route.cost} | avg strength {avg_txt}"


def heading(text):
    print("\n" + "=" * 72)
    print(text)
    print("=" * 72)


def main():
    if not DB_PATH.exists():
        print("No database yet. Run first:  .venv/Scripts/python load_seed.py")
        sys.exit(1)
    conn = get_connection()
    try:
        graph = Graph.from_db(conn)
    finally:
        conn.close()

    index = build_name_index(graph)                       # BST over names
    you = index.search("You")[0]
    tim = index.search("Tim Park")[0]
    leo = index.search("Leo Martin")[0]
    print(f"Loaded {len(graph)} people and {graph.edge_count} connections from {DB_PATH.name}")
    print(f"Name index (BST): {len(index)} names, height {index.height()}")

    heading("CASE 1 - Shortest route to Tim Park (BFS, fewest introductions)")
    print("  " + describe(graph, bfs_route(graph, you, tim)))

    heading("CASE 2 - Shortest vs. strongest, plus alternatives")
    bfs_r = bfs_route(graph, you, tim)
    dij_r = dijkstra_route(graph, you, tim)
    print("  Shortest  (BFS):      " + describe(graph, bfs_r))
    print("  Strongest (Dijkstra): " + describe(graph, dij_r))
    print(f"\n  -> Dijkstra's route takes {dij_r.hops - bfs_r.hops} more introduction(s)"
          f" but costs {bfs_r.cost - dij_r.cost} less: stronger relationships.")

    print("\n  Top 5 routes, best first (Yen's K-shortest-paths):")
    for i, r in enumerate(k_shortest_routes(graph, you, tim, k=5), start=1):
        print(f"   {i}. " + describe(graph, r))

    limited = dfs_routes(graph, you, tim, max_hops=4, max_routes=200)
    print(f"\n  DFS found {len(limited)} routes within 4 hops; 3 cheapest after merge sort:")
    for i, r in enumerate(rank_routes(limited)[:3], start=1):
        print(f"   {i}. " + describe(graph, r))

    heading("CASE 3 - Search by position, rank reachable people, handle no path")
    print('  Search: "AI Engineer"  (ranked by cost, then hops, then name)')
    for i, m in enumerate(search_and_rank(graph, you, "AI Engineer"), start=1):
        who = f"{m.person.name} ({m.person.title}, {m.person.company})"
        if m.reachable:
            print(f"   {i}. {who}: cost {m.cost} (fewest possible hops: {m.hops})")
            print(f"      best route: {chain(graph, m.route)}")
        else:
            print(f"   {i}. {who}: NO AVAILABLE PATH")
    print(f"\n  Direct route request to {graph.people[leo].name}: ", end="")
    print("no available path" if dijkstra_route(graph, you, leo) is None else "found")

    print('\n  Name search (BST prefix) "a":',
          ", ".join(p.name for p in search_by_name(index, graph, "a")))


if __name__ == "__main__":
    main()
