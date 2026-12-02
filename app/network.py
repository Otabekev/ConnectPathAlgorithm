"""
NetworkService: the bridge between HTTP and the hand-written engine.

The graph is loaded from the database ONCE (at startup) and kept in memory,
together with the BST name index. Every request runs the engine's algorithms
on that in-memory graph and turns the results into plain dicts for JSON.

Plumbing only: all searching, path-finding and sorting is done by engine/
(including the ordering of connections, which uses our merge sort).
"""
import logging
import time
from pathlib import Path

from engine.bfs import bfs, bfs_route
from engine.db import DB_PATH, get_connection
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra_route
from engine.graph import Graph
from engine.merge_sort import merge_sort
from engine.paths import rank_routes
from engine.search import build_name_index, search_and_rank
from engine.yen import k_shortest_routes

log = logging.getLogger("uvicorn.error")


class PersonNotFound(Exception):
    def __init__(self, person_id):
        super().__init__(f"Person {person_id} not found")
        self.person_id = person_id


def load_network(db_path=DB_PATH):
    """Read the graph from the database. On a fresh clone (no database yet)
    build it from the seed file first, so the app always starts."""
    if not Path(db_path).exists():
        from load_seed import load_into
        log.info("No database at %s; building it from data/seed_network.py", db_path)
        conn = get_connection(db_path)
        try:
            load_into(conn)
        finally:
            conn.close()
    conn = get_connection(db_path)
    try:
        graph = Graph.from_db(conn)
    finally:
        conn.close()
    log.info("Loaded %d people and %d connections", len(graph), graph.edge_count)
    return NetworkService(graph)


def _timed(fn, *args, **kwargs):
    """Run fn and return (result, elapsed milliseconds)."""
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    return result, round((time.perf_counter() - start) * 1000, 3)


class NetworkService:
    def __init__(self, graph):
        self.graph = graph
        self.name_index = build_name_index(graph)
        you = self.name_index.search("You")
        self.default_source_id = you[0] if you else None

    # ---- serialization ---------------------------------------------------
    def require(self, person_id):
        if person_id not in self.graph:
            raise PersonNotFound(person_id)
        return self.graph.people[person_id]

    def person_out(self, person_id):
        p = self.graph.people[person_id]
        return {"id": p.id, "name": p.name, "title": p.title,
                "company": p.company, "degree": self.graph.degree(p.id)}

    def edge_out(self, a, b):
        return {"source": a, "target": b,
                "strength": self.graph.strength(a, b), "cost": self.graph.cost(a, b)}

    def route_out(self, route):
        if route is None:
            return None
        path = route.path
        return {
            "people": [self.person_out(pid) for pid in path],
            "hops": route.hops,
            "cost": route.cost,
            "average_strength": (None if route.average_strength is None
                                 else round(route.average_strength, 2)),
            "edges": [self.edge_out(path[i], path[i + 1]) for i in range(len(path) - 1)],
        }

    # ---- endpoints -------------------------------------------------------
    def find_people(self, prefix, limit):
        """Name prefix search through the BST (results come out alphabetical)."""
        ids = self.name_index.prefix_search(prefix)
        return [self.person_out(pid) for pid in ids[:limit]]

    def person_detail(self, person_id):
        self.require(person_id)
        links = [(nb, s) for nb, s in self.graph.neighbors(person_id).items()]
        links = merge_sort(links, key=_strength_of, reverse=True)    # strongest first
        detail = self.person_out(person_id)
        detail["connections"] = [
            {"person": self.person_out(nb), "strength": s, "cost": self.graph.cost(person_id, nb)}
            for nb, s in links
        ]
        return detail

    def network(self, source=None):
        """Every node and edge. With a source, each node also gets its BFS hop
        distance from that source (the frontend draws these as rings)."""
        hops = {}
        if source is not None:
            self.require(source)
            hops, _ = bfs(self.graph, source)
        nodes = []
        for pid in self.graph.people:
            node = self.person_out(pid)
            node["hops"] = hops.get(pid)
            nodes.append(node)
        edges = []
        for a in self.graph.people:
            for b in self.graph.neighbors(a):
                if a < b:                       # undirected: list each edge once
                    edges.append(self.edge_out(a, b))
        companies = {p.company for p in self.graph.people.values() if p.company}
        return {
            "source_id": source,
            "nodes": nodes,
            "edges": edges,
            "stats": {"people": len(self.graph), "connections": self.graph.edge_count,
                      "companies": len(companies), "default_source_id": self.default_source_id},
        }

    def routes(self, source, target, k, max_hops, max_routes):
        src, dst = self.require(source), self.require(target)
        shortest, t_bfs = _timed(bfs_route, self.graph, source, target)
        strongest, t_dij = _timed(dijkstra_route, self.graph, source, target)
        alternatives, t_yen = _timed(k_shortest_routes, self.graph, source, target, k)
        explored, t_dfs = _timed(dfs_routes, self.graph, source, target, max_hops, max_routes)
        explored_ranked, t_sort = _timed(rank_routes, explored)

        reachable = strongest is not None
        if not reachable:
            message = (f"No available path between {src.name} and {dst.name}: "
                       f"they are not connected to the same network.")
        elif source == target:
            message = "Source and target are the same person."
        elif shortest.path == strongest.path:
            message = "The shortest route is also the strongest one."
        else:
            message = (f"The strongest route needs {strongest.hops - shortest.hops} more "
                       f"introduction(s) but costs {shortest.cost - strongest.cost} less.")

        return {
            "source": self.person_out(source),
            "target": self.person_out(target),
            "reachable": reachable,
            "message": message,
            "shortest": self.route_out(shortest),
            "strongest": self.route_out(strongest),
            "same_route": reachable and shortest.path == strongest.path,
            "alternatives": [self.route_out(r) for r in alternatives],
            "dfs": {
                "max_hops": max_hops,
                "max_routes": max_routes,
                "found": len(explored),
                "truncated": len(explored) >= max_routes,
                "routes": [self.route_out(r) for r in explored_ranked],
            },
            "timings_ms": {"bfs": t_bfs, "dijkstra": t_dij, "yen": t_yen,
                           "dfs": t_dfs, "merge_sort": t_sort},
        }

    def search(self, source, query):
        self.require(source)
        matches, t_search = _timed(search_and_rank, self.graph, source, query)
        results = []
        for rank, m in enumerate(matches, start=1):
            results.append({
                "rank": rank,
                "person": self.person_out(m.person.id),
                "reachable": m.reachable,
                "cost": int(m.cost) if m.reachable else None,
                "hops": int(m.hops) if m.reachable else None,
                "route": self.route_out(m.route),
            })
        return {
            "source": self.person_out(source),
            "query": query,
            "total": len(results),
            "reachable": len([r for r in results if r["reachable"]]),
            "results": results,
            "timings_ms": {"search_and_rank": t_search},
        }


def _strength_of(link):
    return link[1]
