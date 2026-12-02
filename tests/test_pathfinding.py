"""
Pathfinding tests on the seeded network.

Two layers:
  1. KNOWN ANSWERS — the page-1 example from the project plan, checked by hand.
  2. BRUTE-FORCE ORACLE — an independent, deliberately naive recursive search
     that enumerates EVERY simple path from a source. It shares no code with
     the engine, so if BFS / Dijkstra / DFS / Yen agree with it on every
     target, they are correct on this network.
"""
import unittest

from engine.bfs import bfs, bfs_route
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra, dijkstra_route
from engine.graph import Graph, Person
from engine.paths import path_cost, rank_routes
from engine.yen import k_shortest_routes
from tests.helpers import ALI, BOB, FRED, LEO, TIM, YOU, is_valid_simple_route, seed_graph


def brute_force(graph, source):
    """Walk every simple path from source. Returns, per endpoint:
    best cost, best hops, and the list of (cost, path) for every path."""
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


class TestKnownAnswers(unittest.TestCase):
    """The page-1 example: shortest is not the same as strongest."""

    @classmethod
    def setUpClass(cls):
        cls.g = seed_graph()

    def test_bfs_finds_fewest_hops_route(self):
        r = bfs_route(self.g, YOU, TIM)
        self.assertEqual(r.path, (YOU, ALI, TIM))
        self.assertEqual(r.hops, 2)
        self.assertEqual(r.cost, 15)            # (11-3) + (11-4)

    def test_dijkstra_finds_strongest_route(self):
        r = dijkstra_route(self.g, YOU, TIM)
        self.assertEqual(r.path, (YOU, BOB, FRED, TIM))
        self.assertEqual(r.hops, 3)
        self.assertEqual(r.cost, 7)             # (11-9) + (11-9) + (11-8)
        self.assertAlmostEqual(r.average_strength, 26 / 3)

    def test_isolated_person_has_no_route(self):
        self.assertIsNone(bfs_route(self.g, YOU, LEO))
        self.assertIsNone(dijkstra_route(self.g, YOU, LEO))
        self.assertEqual(dfs_routes(self.g, YOU, LEO), [])
        self.assertEqual(k_shortest_routes(self.g, YOU, LEO, k=3), [])

    def test_route_to_self(self):
        self.assertEqual(bfs_route(self.g, YOU, YOU).path, (YOU,))
        self.assertEqual(dijkstra_route(self.g, YOU, YOU).cost, 0)
        self.assertEqual([r.path for r in k_shortest_routes(self.g, YOU, YOU, k=3)], [(YOU,)])

    def test_unknown_person_raises(self):
        with self.assertRaises(KeyError):
            bfs_route(self.g, YOU, 999)
        with self.assertRaises(KeyError):
            dijkstra_route(self.g, 999, TIM)


class TestAgainstBruteForce(unittest.TestCase):
    """Every algorithm must agree with the exhaustive oracle."""

    SOURCES = (YOU, 14, 22)                   # You, Grace Liu, Kofi Mensah

    @classmethod
    def setUpClass(cls):
        cls.g = seed_graph()
        cls.oracle = {s: brute_force(cls.g, s) for s in cls.SOURCES}

    def test_dijkstra_cost_is_optimal_for_every_target(self):
        for s in self.SOURCES:
            best_cost, _, _ = self.oracle[s]
            dist, _ = dijkstra(self.g, s)
            self.assertEqual(dist, best_cost, f"source {s}")
            for t in best_cost:
                r = dijkstra_route(self.g, s, t)
                self.assertTrue(is_valid_simple_route(self.g, r.path, s, t))
                self.assertEqual(r.cost, best_cost[t])
                self.assertEqual(path_cost(self.g, r.path), r.cost)

    def test_bfs_hops_are_optimal_for_every_target(self):
        for s in self.SOURCES:
            _, best_hops, _ = self.oracle[s]
            hops, _ = bfs(self.g, s)
            self.assertEqual(hops, best_hops, f"source {s}")
            for t in best_hops:
                r = bfs_route(self.g, s, t)
                self.assertTrue(is_valid_simple_route(self.g, r.path, s, t))
                self.assertEqual(r.hops, best_hops[t])

    def test_unreachable_people_are_absent(self):
        for s in self.SOURCES:
            best_cost, _, _ = self.oracle[s]
            self.assertNotIn(LEO, best_cost)
            self.assertNotIn(LEO, dijkstra(self.g, s)[0])
            self.assertNotIn(LEO, bfs(self.g, s)[0])

    def test_yen_returns_the_true_k_cheapest_routes(self):
        for s, t, k in [(YOU, TIM, 10), (YOU, 14, 6), (14, 22, 6), (22, TIM, 8)]:
            _, _, all_paths = self.oracle[s]
            oracle_costs = sorted(c for c, _ in all_paths[t])
            routes = k_shortest_routes(self.g, s, t, k=k)
            self.assertEqual(len(routes), min(k, len(oracle_costs)))
            self.assertEqual([r.cost for r in routes], oracle_costs[:len(routes)],
                             f"{s}->{t}")
            self.assertEqual(len({r.path for r in routes}), len(routes), "duplicate route")
            for r in routes:
                self.assertTrue(is_valid_simple_route(self.g, r.path, s, t))

    def test_yen_first_route_is_dijkstra(self):
        routes = k_shortest_routes(self.g, YOU, TIM, k=5)
        self.assertEqual(routes[0].path, (YOU, BOB, FRED, TIM))
        costs = [r.cost for r in routes]
        self.assertEqual(costs, sorted(costs))

    def test_yen_stops_when_routes_run_out(self):
        # Tiny diamond with a cross edge: exactly 4 simple routes from 1 to 4:
        #   1-2-4, 1-3-4, 1-2-3-4, 1-3-2-4
        g = Graph()
        for pid in (1, 2, 3, 4):
            g.add_person(Person(pid, f"P{pid}", None, None))
        for a, b, s in [(1, 2, 9), (1, 3, 5), (2, 4, 8), (3, 4, 7), (2, 3, 6)]:
            g.add_connection(a, b, s)
        routes = k_shortest_routes(g, 1, 4, k=50)
        self.assertEqual({r.path for r in routes},
                         {(1, 2, 4), (1, 3, 4), (1, 2, 3, 4), (1, 3, 2, 4)})
        costs = [r.cost for r in routes]
        self.assertEqual(costs, sorted(costs))
        self.assertEqual(routes[0].path, (1, 2, 4))       # cost 2 + 3 = 5

    def test_dfs_finds_exactly_the_routes_within_the_hop_limit(self):
        _, _, all_paths = self.oracle[YOU]
        for limit in (2, 3, 4, 5):
            expected = {p for _, p in all_paths[TIM] if len(p) - 1 <= limit}
            got = dfs_routes(self.g, YOU, TIM, max_hops=limit, max_routes=10**6)
            got_paths = [r.path for r in got]
            self.assertEqual(len(got_paths), len(set(got_paths)), "duplicate route")
            self.assertEqual(set(got_paths), expected, f"limit {limit}")

    def test_dfs_respects_max_routes(self):
        got = dfs_routes(self.g, YOU, TIM, max_hops=6, max_routes=4)
        self.assertEqual(len(got), 4)

    def test_rank_routes_orders_by_cost_then_hops(self):
        routes = dfs_routes(self.g, YOU, TIM, max_hops=5, max_routes=10**6)
        ranked = rank_routes(routes)
        keys = [(r.cost, r.hops) for r in ranked]
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(ranked[0].path, (YOU, BOB, FRED, TIM))


if __name__ == "__main__":
    unittest.main()
