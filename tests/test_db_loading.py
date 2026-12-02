"""The graph loaded from the database must be identical to the seed file."""
import unittest

from engine.db import get_connection
from engine.graph import Graph
from load_seed import load_into
from tests.helpers import seed_graph


class TestDbLoading(unittest.TestCase):
    def test_db_graph_matches_seed_exactly(self):
        conn = get_connection(":memory:")
        try:
            load_into(conn, verbose=False)
            from_db = Graph.from_db(conn)
        finally:
            conn.close()
        expected = seed_graph()
        self.assertEqual(from_db.people, expected.people)
        self.assertEqual(from_db.edge_count, expected.edge_count)
        for pid in expected.people:
            # same neighbors, same strengths, and same order (deterministic results)
            self.assertEqual(list(from_db.neighbors(pid).items()),
                             list(expected.neighbors(pid).items()), f"person {pid}")


if __name__ == "__main__":
    unittest.main()
