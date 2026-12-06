"""
End-to-end: the REAL server, over REAL HTTP.

The other API tests call FastAPI in-process. This one does what a user's browser
does: it starts `uvicorn` as a separate process, pointed (via CONNECTPATH_DB) at
a database file that does not exist yet, and talks to it over the network.
That covers what in-process tests can't: startup, building the database from
the seed file on a fresh clone, serving the page and its static files, and the
JSON going over the wire.

It also checks that the endpoints AGREE with each other, the way the page
combines them: every route edge exists in /api/graph with the same strength;
a search result's cost equals the strongest route to that person; each
profile's degree matches the edges in /api/graph.
"""
import http.client
import http.cookiejar
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from data.network import build_network

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TestEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows may hold the stopped server's files a moment
        tmp = Path(cls.tmp.name)
        cls.db = tmp / "fresh.db"                    # does not exist yet
        cls.log_path = tmp / "server.log"
        cls.log = open(cls.log_path, "w", encoding="utf-8")
        port = free_port()
        cls.base = f"http://127.0.0.1:{port}"
        server = (
            "import sys, uvicorn; from pathlib import Path; from app.main import create_app; "
            "uvicorn.run(create_app(personal_path=Path(sys.argv[1])), "
            "host='127.0.0.1', port=int(sys.argv[2]))"
        )
        cls.proc = subprocess.Popen(
            [sys.executable, "-c", server, str(tmp / "personal.db"), str(port)],
            cwd=ROOT, env=dict(os.environ, CONNECTPATH_DB=str(cls.db)),
            stdout=cls.log, stderr=subprocess.STDOUT,
        )
        deadline = time.time() + 30
        while True:
            if cls.proc.poll() is not None:
                log = cls.server_log()
                cls._stop()
                raise RuntimeError("server exited during startup:\n" + log)
            try:
                urllib.request.urlopen(cls.base + "/health", timeout=1).close()
                break
            except OSError:
                if time.time() > deadline:
                    log = cls.server_log()
                    cls._stop()
                    raise RuntimeError("server did not start in 30 s:\n" + log)
                time.sleep(0.2)

    @classmethod
    def tearDownClass(cls):
        cls._stop()

    @classmethod
    def _stop(cls):
        conn = cls.__dict__.get("_conn")
        if conn is not None:
            conn.close()
            cls._conn = None
        if cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait()
        if not cls.log.closed:
            cls.log.close()
        cls.tmp.cleanup()

    @classmethod
    def server_log(cls):
        cls.log.flush()
        return cls.log_path.read_text(encoding="utf-8", errors="replace")

    # ---- HTTP helpers ------------------------------------------------------
    def get(self, path):
        # One kept-alive connection, reused like a browser does. (Opening a
        # fresh connection for each of hundreds of requests sometimes lost a
        # response body on Windows.)
        conn = type(self).__dict__.get("_conn")
        if conn is None:
            host, port = self.base.split("//")[1].split(":")
            conn = http.client.HTTPConnection(host, int(port), timeout=10)
            type(self)._conn = conn
        conn.request("GET", path)
        r = conn.getresponse()
        return r.status, r.getheader("content-type", ""), r.read().decode("utf-8")

    def get_json(self, path):
        status, ctype, body = self.get(path)
        self.assertEqual(status, 200, f"{path}: {body}")
        self.assertIn("application/json", ctype)
        return json.loads(body)

    def q(self, text):
        return urllib.parse.quote(text)

    # ---- tests -------------------------------------------------------------
    def test_fresh_clone_builds_its_database(self):
        self.assertTrue(self.db.exists(), "server should have created the database")
        self.assertGreater(self.db.stat().st_size, 0)
        self.assertIn("building it from data/network.py", self.server_log())
        _, people, connections = build_network()
        self.assertEqual(self.get_json("/health"),
                         {"status": "ok", "people": len(people), "connections": len(connections)})

    def test_page_and_every_asset_it_references_load(self):
        status, ctype, html = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        local_assets = re.findall(r'(?:src|href)="(/static/[^"]+)"', html)
        self.assertGreaterEqual(len(local_assets), 2)            # styles.css and app.js
        for asset in local_assets:
            status, _, body = self.get(asset)
            self.assertEqual(status, 200, asset)
            self.assertGreater(len(body), 1000, asset)

    def test_personal_import_and_analysis_over_http(self):
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

        def get(path):
            with opener.open(self.base + path, timeout=10) as response:
                return response.read()

        def post(path, data):
            request = urllib.request.Request(
                self.base + "/personal/api/" + path, data=json.dumps(data).encode(),
                headers={"Content-Type": "application/json", "Origin": self.base},
            )
            with opener.open(request, timeout=10) as response:
                return json.load(response)

        post("account/register", {
            "name": "Synthetic owner", "email": "owner@example.test",
            "linkedin_url": "https://www.linkedin.com/in/synthetic-owner",
            "password": "Classroom password", "password_confirmation": "Classroom password",
        })
        self.assertIn(b"Preview import", get("/personal"))
        draft = {
            "kind": "custom", "dataset": "classroom-http", "owner_key": "1",
            "people_csv": (ROOT / "samples" / "people.csv").read_text(encoding="utf-8").replace(
                "https://example.test/profiles/seoyun", "https://www.linkedin.com/in/synthetic-owner"),
            "edges_csv": (ROOT / "samples" / "connections.csv").read_text(encoding="utf-8"),
        }
        preview = post("import/preview", draft)
        self.assertEqual(preview["valid_profiles"], 5)
        self.assertEqual(preview["valid_relationships"], 4)
        self.assertEqual(preview["errors"], [])
        self.assertEqual(json.loads(get("/personal/api/graph"))["stats"]["people"], 1)
        post("import/confirm", draft | {"token": preview["token"]})
        graph = json.loads(get("/personal/api/graph"))
        self.assertEqual(graph["stats"]["components"], 2)
        self.assertEqual(graph["stats"]["indirect"], 1)
        personal_routes = json.loads(get("/personal/api/routes?source=1&target=2"))
        self.assertIsNone(personal_routes["strongest"])
        self.assertEqual(personal_routes["shortest"]["hops"], 1)
        self.assertEqual(self.get_json("/api/graph")["stats"]["people"], 500)

    def test_route_workflow_like_the_page(self):
        graph = self.get_json("/api/graph")
        source = graph["stats"]["default_source_id"]
        rings = self.get_json(f"/api/graph?source={source}")
        self.assertEqual({n["id"]: n["hops"] for n in rings["nodes"]}[source], 0)

        tim = self.get_json(f"/api/people?q={self.q('Tim Park')}&limit=1")[0]
        r = self.get_json(f"/api/routes?source={source}&target={tim['id']}&k=5&max_hops=4&max_routes=50")
        self.assertEqual([p["name"] for p in r["shortest"]["people"]], ["You", "Ali Hassan", "Tim Park"])
        self.assertEqual([p["name"] for p in r["strongest"]["people"]],
                         ["You", "Bob Chen", "Fred Owusu", "Tim Park"])
        self.assertEqual(r["strongest"]["cost"], 7)

        # Every edge of every route shown on the page must exist in the graph
        # the page draws, with the same strength and cost.
        edges = {(e["source"], e["target"]): e for e in graph["edges"]}
        routes = [r["shortest"], r["strongest"], *r["alternatives"], *r["dfs"]["routes"]]
        self.assertGreater(len(routes), 10)
        for route in routes:
            for e in route["edges"]:
                key = (min(e["source"], e["target"]), max(e["source"], e["target"]))
                self.assertIn(key, edges)
                self.assertEqual(e["strength"], edges[key]["strength"])
                self.assertEqual(e["cost"], edges[key]["cost"])
            self.assertEqual(route["cost"], sum(e["cost"] for e in route["edges"]))

    def test_search_agrees_with_routes(self):
        source = self.get_json("/api/graph")["stats"]["default_source_id"]
        for query in ("AI Engineer", "Samsung", "engineer"):
            s = self.get_json(f"/api/search?source={source}&q={self.q(query)}")
            self.assertGreater(s["total"], 0, query)
            for m in s["results"]:
                r = self.get_json(f"/api/routes?source={source}&target={m['person']['id']}&k=1")
                self.assertEqual(r["reachable"], m["reachable"], m["person"]["name"])
                if m["reachable"]:
                    self.assertEqual(m["cost"], r["strongest"]["cost"], m["person"]["name"])
                    self.assertEqual(m["hops"], r["shortest"]["hops"], m["person"]["name"])

    def test_profiles_agree_with_the_graph(self):
        graph = self.get_json("/api/graph")
        touching = {n["id"]: {} for n in graph["nodes"]}
        for e in graph["edges"]:
            touching[e["source"]][e["target"]] = e["strength"]
            touching[e["target"]][e["source"]] = e["strength"]
        for node in graph["nodes"]:
            p = self.get_json(f"/api/people/{node['id']}")
            self.assertEqual(p["degree"], len(touching[node["id"]]), p["name"])
            self.assertEqual({c["person"]["id"]: c["strength"] for c in p["connections"]},
                             touching[node["id"]], p["name"])

    def test_errors_over_http(self):
        status, ctype, body = self.get("/api/people/999")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body), {"detail": "Person 999 not found"})
        status, _, _ = self.get("/api/routes?source=1&target=3&max_hops=99")
        self.assertEqual(status, 422)
        status, _, _ = self.get("/static/does-not-exist.js")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
