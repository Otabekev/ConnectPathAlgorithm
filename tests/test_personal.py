"""Personal network integration cases use an isolated temporary database."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.network import NetworkService
from tests.helpers import seed_graph

PEOPLE = (
    "person_id,name,company,position,profile_url\n"
    "1,서윤,Home,Owner,\n"
    "2,Alex Kim,Target,Engineer,https://linkedin.com/in/ak/?trk=export\n"
    "3,Alex Kim,Target,Analyst,https://people.example/analyst\n"
    "4,Sam Lee,Target,Recruiter,\n"
)
EDGES = (
    "source_id,target_id,relationship_strength\n"
    "1,2,2\n1,3,9\n3,2,9\n2,1,3\n"
)


class TestPersonalNetwork(unittest.TestCase):
    def test_personal_search_normalizes_and_ranks_company_matches(self):
        profiles = ["Coca-Cola HBC", "The Coca-Cola Company", "Coca Cola", "Coca–Cola CCI"]
        owner = self.api("POST", "profiles", 201, json={"name": "Owner"})["id"]
        for index, company in enumerate(profiles):
            self.api("POST", "profiles", 201, json={
                "name": f"Synthetic {index}", "company": company, "position": "Front-End Engineer",
            })
        report = self.api("GET", f"search?source={owner}&q=%20COCA...%20COLA%20")
        names = [result["person"]["company"] for result in report["results"]]
        self.assertEqual(names[0], "Coca Cola")
        self.assertCountEqual(names[1:3], ["Coca-Cola HBC", "Coca–Cola CCI"])
        self.assertEqual(names[-1], "The Coca-Cola Company")
        self.assertEqual(self.api("GET", f"search?source={owner}&q=front%20end")["total"], 4)

    def test_sequential_contributor_imports_preserve_every_owner(self):
        def add(name):
            return self.api("POST", "profiles", 201, json={
                "name": name, "profile_url": f"https://example.test/{name}",
            })["id"]

        primary = add("Primary")
        contributors = [add(f"Contributor{i}") for i in range(4)]

        def upload(owner, rows):
            draft = {"kind": "linkedin", "dataset": "same-label", "owner_id": owner,
                     "people_csv": "First Name,URL\n" + rows}
            self.confirm(draft, self.preview(draft))

        upload(primary, "".join(f"Contributor{i},https://example.test/Contributor{i}\n" for i in range(4)))
        seen = {primary}
        for index, owner in enumerate(contributors):
            upload(owner, f"Shared,https://example.test/shared\nContact{index},https://example.test/contact{index}\n")
            seen.add(owner)
            state = self.api("GET", "manage")
            self.assertEqual(state["owner_id"], primary)
            self.assertEqual({i for row in state["evidence"] for i in row.get("contributor_ids", [])}, seen)
        shared = [p for p in state["profiles"] if p["name"] == "Shared"]
        self.assertEqual(len(shared), 1)
        for owner in contributors:
            route = self.api("GET", f"routes?source={owner}&target={shared[0]['id']}")
            self.assertEqual(route["shortest"]["hops"], 1)
        route = self.api("GET", f"routes?source={primary}&target={shared[0]['id']}")
        self.assertEqual(route["shortest"]["hops"], 2)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private.db"
        self.app = create_app(NetworkService(seed_graph()), personal_path=self.path)
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        response = self.client.post("/personal/api/account/register", json={
            "name": "Synthetic owner", "email": "owner@example.test",
            "linkedin_url": "https://www.linkedin.com/in/synthetic-owner",
            "password": "Classroom password", "password_confirmation": "Classroom password",
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.store = self.app.state.accounts.store(response.json()["id"])
        with self.store.connect(write=True) as conn:
            conn.execute("DELETE FROM profiles")
            conn.execute("DELETE FROM sqlite_sequence WHERE name='profiles'")

    def api(self, method, path, code=200, **kwargs):
        result = self.client.request(method, "/personal/api/" + path, **kwargs)
        self.assertEqual(result.status_code, code, result.text)
        return result.json()

    def custom(self, **changes):
        return dict(kind="custom", dataset="synthetic-project", people_csv=PEOPLE,
                    edges_csv=EDGES, owner_key="1") | changes

    def preview(self, draft):
        return self.api("POST", "import/preview", json=draft)

    def confirm(self, draft, report, code=200):
        return self.api("POST", "import/confirm", code, json=draft | {"token": report["token"]})

    def test_custom_import_graph_routes_and_isolation(self):
        demo = self.client.get("/api/graph").json()
        self.assertEqual(self.api("GET", "graph")["stats"]["components"], 0)
        draft = self.custom()
        report = self.preview(draft)
        self.assertEqual(report["valid_profiles"], 4)
        self.assertEqual(report["valid_relationships"], 4)
        self.assertEqual(report["duplicate_relationships"], 1)
        self.assertEqual(report["duplicate_candidates"], [])
        self.assertEqual(report["missing"]["profile_url"], 2)
        self.assertEqual(self.api("GET", "manage")["profiles"], [])
        self.confirm(draft, report)
        graph = self.api("GET", "graph")
        self.assertEqual(graph["stats"], dict(people=4, connections=3, companies=2,
                                              default_source_id=1, components=2, direct=2, indirect=0))
        self.assertEqual([node["name"] for node in graph["nodes"]], ["서윤", "Alex Kim", "Alex Kim", "Sam Lee"])
        routes = self.api("GET", "routes?source=1&target=2")
        self.assertEqual(routes["shortest"]["hops"], 1)
        self.assertEqual(routes["shortest"]["cost"], 1)
        self.assertIsNone(routes["strongest"])
        self.assertNotIn("dijkstra", routes["timings_ms"])
        self.assertEqual([r["hops"] for r in routes["alternatives"]], [2])
        self.assertEqual([r["hops"] for r in routes["dfs"]["routes"]], [1, 2])
        self.assertFalse(self.api("GET", "routes?source=1&target=4")["reachable"])
        self.assertEqual(len(self.api("GET", "people?q=Alex")), 2)
        self.assertEqual(self.api("GET", "people?q=서")[0]["name"], "서윤")
        search = self.api("GET", "search?source=1&q=Target")
        self.assertEqual(search["total"], 3)
        self.assertFalse(search["results"][-1]["reachable"])
        self.assertEqual(self.api("GET", "search?source=1&q=Engineer")["total"], 1)
        self.assertEqual(self.client.get("/api/graph").json(), demo)

    def test_linkedin_preamble_bom_quoted_values_and_missing_fields(self):
        owner = self.api("POST", "profiles", 201, json={"name": "Owner"})["id"]
        draft = {"kind": "linkedin", "dataset": "synthetic-export", "owner_id": owner,
                 "people_csv": '\ufeffNotes:\r\nSome columns are optional\r\n\r\n'
                               'First Name,Last Name,Company,URL,Connected On\r\n'
                               '이,서윤,"Research, Inc.",https://linkedin.com/in/sy/?trk=x,01 Jan 2024\r\n'
                               'Alex,,,,\r\n'}
        report = self.preview(draft)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["valid_profiles"], 2)
        self.assertEqual(report["missing"]["position"], 2)
        self.confirm(draft, report)
        saved = self.api("GET", "manage")
        self.assertEqual(saved["profiles"][1]["company"], "Research, Inc.")
        self.assertEqual(saved["profiles"][1]["profile_url"], "https://www.linkedin.com/in/sy")
        self.assertEqual(saved["evidence"][0]["connected_on"], "01 Jan 2024")
        self.assertEqual([(r["source"], r["target"], r["strength"], r["estimated"])
                          for r in saved["relationships"]], [(owner, 2, 5, 1), (owner, 3, 5, 1)])
        graph = self.api("GET", "graph")
        self.assertEqual(graph["stats"]["default_source_id"], owner)
        self.assertEqual(graph["stats"]["components"], 1)
        self.assertEqual(self.api("GET", "routes?source=2&target=3")["shortest"]["hops"], 2)
        self.assertEqual(len(self.preview(draft)["duplicate_candidates"]), 1)

    def test_merge_identifiers_conflicts_and_provenance(self):
        draft = self.custom()
        self.confirm(draft, self.preview(draft))
        with self.store.connect(write=True) as conn:
            conn.execute("UPDATE relationships SET strength = 9, estimated = 0 WHERE source = 2 AND target = 3")
        same_dataset = self.preview(draft)
        self.assertEqual(len(same_dataset["duplicate_candidates"]), 4)
        self.confirm(draft, same_dataset)
        another = self.custom(dataset="another", owner_key=None,
                              people_csv="person_id,name,company,position,profile_url\n"
                                         "10,New name,New company,,https://www.linkedin.com/in/ak\n"
                                         "11,Alex Kim,Target,,\n",
                              edges_csv="source_id,target_id\n10,11\n")
        report = self.preview(another)
        self.assertEqual(len(report["duplicate_candidates"]), 1)
        self.assertEqual(len(report["conflicts"]), 2)
        self.confirm(another, report)
        saved = self.api("GET", "manage")
        self.assertEqual(len(saved["profiles"]), 5)
        self.assertEqual(saved["profiles"][1]["name"], "Alex Kim")
        self.assertEqual(saved["profiles"][1]["company"], "Target")
        strengths = {(edge["source"], edge["target"]): edge["strength"] for edge in saved["relationships"]}
        self.assertEqual(strengths[(2, 3)], 9)
        self.assertEqual(strengths[(2, 5)], 5)
        self.assertTrue(any(r["origin"] == "custom:another" for r in saved["evidence"]))
        self.assertEqual(self.api("GET", "graph")["stats"]["indirect"], 1)
        collision = self.custom(people_csv="person_id,name,profile_url\n"
                               "2,Alex Kim,https://people.example/analyst\n", edges_csv="", owner_key=None)
        self.assertIn("different profiles", self.preview(collision)["errors"][0])
        self.assertEqual(self.api("GET", "manage"), saved)

    def test_invalid_preview_cancel_and_stale_confirmation(self):
        invalid = self.custom(edges_csv="source_id,target_id\n1,99\n1,1\n")
        report = self.preview(invalid)
        self.assertEqual(len(report["errors"]), 2)
        self.assertEqual(report["invalid_rows"], 2)
        self.assertIsNone(report["token"])
        malformed = self.custom(people_csv='person_id,name\n1,"Unterminated', edges_csv="", owner_key=None)
        self.assertTrue(self.preview(malformed)["errors"])
        no_header = self.custom(people_csv="random notes", edges_csv="", owner_key=None)
        self.assertTrue(self.preview(no_header)["errors"])
        self.assertTrue(self.preview(self.custom(people_csv="person_id,name\n1,A\n1,B\n"))["errors"])
        draft = self.custom()
        report = self.preview(draft)
        self.assertEqual(self.api("GET", "manage")["profiles"], [])
        self.confirm(draft | {"dataset": "modified"}, report, 409)
        self.api("POST", "profiles", 201, json={"name": "Manual"})
        self.confirm(draft, report, 409)
        self.assertEqual(len(self.api("GET", "manage")["profiles"]), 1)

    def test_failed_confirm_rolls_back_database_error(self):
        draft = self.custom()
        report = self.preview(draft)
        # Force a failure after profile writes using an isolated database trigger.
        with self.store.connect() as conn:
            conn.executescript(
                "CREATE TRIGGER reject_edges BEFORE INSERT ON relationships "
                "BEGIN SELECT RAISE(ABORT, 'synthetic test fault'); END;"
            )
        self.confirm(draft, report, 409)
        self.assertEqual(self.api("GET", "manage"),
                         {"owner_id": None, "fork_hubs": [], "profiles": [], "relationships": [], "evidence": []})

    def test_manual_management_and_clear(self):
        a = self.api("POST", "profiles", 201, json={"name": "Same name", "profile_url": "https://example.com/a"})["id"]
        self.api("POST", "profiles", 409, json={"name": "Duplicate", "profile_url": "https://example.com/a/"})
        b = self.api("POST", "profiles", 201, json={"name": "Same name"})["id"]
        self.api("PUT", f"profiles/{a}", json={"name": "New name", "position": "Analyst"})
        self.api("PUT", f"owner/{a}")
        edge = {"source": a, "target": b}
        self.api("POST", "relationships", 422, json=edge | {"target": 999})
        self.api("POST", "relationships", 422, json=edge | {"target": a})
        self.api("POST", "relationships", 201, json=edge)
        self.api("POST", "relationships", 409, json=edge)
        self.api("PUT", "relationships", 405, json=edge)
        self.assertEqual(self.api("GET", "graph")["edges"][0]["cost"], 1)
        self.api("DELETE", f"relationships/{b}/{a}")
        self.assertEqual(self.api("GET", "graph")["stats"]["components"], 2)
        self.api("POST", "relationships", 201, json=edge)
        self.api("DELETE", f"profiles/{a}")
        managed = self.api("GET", "manage")
        self.assertIsNone(managed["owner_id"])
        self.assertEqual(managed["relationships"], [])
        self.assertEqual(managed["evidence"], [])
        self.api("DELETE", "network", 422)
        self.api("DELETE", "network?confirm=clear")
        self.assertEqual(self.api("GET", "graph")["stats"]["people"], 0)

    def test_personal_page_privacy_and_templates(self):
        page = self.client.get("/personal")
        self.assertEqual(page.status_code, 200)
        self.assertIn("personal.js", page.text)
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/personal/api/graph", headers={"Host": "public.example"}).status_code, 403)
        self.assertEqual(self.client.delete("/personal/api/network?confirm=clear",
                                           headers={"Origin": "https://other.example"}).status_code, 403)
        for kind in ("people", "connections"):
            template = self.client.get(f"/personal/api/templates/{kind}")
            self.assertEqual(template.status_code, 200)
            self.assertIn(f'filename="{kind}.csv"', template.headers["Content-Disposition"])

    def test_header_only_datasets_and_invalid_utf8(self):
        draft = self.custom(people_csv="person_id,name\n", edges_csv="source_id,target_id\n", owner_key=None)
        preview = self.preview(draft)
        self.assertEqual(preview["valid_profiles"], 0)
        self.assertEqual(preview["errors"], [])
        self.confirm(draft, preview)
        response = self.client.post("/personal/api/import/preview",
                                    content=b'{"people_csv":"\xff"}',
                                    headers={"Content-Type": "application/json"})
        self.assertGreaterEqual(response.status_code, 400)
