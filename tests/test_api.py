"""
API tests: every endpoint, on the seed network, through real HTTP requests
(FastAPI's TestClient). The app gets the seed graph injected directly, so these
tests never touch connectpath.db.
"""
import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.network import NetworkService
from tests.helpers import ALI, BOB, FRED, LEO, TIM, YOU, seed_graph


def ids(route):
    return [p["id"] for p in route["people"]]


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(create_app(NetworkService(seed_graph())))

    def get_ok(self, url):
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()


class TestMeta(ApiTestCase):
    def test_health(self):
        self.assertEqual(self.get_ok("/health"),
                         {"status": "ok", "people": 24, "connections": 36})

    def test_front_door_and_docs(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("<title>ConnectPath</title>", page.text)
        self.assertIn('id="graph"', page.text)
        self.assertEqual(self.client.get("/docs").status_code, 200)

    def test_page_is_never_served_stale(self):
        # A cached page keeps linking old CSS/JS versions (seen in practice).
        page = self.client.get("/")
        self.assertEqual(page.headers.get("cache-control"), "no-cache")
        self.assertRegex(page.text, r'/static/app\.js\?v=[\w.]+')
        self.assertRegex(page.text, r'/static/styles\.css\?v=[\w.]+')

    def test_frontend_assets_are_served(self):
        js = self.client.get("/static/app.js")
        self.assertEqual(js.status_code, 200)
        self.assertIn("javascript", js.headers["content-type"])
        css = self.client.get("/static/styles.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn("text/css", css.headers["content-type"])

    def test_graph_library_is_served_locally(self):
        # The demo must not depend on classroom internet.
        page = self.client.get("/").text
        self.assertIn('src="/static/vendor/cytoscape.min.js', page)
        self.assertLess(page.index("/static/vendor/cytoscape.min.js"), page.index("cdnjs"))  # local first
        lib = self.client.get("/static/vendor/cytoscape.min.js")
        self.assertEqual(lib.status_code, 200)
        self.assertIn('"3.30.4"', lib.text)
        self.assertEqual(self.client.get("/static/vendor/cytoscape.LICENSE.txt").status_code, 200)

    def test_frontend_only_displays(self):
        # The browser must not do the algorithm work: no sorting in the JS.
        # Every ordering it shows comes from the engine via the API.
        js = self.client.get("/static/app.js").text
        self.assertNotIn(".sort(", js)


class TestPeople(ApiTestCase):
    def test_name_prefix_search(self):
        self.assertEqual([p["name"] for p in self.get_ok("/api/people?q=t")],
                         ["Tim Park", "Tom Becker"])
        self.assertEqual(self.get_ok("/api/people?q=ti")[0]["id"], TIM)

    def test_empty_prefix_is_alphabetical_and_limited(self):
        names = [p["name"] for p in self.get_ok("/api/people?q=&limit=3")]
        self.assertEqual(names, ["Aisha Noor", "Ali Hassan", "Bob Chen"])

    def test_limit_is_validated(self):
        self.assertEqual(self.client.get("/api/people?limit=0").status_code, 422)
        self.assertEqual(self.client.get("/api/people?limit=1001").status_code, 422)

    def test_person_detail_lists_strongest_connections_first(self):
        tim = self.get_ok(f"/api/people/{TIM}")
        self.assertEqual(tim["name"], "Tim Park")
        self.assertEqual(tim["degree"], 7)
        strengths = [c["strength"] for c in tim["connections"]]
        self.assertEqual(strengths, sorted(strengths, reverse=True))
        self.assertEqual(tim["connections"][0]["person"]["name"], "Omar Farouk")  # strength 9
        for c in tim["connections"]:
            self.assertEqual(c["cost"], 11 - c["strength"])

    def test_isolated_person_has_no_connections(self):
        self.assertEqual(self.get_ok(f"/api/people/{LEO}")["connections"], [])

    def test_unknown_person_is_404(self):
        r = self.client.get("/api/people/999")
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json(), {"detail": "Person 999 not found"})


class TestGraph(ApiTestCase):
    def test_whole_network(self):
        g = self.get_ok("/api/graph")
        self.assertEqual(len(g["nodes"]), 24)
        self.assertEqual(len(g["edges"]), 36)
        self.assertEqual(g["stats"], {"people": 24, "connections": 36,
                                      "companies": 9, "default_source_id": YOU})
        pairs = set()
        for e in g["edges"]:
            self.assertLess(e["source"], e["target"])          # each edge listed once
            self.assertEqual(e["cost"], 11 - e["strength"])
            pairs.add((e["source"], e["target"]))
        self.assertEqual(len(pairs), 36)
        self.assertIsNone(g["source_id"])
        self.assertTrue(all(n["hops"] is None for n in g["nodes"]))

    def test_bfs_levels_from_a_source(self):
        g = self.get_ok(f"/api/graph?source={YOU}")
        self.assertEqual(g["source_id"], YOU)
        hops = {n["id"]: n["hops"] for n in g["nodes"]}
        self.assertEqual(hops[YOU], 0)
        self.assertEqual((hops[ALI], hops[BOB]), (1, 1))
        self.assertEqual((hops[TIM], hops[FRED]), (2, 2))
        self.assertIsNone(hops[LEO])                          # unreachable
        levels = {}
        for h in hops.values():
            levels[h] = levels.get(h, 0) + 1
        self.assertEqual(levels, {0: 1, 1: 4, 2: 11, 3: 7, None: 1})

    def test_bfs_levels_unknown_source_is_404(self):
        self.assertEqual(self.client.get("/api/graph?source=999").status_code, 404)


class TestRoutes(ApiTestCase):
    def test_page_one_example(self):
        r = self.get_ok(f"/api/routes?source={YOU}&target={TIM}")
        self.assertTrue(r["reachable"])
        self.assertEqual(ids(r["shortest"]), [YOU, ALI, TIM])
        self.assertEqual((r["shortest"]["hops"], r["shortest"]["cost"]), (2, 15))
        self.assertEqual(ids(r["strongest"]), [YOU, BOB, FRED, TIM])
        self.assertEqual((r["strongest"]["hops"], r["strongest"]["cost"]), (3, 7))
        self.assertFalse(r["same_route"])
        self.assertIn("1 more introduction", r["message"])
        self.assertIn("costs 8 less", r["message"])

    def test_route_edges_match_the_people(self):
        route = self.get_ok(f"/api/routes?source={YOU}&target={TIM}")["strongest"]
        self.assertEqual([(e["source"], e["target"]) for e in route["edges"]],
                         [(YOU, BOB), (BOB, FRED), (FRED, TIM)])
        self.assertEqual([e["strength"] for e in route["edges"]], [9, 9, 8])
        self.assertEqual(sum(e["cost"] for e in route["edges"]), route["cost"])
        self.assertEqual(route["average_strength"], round(26 / 3, 2))

    def test_alternatives_are_yens_cheapest_first(self):
        r = self.get_ok(f"/api/routes?source={YOU}&target={TIM}&k=5")
        self.assertEqual([a["cost"] for a in r["alternatives"]], [7, 13, 13, 13, 15])
        self.assertEqual(ids(r["alternatives"][0]), ids(r["strongest"]))

    def test_dfs_section(self):
        dfs = self.get_ok(f"/api/routes?source={YOU}&target={TIM}&max_hops=4&max_routes=100")["dfs"]
        self.assertEqual((dfs["found"], dfs["truncated"]), (12, False))
        costs = [route["cost"] for route in dfs["routes"]]
        self.assertEqual(costs, sorted(costs))
        self.assertTrue(all(route["hops"] <= 4 for route in dfs["routes"]))

    def test_dfs_truncation_is_reported(self):
        dfs = self.get_ok(f"/api/routes?source={YOU}&target={TIM}&max_hops=6&max_routes=3")["dfs"]
        self.assertEqual((dfs["found"], dfs["truncated"]), (3, True))

    def test_timings_are_reported(self):
        t = self.get_ok(f"/api/routes?source={YOU}&target={TIM}")["timings_ms"]
        self.assertEqual(set(t), {"bfs", "dijkstra", "yen", "dfs", "merge_sort"})
        self.assertTrue(all(v >= 0 for v in t.values()))

    def test_no_available_path(self):
        r = self.get_ok(f"/api/routes?source={YOU}&target={LEO}")
        self.assertFalse(r["reachable"])
        self.assertIsNone(r["shortest"])
        self.assertIsNone(r["strongest"])
        self.assertEqual(r["alternatives"], [])
        self.assertEqual(r["dfs"]["found"], 0)
        self.assertIn("No available path", r["message"])

    def test_same_person(self):
        r = self.get_ok(f"/api/routes?source={YOU}&target={YOU}")
        self.assertTrue(r["reachable"])
        self.assertEqual(r["strongest"]["hops"], 0)
        self.assertIsNone(r["strongest"]["average_strength"])

    def test_bad_input(self):
        self.assertEqual(self.client.get(f"/api/routes?source=999&target={TIM}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/routes?source={YOU}&target=999").status_code, 404)
        self.assertEqual(self.client.get(f"/api/routes?source={YOU}").status_code, 422)
        self.assertEqual(self.client.get(f"/api/routes?source={YOU}&target={TIM}&k=11").status_code, 422)
        self.assertEqual(self.client.get(f"/api/routes?source={YOU}&target={TIM}&max_hops=7").status_code, 422)


class TestSearch(ApiTestCase):
    def test_ai_engineers_ranked(self):
        s = self.get_ok(f"/api/search?source={YOU}&q=AI Engineer")
        self.assertEqual((s["total"], s["reachable"]), (5, 4))
        names = [m["person"]["name"] for m in s["results"]]
        self.assertEqual(names, ["Nina Patel", "Tim Park", "Hana Cho", "Ivy Zhang", "Leo Martin"])
        self.assertEqual([m["rank"] for m in s["results"]], [1, 2, 3, 4, 5])
        last = s["results"][-1]
        self.assertEqual((last["reachable"], last["cost"], last["hops"], last["route"]),
                         (False, None, None, None))
        tim = s["results"][1]
        self.assertEqual(ids(tim["route"]), [YOU, BOB, FRED, TIM])

    def test_company_search(self):
        s = self.get_ok(f"/api/search?source={YOU}&q=samsung")
        self.assertEqual({m["person"]["name"] for m in s["results"]},
                         {"Tim Park", "Fred Owusu", "Omar Farouk", "Yuki Tanaka", "Ivy Zhang"})

    def test_bad_input(self):
        self.assertEqual(self.client.get("/api/search?source=999&q=AI").status_code, 404)
        self.assertEqual(self.client.get(f"/api/search?source={YOU}&q=").status_code, 422)


if __name__ == "__main__":
    unittest.main()
