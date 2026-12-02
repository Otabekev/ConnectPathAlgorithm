"""Tests for name search (BST) and company/title search with ranking (merge sort)."""
import unittest

from engine.search import build_name_index, search_and_rank, search_by_name
from tests.helpers import LEO, TIM, YOU, seed_graph


class TestNameSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = seed_graph()
        cls.index = build_name_index(cls.g)

    def names(self, prefix):
        return [p.name for p in search_by_name(self.index, self.g, prefix)]

    def test_prefix_results_are_alphabetical(self):
        self.assertEqual(self.names("a"), ["Aisha Noor", "Ali Hassan"])
        self.assertEqual(self.names("T"), ["Tim Park", "Tom Becker"])
        self.assertEqual(self.names("ti"), ["Tim Park"])

    def test_everyone_with_empty_prefix(self):
        everyone = self.names("")
        self.assertEqual(len(everyone), len(self.g.people))
        self.assertEqual(everyone, sorted(everyone, key=str.lower))

    def test_no_match(self):
        self.assertEqual(self.names("zz"), [])

    def test_exact_lookup(self):
        self.assertEqual(self.index.search("tim park"), [TIM])


class TestSearchAndRank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = seed_graph()

    def test_ai_engineers_ranked_with_unreachable_last(self):
        results = search_and_rank(self.g, YOU, "AI Engineer")
        names = [m.person.name for m in results]
        self.assertEqual(set(names), {"Tim Park", "Nina Patel", "Hana Cho",
                                      "Ivy Zhang", "Leo Martin"})
        last = results[-1]
        self.assertEqual(last.person.id, LEO)
        self.assertFalse(last.reachable)
        reachable = results[:-1]
        self.assertTrue(all(m.reachable for m in reachable))
        keys = [(m.cost, m.hops, m.person.name.lower()) for m in reachable]
        self.assertEqual(keys, sorted(keys))
        # Nina (You-Sara-Nina: 4+3) and Tim (You-Bob-Fred-Tim: 2+2+3) both cost 7
        # and both are 2 hops away by BFS, so the alphabetical tie-break decides.
        self.assertEqual([(m.person.name, m.cost, m.hops) for m in results[:2]],
                         [("Nina Patel", 7, 2), ("Tim Park", 7, 2)])

    def test_company_search_is_case_insensitive(self):
        names = {m.person.name for m in search_and_rank(self.g, YOU, "samsung")}
        self.assertEqual(names, {"Tim Park", "Fred Owusu", "Omar Farouk",
                                 "Yuki Tanaka", "Ivy Zhang"})

    def test_route_in_result_matches_cost(self):
        for m in search_and_rank(self.g, YOU, "engineer"):
            if m.reachable:
                self.assertEqual(m.route.cost, m.cost)
                self.assertEqual(m.route.path[0], YOU)
                self.assertEqual(m.route.path[-1], m.person.id)

    def test_source_and_blank_query_excluded(self):
        self.assertEqual(search_and_rank(self.g, YOU, "   "), [])
        ids = [m.person.id for m in search_and_rank(self.g, TIM, "Samsung")]
        self.assertNotIn(TIM, ids)


if __name__ == "__main__":
    unittest.main()
