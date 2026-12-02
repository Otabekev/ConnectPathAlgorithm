"""
The 500-person demo network: well formed, and the hand-checked demo answers
are exactly those of the 24-person core (which tests/test_pathfinding.py
verifies against brute force).
"""
import unittest

from data.network import GATEWAYS, TOTAL_PEOPLE, build_network
from data.seed_network import CONNECTIONS, PEOPLE
from engine.bfs import bfs, bfs_route
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra, dijkstra_route
from engine.graph import Graph
from engine.search import search_and_rank
from engine.yen import k_shortest_routes
from tests.helpers import LEO, TIM, YOU, seed_graph


class TestDemoNetwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_network()
        cls.full = Graph.from_records(*cls.data)
        cls.core = seed_graph()

    def test_shape(self):
        _, people, connections = self.data
        self.assertEqual(len(people), TOTAL_PEOPLE)
        self.assertEqual(len({p[1] for p in people}), TOTAL_PEOPLE, "names must be unique")
        self.assertEqual(people[:len(PEOPLE)], PEOPLE)
        self.assertEqual(connections[:len(CONNECTIONS)], CONNECTIONS)
        self.assertTrue(4 <= 2 * len(connections) / len(people) <= 8)

    def test_reproducible(self):
        self.assertEqual(build_network(), self.data)

    def test_only_leo_is_unreachable(self):
        hops, _ = bfs(self.full, YOU)
        self.assertEqual([p for p in self.full.people if p not in hops], [LEO])
        self.assertEqual(self.full.degree(LEO), 0)

    def test_new_people_touch_the_core_only_through_weak_gateway_ties(self):
        core_ids = {p[0] for p in PEOPLE}
        for a, b, strength in self.data[2][len(CONNECTIONS):]:
            if a in core_ids or b in core_ids:
                self.assertIn(a if a in core_ids else b, GATEWAYS)
                self.assertLessEqual(strength, 3)

    def test_core_distances_are_unchanged(self):
        full_cost, _ = dijkstra(self.full, YOU)
        full_hops, _ = bfs(self.full, YOU)
        core_cost, _ = dijkstra(self.core, YOU)
        core_hops, _ = bfs(self.core, YOU)
        for pid, cost in core_cost.items():
            self.assertEqual(full_cost[pid], cost, pid)
            self.assertEqual(full_hops[pid], core_hops[pid], pid)

    def test_demo_routes_are_identical(self):
        for fn in (bfs_route, dijkstra_route):
            self.assertEqual(fn(self.full, YOU, TIM), fn(self.core, YOU, TIM))
        self.assertEqual([r.cost for r in k_shortest_routes(self.full, YOU, TIM, k=5)],
                         [7, 13, 13, 13, 15])
        self.assertEqual(
            {r.path for r in dfs_routes(self.full, YOU, TIM, max_hops=4, max_routes=1000)},
            {r.path for r in dfs_routes(self.core, YOU, TIM, max_hops=4, max_routes=1000)})
        self.assertIsNone(dijkstra_route(self.full, YOU, LEO))

    def test_ai_engineer_search_keeps_its_top_four_and_leo_last(self):
        names = [m.person.name for m in search_and_rank(self.full, YOU, "AI Engineer")]
        self.assertEqual(names[:4], ["Nina Patel", "Tim Park", "Hana Cho", "Ivy Zhang"])
        self.assertEqual(names[-1], "Leo Martin")


if __name__ == "__main__":
    unittest.main()
