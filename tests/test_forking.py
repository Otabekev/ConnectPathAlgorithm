"""Authenticated forks over independent client sessions and synthetic exports."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from app.main import create_app
from app.network import NetworkService
from tests.helpers import seed_graph


class TestForking(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.legacy = Path(temp.name) / "personal.db"
        self.legacy.write_bytes(b"Existing private data")
        self.app = create_app(NetworkService(seed_graph()), personal_path=self.legacy)
        self.a, self.b, self.c = (TestClient(self.app) for _ in range(3))
        for client in (self.a, self.b, self.c):
            self.addCleanup(client.close)

    def call(self, client, method, endpoint, status=200, **kwargs):
        result = client.request(method, "/personal/api/" + endpoint, **kwargs)
        self.assertEqual(result.status_code, status, result.text)
        return result.json()

    def register(self, client, letter, status=201, **changes):
        return self.call(client, "POST", "account/register", status, json={
            "name": "Professional " + letter, "email": letter.lower() + "@example.test",
            "linkedin_url": "https://www.linkedin.com/in/synthetic-" + letter.lower(),
            "password": "A classroom password", "password_confirmation": "A classroom password",
        } | changes)

    def import_network(self, client, rows, shareable=False, *, owner=None, dataset="Synthetic"):
        if owner is None:
            owner = self.call(client, "GET", "manage")["owner_id"]
        raw = "First Name,Last Name,Company,Position,URL,Email Address\n"
        raw += "\n".join(f"{name},Example,{company},Engineer,{url},hidden@example.test"
                         for name, company, url in rows)
        data = {"kind": "linkedin", "dataset": dataset, "owner_id": owner,
                "people_csv": raw, "shareable": shareable}
        preview = self.call(client, "POST", "import/preview", json=data)
        self.assertEqual(preview["errors"], [])
        self.call(client, "POST", "import/confirm", json=data | {"token": preview["token"]})

    def graph(self, client):
        return self.call(client, "GET", "graph")

    def node(self, graph, name):
        return next(node for node in graph["nodes"] if node["name"] == name)

    def link(self, client, profile_id, member):
        self.call(client, "POST", f"membership/{profile_id}", json={"code": member["link_code"]})

    def send(self, client, person_id):
        return self.call(client, "POST", f"forks/profile/{person_id}", 201)["id"]

    def approve(self, client, request_id):
        return self.call(client, "POST", f"forks/{request_id}/decision",
                         json={"status": "approved", "authorized": True})

    def test_registration_login_and_private_network(self):
        self.assertEqual(self.a.get("/personal", follow_redirects=False).status_code, 303)
        self.call(self.a, "GET", "graph", 401)
        self.register(self.a, "A", 422, password_confirmation="Different password")
        account = self.register(self.a, "A", linkedin_url="http://uk.linkedin.com/IN/Synthetic-A/?tracking=1")
        self.assertEqual(account["linkedin_url"], "https://www.linkedin.com/in/synthetic-a")
        self.register(self.b, "A", 409)
        self.register(self.b, "B", 409, linkedin_url="https://linkedin.com/in/synthetic-a/")
        self.register(self.b, "B")
        contact = ("Private", "Secret Firm", "https://linkedin.com/in/synthetic-private")
        self.import_network(self.a, [contact])
        node = self.node(self.graph(self.a), "Private Example")
        self.call(self.b, "GET", f"people/{node['id']}", 404)
        self.call(self.b, "PUT", f"profiles/{node['id']}", 422, json={"name": "Changed"})
        self.call(self.a, "POST", "account/logout")
        self.call(self.a, "GET", "graph", 401)
        self.call(self.a, "POST", "account/login", 401,
                  json={"email": "a@example.test", "password": "bad password"})
        self.call(self.a, "POST", "account/login",
                  json={"email": "A@example.test", "password": "A classroom password"})
        self.node(self.graph(self.a), "Private Example")
        self.assertEqual(self.legacy.read_bytes(), b"Existing private data")
        self.assertEqual(self.a.get("/api/graph").json()["stats"]["people"], len(seed_graph()))

    def test_requests_permissions_merge_sync_and_no_onward_sharing(self):
        a_account, b_account, _ = (self.register(client, letter)
                                   for client, letter in zip((self.a, self.b, self.c), "ABC"))
        b = ("B", "Northwind", "http://uk.linkedin.com/in/Synthetic-B/?trk=test")
        a = ("A", "Acme", a_account["linkedin_url"])
        x = ("Same Name", "Robotics Lab", "https://linkedin.com/in/synthetic-x")
        y = ("Same Name", "Biotech Lab", "https://linkedin.com/in/synthetic-y")
        z = ("New", "Energy Lab", "https://linkedin.com/in/synthetic-z")
        private = ("Private", "Private Firm", "https://linkedin.com/in/synthetic-unshared")
        self.import_network(self.a, [b, x], shareable=True)
        self.import_network(self.b, [a, x, y], shareable=True)
        self.import_network(self.b, [private])
        before = self.graph(self.b)
        initial = self.graph(self.a)
        b_id = self.node(initial, "B Example")["id"]
        a_id = initial["source_id"]
        self.assertEqual(self.call(self.a, "GET", f"membership/{b_id}"),
                         {"registered": True, "linked": False, "status": None})
        self.call(self.a, "POST", f"forks/profile/{a_id}", 403)
        self.call(self.a, "POST", f"forks/profile/{b_id}", 403)
        self.call(self.a, "POST", f"membership/{b_id}", 422, json={"code": a_account["link_code"]})
        self.link(self.a, b_id, b_account)
        declined = self.send(self.a, b_id)
        self.call(self.a, "POST", f"forks/profile/{b_id}", 409)
        self.assertEqual(self.call(self.a, "GET", f"membership/{b_id}")["status"], "pending")
        self.assertEqual(self.graph(self.a), initial)
        self.call(self.a, "POST", f"contributors/{declined}/sync", 404)
        self.call(self.c, "POST", f"forks/{declined}/decision", 404,
                  json={"status": "approved", "authorized": True})
        self.call(self.b, "POST", f"forks/{declined}/decision", 422, json={"status": "approved"})
        self.call(self.b, "POST", f"forks/{declined}/decision", json={"status": "declined"})
        self.assertEqual(self.call(self.a, "GET", "forks")["sent"][0]["status"], "declined")
        approved = self.send(self.a, b_id)
        self.approve(self.b, approved)
        self.approve(self.b, approved)
        self.assertEqual(self.graph(self.b), before)
        merged = self.graph(self.a)
        self.assertEqual(merged["stats"]["people"], initial["stats"]["people"] + 1)
        matches = self.call(self.a, "GET", f"search?source={a_id}&q=Biotech+Lab")
        self.assertEqual(matches["results"][0]["hops"], 2)
        y_id = matches["results"][0]["person"]["id"]
        routes = self.call(self.a, "GET", f"routes?source={a_id}&target={y_id}")
        self.assertEqual(routes["shortest"]["hops"], 2)
        self.assertTrue(routes["alternatives"])
        self.assertEqual(set(routes["timings_ms"]), {"bfs", "dfs", "merge_sort"})
        self.assertNotIn("Private Example", {person["name"] for person in merged["nodes"]})
        self.assertIn(b_id, self.call(self.a, "GET", "manage")["fork_hubs"])
        contributor = self.call(self.a, "GET", "contributors")[0]
        self.assertEqual((contributor["hub_id"], contributor["connection_count"]), (b_id, 2))
        self.assertTrue(contributor["synced_at"])
        self.assertNotIn("hidden@example.test", str(self.call(self.a, "GET", "manage")))
        self.import_network(self.b, [y, z], shareable=True)
        after = self.graph(self.a)
        self.assertEqual(self.node(after, "New Example")["hops"], 2)
        self.call(self.a, "POST", f"contributors/{approved}/sync")
        self.assertEqual(self.graph(self.a), after)
        self.assertEqual(self.call(self.a, "GET", "contributors")[0]["version"], 2)
        self.import_network(self.c, [a])
        a_in_c = self.node(self.graph(self.c), "A Example")["id"]
        self.link(self.c, a_in_c, a_account)
        self.approve(self.a, self.send(self.c, a_in_c))
        self.assertNotIn("New Example", {node["name"] for node in self.graph(self.c)["nodes"]})

    def test_revocation_removes_only_unauthorized_data_and_persists(self):
        bob = self.register(self.b, "B")
        casey = self.register(self.c, "C")
        self.register(self.a, "A")
        b = ("Bob", "Local", bob["linkedin_url"])
        c = ("Casey", "Local", casey["linkedin_url"])
        shared_url = "https://linkedin.com/in/shared"
        overlap = ("Overlap", "", "https://linkedin.com/in/overlap")
        private = ("Private", "Private Company", "https://linkedin.com/in/b-private")
        self.import_network(self.a, [b, c])
        initial = self.graph(self.a)
        b_id = self.node(initial, "Bob Example")["id"]
        c_id = self.node(initial, "Casey Example")["id"]
        self.import_network(self.a, [overlap], owner=b_id, dataset="Existing collaborator export")
        self.import_network(self.b, [
            ("Shared", "Bob Company", shared_url),
            ("Overlap", "Contribution only", overlap[2]),
            ("Exclusive", "Exclusive Company", "https://linkedin.com/in/exclusive"),
            ("Voluntary", "Fork-only employer", "https://linkedin.com/in/voluntary"),
        ], shareable=True)
        imported_hub = self.call(self.b, "POST", "profiles", 201, json={"name": "Volunteer"})["id"]
        self.import_network(self.b, [private], owner=imported_hub, dataset="Volunteer export")
        original_b = self.graph(self.b)
        self.link(self.a, b_id, bob)
        self.link(self.a, c_id, casey)
        self.import_network(self.c, [("Alternate", "Casey Company", shared_url)], shareable=True)

        first = self.send(self.a, b_id)
        second = self.send(self.a, c_id)
        self.approve(self.b, first)
        self.approve(self.c, second)
        expanded = self.graph(self.a)
        exclusive_id = self.node(expanded, "Exclusive Example")["id"]
        self.node(expanded, "Shared Example")
        self.assertNotIn("Private Example", [p["name"] for p in expanded["nodes"]])
        voluntary_id = self.node(expanded, "Voluntary Example")["id"]
        self.import_network(self.a, [("Imported", "Independent employer", "https://linkedin.com/in/imported")],
                            owner=voluntary_id, dataset="Later volunteer export")

        self.call(self.a, "POST", f"forks/{first}/revoke", 404)
        self.call(self.c, "POST", f"forks/{first}/revoke", 404)
        self.call(self.b, "POST", f"forks/{first}/revoke")
        self.call(self.b, "POST", f"forks/{first}/revoke")
        self.call(self.b, "POST", f"forks/{first}/decision", 409,
                  json={"status": "approved", "authorized": True})
        self.call(self.a, "POST", f"contributors/{first}/sync", 404)
        self.call(self.a, "GET", f"people/{exclusive_id}", 404)
        self.assertEqual(self.graph(self.b), original_b)
        remaining = self.graph(self.a)
        self.assertEqual(self.node(remaining, "Alternate Example")["company"], "Casey Company")
        self.assertIsNone(self.node(remaining, "Overlap Example")["company"])
        self.assertEqual(self.node(remaining, "Overlap Example")["hops"], 2)
        self.assertIsNone(self.node(remaining, "Voluntary Example")["company"])
        self.assertEqual(self.node(remaining, "Voluntary Example")["degree"], 1)
        self.assertEqual(self.node(remaining, "Imported Example")["degree"], 1)
        self.assertEqual([item["id"] for item in self.call(self.a, "GET", "contributors")], [second])
        self.assertEqual(self.call(self.a, "GET", f"membership/{b_id}")["status"], "revoked")
        self.assertNotIn(f"fork:{first}", [item["origin"] for item in self.call(self.a, "GET", "manage")["evidence"]])

        self.import_network(self.b, [("Later", "New Company", "https://linkedin.com/in/later")], shareable=True)
        restarted = create_app(NetworkService(seed_graph()), personal_path=self.legacy)
        with TestClient(restarted, cookies=self.a.cookies) as requester, TestClient(restarted) as contributor:
            self.call(contributor, "POST", "account/login",
                      json={"email": "b@example.test", "password": "A classroom password"})
            self.node(self.graph(contributor), "Later Example")
            self.assertEqual(self.graph(requester), remaining)
            self.assertEqual(self.call(requester, "GET", "forks")["sent"][1]["status"], "revoked")
            new_request = self.send(requester, b_id)
            self.assertNotEqual(new_request, first)
            self.assertEqual(self.graph(requester), remaining)
            self.approve(contributor, new_request)
            self.node(self.graph(requester), "Later Example")

    def test_revocation_cleans_preupgrade_graph_using_edge_provenance(self):
        requester = self.register(self.a, "A")
        bob = self.register(self.b, "B")
        self.import_network(self.a, [("Bob", "Local", bob["linkedin_url"])])
        before = self.graph(self.a)
        b_id = self.node(before, "Bob Example")["id"]
        self.import_network(self.b, [("Old", "Imported", "https://linkedin.com/in/old")], shareable=True)
        self.link(self.a, b_id, bob)
        request_id = self.send(self.a, b_id)
        self.approve(self.b, request_id)
        self.node(self.graph(self.a), "Old Example")
        with self.app.state.accounts.store(requester["id"]).connect(write=True) as conn:
            for table in ("fork_only_profiles", "fork_profile_details", "fork_provenance_initialized"):
                conn.execute(f"DELETE FROM {table}")
        self.call(self.b, "POST", f"forks/{request_id}/revoke")
        self.assertEqual(self.graph(self.a), before)

    def test_identical_csv_reimport_without_a_url_preserves_counts(self):
        self.register(self.a, "A")
        self.import_network(self.a, [("Same Name", "Company", ""), ("Same Name", "Company", "")])
        before = self.graph(self.a)
        self.assertEqual(before["stats"]["direct"], 2)
        self.import_network(self.a, [("Same Name", "Company", ""), ("Same Name", "Company", "")])
        self.assertEqual(self.graph(self.a), before)
    def test_requester_merges_removes_and_requests_again(self):
        self.register(self.a, "A")
        bob = self.register(self.b, "B")
        self.register(self.c, "C")
        self.import_network(self.a, [("Bob", "Known", bob["linkedin_url"])])
        original = self.graph(self.a)
        b_id = self.node(original, "Bob Example")["id"]
        self.import_network(self.b, [("New", "Fork Lab", "https://linkedin.com/in/fork-contact")], shareable=True)
        source = self.graph(self.b)
        self.link(self.a, b_id, bob)
        first = self.send(self.a, b_id)
        self.approve(self.b, first)
        first_merge = self.graph(self.a)
        new_id = self.node(first_merge, "New Example")["id"]
        self.assertEqual(self.node(first_merge, "New Example")["hops"], 2)
        self.call(self.c, "POST", f"contributors/{first}/remove", 404)
        self.call(self.b, "POST", f"contributors/{first}/remove", 404)
        self.assertEqual(self.call(self.a, "POST", f"contributors/{first}/remove")["status"], "removed")
        self.assertEqual(self.call(self.a, "POST", f"contributors/{first}/remove")["status"], "removed")
        self.assertEqual(self.graph(self.a), original)
        self.assertEqual(self.graph(self.b), source)
        self.call(self.a, "GET", f"people/{new_id}", 404)
        self.call(self.a, "POST", f"contributors/{first}/sync", 404)
        self.call(self.a, "POST", f"forks/{first}/decision", 404, json={"status": "approved"})
        self.call(self.c, "POST", f"forks/{first}/request-again", 404)
        second = self.call(self.a, "POST", f"forks/{first}/request-again", 201)["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.graph(self.a), original)
        self.approve(self.b, second)
        remerged = self.graph(self.a)
        self.assertEqual(remerged["stats"], first_merge["stats"])
        self.assertEqual(self.node(remerged, "New Example")["hops"], 2)
        self.assertEqual(self.graph(self.b), source)

    def test_removing_manual_import_by_exporter_and_label_preserves_other_sources(self):
        self.register(self.a, "A")
        bob = self.register(self.b, "B")
        original = ("Bob", "Known", bob["linkedin_url"])
        shared = ("Shared", "Overlap", "https://linkedin.com/in/overlap")
        only_manual = ("Manual", "Independent", "https://linkedin.com/in/manual-only")
        self.import_network(self.a, [original])
        b_id = self.node(self.graph(self.a), "Bob Example")["id"]
        self.import_network(self.a, [shared, only_manual], owner=b_id, dataset="Imported")
        self.import_network(self.a, [only_manual], owner=b_id, dataset="Retained")
        self.import_network(self.b, [shared], shareable=True)
        self.link(self.a, b_id, bob)
        approved = self.send(self.a, b_id)
        self.approve(self.b, approved)
        self.assertEqual([row["dataset"] for row in self.call(self.a, "GET", "manual-contributors")],
                         ["Imported", "Retained"])
        self.call(self.b, "POST", f"manual-contributors/{b_id}/remove", 404, json={"dataset": "Imported"})
        self.call(self.a, "POST", f"manual-contributors/{b_id}/remove", json={"dataset": "Imported"})
        remaining = self.graph(self.a)
        self.assertEqual(self.node(remaining, "Manual Example")["hops"], 2)
        self.assertEqual(self.node(remaining, "Shared Example")["hops"], 2)
        self.call(self.a, "POST", f"manual-contributors/{b_id}/remove", json={"dataset": "Retained"})
        self.assertNotIn("Manual Example", {node["name"] for node in self.graph(self.a)["nodes"]})
        self.assertEqual(self.node(self.graph(self.a), "Shared Example")["hops"], 2)
        self.call(self.a, "POST", f"contributors/{approved}/remove")
        self.assertNotIn("Shared Example", {node["name"] for node in self.graph(self.a)["nodes"]})
        self.assertEqual(self.node(self.graph(self.a), "Bob Example")["hops"], 1)
