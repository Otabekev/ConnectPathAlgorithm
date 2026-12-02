"""
Differential tests on 300 RANDOM graphs.

The seed network is one hand-made graph; bugs can hide in shapes it doesn't
have. Here every algorithm is compared with the brute-force oracle on random
graphs that include:
  * disconnected graphs and isolated people (edge probability as low as 0.15)
  * dense graphs (probability 0.8)
  * graphs FULL OF TIES (every strength equal, or only two values), where
    tie-breaking mistakes in Dijkstra or Yen would show up
  * the tiny edge cases: 1 or 2 people, no edges at all
The random seeds are fixed, so a failure always reproduces exactly.
"""
import random
import unittest

from engine.bfs import bfs, bfs_route
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra, dijkstra_route
from engine.graph import Graph, Person
from engine.paths import rank_routes
from engine.yen import k_shortest_routes
from tests.helpers import brute_force, is_valid_simple_route

N_GRAPHS = 300
STRENGTH_SETS = [
    list(range(1, 11)),   # anything goes
    [5],                  # every edge equal: all costs tie
    [4, 6],               # only two values: many ties
    [1, 10],              # extremes: very weak vs very strong
]


def random_graph(seed):
    rng = random.Random(seed)
    n = rng.randint(1, 7)
    p = rng.choice([0.15, 0.3, 0.5, 0.8])
    strengths = rng.choice(STRENGTH_SETS)
    g = Graph()
    for pid in range(1, n + 1):
        g.add_person(Person(pid, f"P{pid}", None, None))
    for a in range(1, n + 1):
        for b in range(a + 1, n + 1):
            if rng.random() < p:
                g.add_connection(a, b, rng.choice(strengths))
    return g


class TestRandomGraphs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = []
        for seed in range(N_GRAPHS):
            g = random_graph(seed)
            oracle = {s: brute_force(g, s) for s in g.people}
            cls.cases.append((seed, g, oracle))

    def test_variety_of_shapes(self):
        # Guard against a generator that accidentally only makes easy graphs.
        disconnected = sum(1 for _, g, o in self.cases if len(o[1][0]) < len(g))
        no_edges = sum(1 for _, g, _ in self.cases if g.edge_count == 0)
        all_ties = sum(1 for _, g, _ in self.cases
                       if g.edge_count >= 3 and len({g.strength(a, b) for a in g.people
                                                     for b in g.neighbors(a)}) == 1)
        self.assertGreater(disconnected, 50)
        self.assertGreater(no_edges, 5)
        self.assertGreater(all_ties, 20)

    def test_dijkstra_and_bfs_are_optimal_from_every_source(self):
        for seed, g, oracle in self.cases:
            for s, (best_cost, best_hops, _) in oracle.items():
                with self.subTest(seed=seed, source=s):
                    self.assertEqual(dijkstra(g, s)[0], best_cost)
                    self.assertEqual(bfs(g, s)[0], best_hops)

    def test_routes_are_valid_and_optimal_for_every_pair(self):
        for seed, g, oracle in self.cases:
            for s, (best_cost, best_hops, _) in oracle.items():
                for t in g.people:
                    with self.subTest(seed=seed, source=s, target=t):
                        d, b = dijkstra_route(g, s, t), bfs_route(g, s, t)
                        if t not in best_cost:          # unreachable: everyone agrees
                            self.assertIsNone(d)
                            self.assertIsNone(b)
                            self.assertEqual(k_shortest_routes(g, s, t, k=3), [])
                            self.assertEqual(dfs_routes(g, s, t, max_hops=6), [])
                            continue
                        self.assertTrue(is_valid_simple_route(g, d.path, s, t))
                        self.assertTrue(is_valid_simple_route(g, b.path, s, t))
                        self.assertEqual(d.cost, best_cost[t])
                        self.assertEqual(b.hops, best_hops[t])

    def test_yen_gives_the_k_cheapest_routes(self):
        for seed, g, oracle in self.cases:
            s = 1
            _, _, all_paths = oracle[s]
            for t in all_paths:
                if t == s:
                    continue
                with self.subTest(seed=seed, target=t):
                    routes = k_shortest_routes(g, s, t, k=4)
                    expected = sorted(c for c, _ in all_paths[t])[:4]
                    self.assertEqual([r.cost for r in routes], expected)
                    self.assertEqual(len({r.path for r in routes}), len(routes))
                    for r in routes:
                        self.assertTrue(is_valid_simple_route(g, r.path, s, t))

    def test_yen_finds_every_route_when_asked_for_more_than_exist(self):
        for seed, g, oracle in self.cases:
            if len(g) > 6:
                continue
            _, _, all_paths = oracle[1]
            for t, paths in all_paths.items():
                if t == 1:
                    continue
                with self.subTest(seed=seed, target=t):
                    routes = k_shortest_routes(g, 1, t, k=len(paths) + 5)
                    self.assertEqual({r.path for r in routes}, {p for _, p in paths})

    def test_dfs_finds_exactly_the_routes_within_each_hop_limit(self):
        for seed, g, oracle in self.cases:
            _, _, all_paths = oracle[1]
            for t, paths in all_paths.items():
                for limit in (1, 2, 3):
                    with self.subTest(seed=seed, target=t, limit=limit):
                        got = [r.path for r in dfs_routes(g, 1, t, max_hops=limit, max_routes=10**6)]
                        self.assertEqual(len(got), len(set(got)))
                        self.assertEqual(set(got), {p for _, p in paths if len(p) - 1 <= limit})

    def test_ranked_routes_are_in_cost_order(self):
        for seed, g, oracle in self.cases:
            _, _, all_paths = oracle[1]
            for t in all_paths:
                with self.subTest(seed=seed, target=t):
                    ranked = rank_routes(dfs_routes(g, 1, t, max_hops=6, max_routes=10**6))
                    keys = [(r.cost, r.hops) for r in ranked]
                    self.assertEqual(keys, sorted(keys))


if __name__ == "__main__":
    unittest.main()
