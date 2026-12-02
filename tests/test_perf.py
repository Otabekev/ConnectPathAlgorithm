"""
Tests for Phase 6: the large-network generator, the benchmark harness, and the
Performance page/endpoint. (They check that the tools work and their output is
well-formed, not how fast this machine is.)
"""
import json
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.network import NetworkService
from engine.bfs import bfs
from engine.db import get_connection
from engine.graph import Graph
from perf import benchmark
from perf.generate import generate_network, write_database
from tests.helpers import seed_graph


class TestGenerator(unittest.TestCase):
    def test_network_is_connected_and_well_formed(self):
        for people, degree in [(1, 3), (2, 3), (50, 1), (500, 3), (300, 8)]:
            with self.subTest(people=people, degree=degree):
                companies, persons, connections = generate_network(people, degree, seed=1)
                self.assertEqual(len(persons), people)
                # person p links to min(degree, p - 1) earlier people
                expected_edges = sum(min(degree, p - 1) for p in range(2, people + 1))
                self.assertEqual(len(connections), expected_edges)
                pairs = set()
                for a, b, s in connections:
                    self.assertLess(a, b)
                    self.assertTrue(1 <= s <= 10)
                    pairs.add((a, b))
                self.assertEqual(len(pairs), len(connections), "duplicate connection")
                g = Graph.from_records(companies, persons, connections)
                hops, _ = bfs(g, 1)
                self.assertEqual(len(hops), people, "every person must be reachable")

    def test_same_seed_same_network(self):
        self.assertEqual(generate_network(200, 3, seed=5), generate_network(200, 3, seed=5))
        self.assertNotEqual(generate_network(200, 3, seed=5)[2], generate_network(200, 3, seed=6)[2])

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            generate_network(0)
        with self.assertRaises(ValueError):
            generate_network(10, degree=0)

    def test_database_round_trip(self):
        companies, persons, connections = generate_network(300, 3, seed=2)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gen.db"
            write_database(path, companies, persons, connections)
            conn = get_connection(path)
            try:
                from_db = Graph.from_db(conn)
            finally:
                conn.close()
        expected = Graph.from_records(companies, persons, connections)
        self.assertEqual(from_db.people, expected.people)
        self.assertEqual(from_db.edge_count, expected.edge_count)
        for pid in expected.people:
            self.assertEqual(dict(from_db.neighbors(pid)), dict(expected.neighbors(pid)))


class TestBenchmarkHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name) / "results.json"
        benchmark.main(["--quick", "--out", str(out)])
        cls.results = json.loads(out.read_text(encoding="utf-8"))
        cls.report = (Path(cls.tmp.name) / "RESULTS.md").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_results_cover_all_five_experiments(self):
        r = self.results
        self.assertTrue(r["quick"])
        for key in ("scaling", "dfs_hops", "bst_order", "density", "yen_k"):
            self.assertIn(key, r)
        rows = r["scaling"]["rows"]
        self.assertEqual([row["n"] for row in rows], benchmark.QUICK["sizes"])
        for row in rows:
            self.assertEqual(set(row["ms"]), set(benchmark.ALGORITHMS))
            self.assertTrue(all(v > 0 for v in row["ms"].values()))

    def test_analysis_is_consistent(self):
        analysis = self.results["scaling"]["analysis"]
        n_steps = len(benchmark.QUICK["sizes"]) - 1
        for key, info in benchmark.ALGORITHMS.items():
            a = analysis[key]
            self.assertEqual(len(a["measured_ratios"]), n_steps, key)
            if info["model"] is None:
                self.assertEqual((a["normalized"], a["fit"], a["expected_ratios"], a["fit_ratio"]),
                                 ([], None, [], None), key)
            else:
                # relative to the typical (median) size, so the median size is exactly 1.0
                self.assertIn(1.0, a["normalized"], key)
                lo, hi = a["normalized_range"]
                self.assertTrue(lo <= 1.0 <= hi, key)
                self.assertEqual(len(a["expected_ratios"]), n_steps, key)
                self.assertAlmostEqual(a["fit_ratio"],
                                       a["median_measured_ratio"] / a["median_expected_ratio"], places=2)
                expected_fit = ("close" if benchmark.FIT_TOLERANCE[0] <= a["fit_ratio"] <= benchmark.FIT_TOLERANCE[1]
                                else "drifting")
                self.assertEqual(a["fit"], expected_fit, key)

    def test_report_only_reanalyses_without_measuring(self):
        out = Path(self.tmp.name) / "results.json"
        saved = json.loads(out.read_text(encoding="utf-8"))
        saved["scaling"]["analysis"] = {}                     # wipe the analysis
        out.write_text(json.dumps(saved), encoding="utf-8")
        benchmark.main(["--report-only", "--out", str(out)])
        redone = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(redone["scaling"]["rows"], saved["scaling"]["rows"])   # same measurements
        self.assertEqual(set(redone["scaling"]["analysis"]), set(benchmark.ALGORITHMS))

    def test_bst_experiment_shows_the_degenerate_tree(self):
        for row in self.results["bst_order"]["rows"]:
            self.assertEqual(row["sorted"]["height"], row["n"])        # alphabetical: a linked list
            self.assertLess(row["random"]["height"], row["n"] // 2)

    def test_dfs_and_yen_rows(self):
        hops = [row["max_hops"] for row in self.results["dfs_hops"]["rows"]]
        self.assertEqual(hops, benchmark.QUICK["dfs_hops"])
        for row in self.results["yen_k"]["rows"]:
            self.assertLessEqual(row["routes"], row["k"])
            self.assertGreaterEqual(row["last_route_hops"], 1)

    def test_report_has_every_section(self):
        for heading in ("## 1.", "## 2.", "## 3.", "## 4.", "## 5."):
            self.assertIn(heading, self.report)
        self.assertIn("QUICK run", self.report)

    def test_helpers(self):
        self.assertEqual(benchmark.median([5, 1, 3]), 3)
        self.assertGreater(benchmark.time_call(lambda: sum(range(100)), 0.001), 0)


class TestPerformanceEndpoint(unittest.TestCase):
    def test_serves_results_and_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.json"
            path.write_text(json.dumps({"quick": True, "hello": "world"}), encoding="utf-8")
            client = TestClient(create_app(NetworkService(seed_graph()), results_path=path))
            self.assertEqual(client.get("/api/performance").json(), {"quick": True, "hello": "world"})
            page = client.get("/performance")
            self.assertEqual(page.status_code, 200)
            self.assertEqual(page.headers.get("cache-control"), "no-cache")
            self.assertRegex(page.text, r'/static/performance\.js\?v=[\w.]+')
            js = client.get("/static/performance.js")
            self.assertEqual(js.status_code, 200)
            self.assertNotIn(".sort(", js.text)       # display only: no sorting in the browser
            self.assertIn('href="/performance"', client.get("/").text)

    def test_missing_results_is_a_helpful_404(self):
        client = TestClient(create_app(NetworkService(seed_graph()),
                                       results_path=Path(tempfile.gettempdir()) / "no-such-results.json"))
        r = client.get("/api/performance")
        self.assertEqual(r.status_code, 404)
        self.assertIn("python -m perf.benchmark", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
