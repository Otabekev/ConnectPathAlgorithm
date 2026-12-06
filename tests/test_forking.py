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

    def import_network(self, client, rows, shareable=False):
        owner = self.call(client, "GET", "manage")["owner_id"]
        raw = "First Name,Last Name,Company,Position,URL,Email Address\n"
        raw += "\n".join(f"{name},Example,{company},Engineer,{url},hidden@example.test"
                         for name, company, url in rows)
        data = {"kind": "linkedin", "dataset": "Synthetic", "owner_id": owner,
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
