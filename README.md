# ConnectPath

## My Network and collaborative forks

ConnectPath is a standalone algorithms-course prototype for permission-based
network sharing. LinkedIn provides a downloadable CSV to its users. ConnectPath
processes that file on the local server and has no OAuth, scraping, account
verification, or live LinkedIn integration.

1. Open **My Network** from the demo home page. Sign up with your name, email,
   LinkedIn profile URL, and a password of at least 12 characters. Use your
   email and password on subsequent visits. **Log Out** ends the browser session.
2. Under **Import CSV**, select **LinkedIn connections**, choose the exporting
   profile and the CSV, then preview and confirm. Select the sharing checkbox
   only when importing your own export and you are authorized to share its
   eligible contacts. Custom CSV and manually entered relationships are
   available for private analysis.
3. Select a known connection in the graph or its search results. ConnectPath
   matches normalized LinkedIn profile URLs. For a registered URL, obtain the
   confirmation code directly from that account holder (under **Account**) and
   enter it in the profile card. **Request Network Fork** adds a pending entry
   in **Fork Requests → Sent requests**.
4. The recipient opens **Fork Requests → Incoming requests**, reviews the
   requester and scope, confirms authorization, and chooses **Approve** or
   **Decline**. Approval copies eligible contacts from the recipient's
   shareable exports. The original network stays with the contributor.
5. Open **Contributors** to see the contact count, synchronization status and
   last synchronization time. **View Hub** opens the contributor in the graph.
   An authorized update to the contributor's export automatically updates
   approved networks. **Sync Network** also checks for an update on demand.

The personal graph supports Connection Hubs, Organic Network, Connection
Degrees and Professional Groups. Search by name, company or position, and
filter by professional category or connection degree. BFS computes the
fewest-hop introduction route and connection degrees. DFS finds alternatives
within the selected hop limit, and merge sort ranks the routes. The route
panel reports measured algorithm timings. Demo Network keeps the fictional
weighted graph and its Dijkstra and Yen route options.

### Account storage and sharing limits

- SQLite stores accounts, hashed session tokens, confirmed account links and fork
  permissions in `private_network/network.accounts/accounts.db`. Werkzeug hashes
  passwords with scrypt. Session cookies expire after 14 days and are scoped to
  personal mode. The personal site and APIs require local same-origin access.
- Each account has an independent SQLite graph database in the same ignored
  directory. The existing schema stores profiles, relationships and provenance.
  Additional tables store eligible source contacts, the export version and the
  version applied to each approved fork. Each fork merge runs in one transaction.
- The older `private_network/network.db` is kept in place. Existing data has no
  automatic account assignment. Import a source file again under the desired
  account to use it there. Account creation does not migrate the legacy database.
- A confirmation code establishes an association between ConnectPath profiles.
  LinkedIn ownership and email addresses are self-reported. Shareable contacts
  need a normalizable LinkedIn profile URL. Sharing copies names, companies,
  positions and profile URLs. Imported email addresses, connection dates,
  credentials and previously received forks are excluded.
- Synchronization is additive. A new CSV can add contacts, and an absent row does
  not revoke previously shared access. Revocation and removal of a contributor
  are outside this prototype. The graph only uses recorded relationships, so a
  contributor without a known path can appear as an unreachable hub.

### Two-browser demo

Use two profiles or separate browsers on the same local server. Register Alice
with `https://www.linkedin.com/in/demo-alice` and Bob with
`https://www.linkedin.com/in/demo-bob`, using distinct synthetic
`@example.test` email addresses.

Save the first block as Alice's CSV and the second as Bob's CSV.

```csv
First Name,Last Name,Company,Position,URL
Bob,Example,Northwind,Engineer,https://www.linkedin.com/in/demo-bob
Casey,Example,Acme,Analyst,https://www.linkedin.com/in/demo-casey
```

```csv
First Name,Last Name,Company,Position,URL
Casey,Example,Acme,Analyst,https://www.linkedin.com/in/demo-casey
Dana,Example,Robotics Lab,Engineer,https://www.linkedin.com/in/demo-dana
```

1. Import the two files independently. Mark Bob's export shareable.
2. In Alice's graph, search for Bob by name, confirm the link using Bob's
   **Account** code, then send a fork request. Check **Sent requests** for pending.
3. In Bob's session, approve from **Incoming requests** and confirm authorization.
4. In Alice's session, check the approved request and select **View Hub** under
   **Contributors**. Search by company for Robotics Lab, open Dana and choose
   **Route to here**. The shortest route is Alice → Bob → Dana. DFS also finds
   Alice → Casey → Bob → Dana. Review the timings under the route results.
5. Add the line below to Bob's CSV and import it as shareable. Search Alice's
   network for Energy Lab and check that Eli is second degree. **Contributors**
   shows three shared contacts. Use **Sync Network** again and verify the
   contact count stays at three.

```csv
Eli,Example,Energy Lab,Engineer,https://www.linkedin.com/in/demo-eli
```

See [DEMO_GUIDE.md](DEMO_GUIDE.md) for the original network demonstrations and
[ALGORITHM_GUIDE.md](ALGORITHM_GUIDE.md) for the algorithms.

**Find the best way to reach a professional through mutual contacts.**

ConnectPath is a LinkedIn-inspired web app for an algorithms course. Pick a
starting profile and a person you want to meet, for example an AI engineer at
Samsung, and it finds the chains of introductions that connect you, compares them,
and shows them on a graph of the network.

The network is a weighted graph: people are nodes, and each connection has a
relationship strength from 1 (acquaintance) to 10 (close colleague). "Best" has
more than one meaning, so the app answers several questions:

| Question | Algorithm |
|---|---|
| What is the route with the **fewest introductions**? | BFS with a queue |
| What is the **strongest** route (lowest total cost, cost = 11 − strength)? | Dijkstra with a binary min-heap |
| What are the **next-best routes**, in order? | Yen's K-shortest-paths, built on our Dijkstra |
| What are **all routes** up to a few hops? | DFS with a stack |
| Who is called "Ti…"? | Binary search tree (prefix search) |
| Which AI engineers can I reach, **easiest first**? | Dijkstra + BFS, ranked with merge sort |

**Every algorithm and data structure is written by hand.** No `heapq`, `deque`,
`sorted()`/`.sort()`, `bisect` or `networkx`, and a test enforces it (see
[Correctness](#correctness)). Libraries are used only for plumbing: FastAPI for
the web server, SQLite for storage, Cytoscape.js for drawing the graph.

The demo network is fictional: 500 profiles for the demo (a hand-made 24-person core
plus 476 generated people), and larger generated ones for the performance experiments. It is not real LinkedIn data, and strengths are
illustrative.

---

## Quick start (Windows CMD)

From the repository root, with Python 3.10 or newer installed:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. On first start the server builds the database
(`connectpath.db`) by itself. (If you ran an older version, run `load_seed.py` once.) Everything runs offline:
Cytoscape.js is included in `frontend/vendor/`.

Other entry points:

| Command | What it does |
|---|---|
| `.venv\Scripts\python -m unittest discover -s tests -t .` | all tests (about 20 s) |
| `.venv\Scripts\python demo.py` | the three demo cases in the terminal, no browser |
| `.venv\Scripts\python load_seed.py` | rebuild the database from the seed file |
| `.venv\Scripts\python -m perf.benchmark` | re-run the performance experiments (about 3 min) |
| http://127.0.0.1:8000/docs | interactive API documentation |
| http://127.0.0.1:8000/performance | performance results with charts |

---

## Using the app

- **Demo cases** (top row): one click each for the three presentation cases.
  1. The shortest route to Tim Park (BFS).
  2. Shortest vs. strongest, with the ranked alternatives.
  3. Search "AI Engineer", ranked by reachability, including a person with no available path.
- **Find a route:** choose *Start from* and *Reach* (type a name and press Enter).
  You see the shortest route (BFS, **blue dashed**), the strongest route (Dijkstra,
  **orange**), the top-K alternatives (Yen's; click one to show it in **purple**),
  every DFS route within the hop limit, and how long each algorithm took.
- **Search role or company:** everyone matching a job title or company, ranked by
  route cost, then hops, then name. People with no route are listed last, not dropped.
- **The graph:** people are arranged in **rings by BFS distance** from the start
  profile: direct contacts on ring 1, their contacts on ring 2, and so on. Thicker
  lines are stronger relationships. Click a person for their profile, then
  *Route to here* or *Start from here*.

The browser only displays results. Every route, ranking and ordering, including
the ring levels, is computed by the Python engine and fetched from the API.

---

## How it works

```
 browser (frontend/)            FastAPI (app/)                 engine/ (hand-written)
 ───────────────────            ──────────────                 ──────────────────────
 index.html, app.js   ── GET /api/routes ──►  api.py  ──►  network.py ──► bfs.py       ─┐
 Cytoscape graph      ◄──── JSON ──────────   schemas.py       │          dijkstra.py   │ uses: linked_queue.py
 performance page                                              │          yen.py        │       min_heap.py
                                                               │          dfs.py        │       stack.py
                                                               │          search.py     │       bst.py
                                                               ▼                         │       merge_sort.py
                                               graph loaded once at startup ◄── db.py ◄── SQLite (connectpath.db)
```

The graph is read from SQLite once at startup and kept in memory, so each request
runs the algorithms directly on it. Account-mode graphs are rebuilt from the signed-in user's SQLite database so each request uses current relationships and search indexes.

### The engine, file by file

| File | What it is | Complexity |
|---|---|---|
| `linked_queue.py` | FIFO queue on a singly linked list | O(1) enqueue/dequeue |
| `stack.py` | LIFO stack on a dynamic array | O(1) push/pop |
| `min_heap.py` | Binary min-heap priority queue (array, sift up/down) | O(log n) push/pop |
| `bst.py` | Binary search tree: name index, pruned prefix search, all iterative | O(log n) average, O(n) worst |
| `merge_sort.py` | Stable merge sort | O(n log n) |
| `graph.py` | Adjacency-map graph; edge cost = 11 − strength | O(V + E) memory |
| `bfs.py` | Fewest-hops route | O(V + E) |
| `dijkstra.py` | Lowest-cost route, with lazy deletion | O((V + E) log V) |
| `yen.py` | K cheapest loopless routes | O(K · L · (V + E) log V) |
| `dfs.py` | Every route within a hop limit | O(b^d) |
| `search.py` | Name search (BST) and ranked title/company search | O((V + E) log V + m log m) |
| `paths.py` | Route type, path reconstruction, route ranking | — |
| `db.py` | Database access (plumbing) | — |

Every file opens with a docstring explaining the idea, why it is correct, and
its complexity.

---

## Correctness

Run the full suite in Windows CMD:
```bat
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

| File | What it checks |
|---|---|
| `test_structures.py` | queue, stack, heap, BST (including a 3,000-deep degenerate tree), merge sort (including stability) |
| `test_pathfinding.py` | BFS, Dijkstra, DFS and Yen on the seed network, against a **brute-force oracle** that walks every simple path and shares no code with the engine |
| `test_random_graphs.py` | the same checks on **300 random graphs**: disconnected, dense, and full of ties |
| `test_search.py` | name search, ranked title/company search |
| `test_api.py` | every endpoint, including "no path" and bad input |
| `test_end_to_end.py` | the **real server** on an empty folder over real HTTP; the endpoints cross-checked against each other |
| `test_perf.py` | the network generator, the benchmark harness, the Performance page |
| `test_no_libraries.py` | reads `engine/`, `app/` and `perf/` as syntax trees and fails on `heapq`, `deque`, `sorted()`, `.sort()`, `bisect` or `networkx` |
| `test_network.py` | the 500-person network: reproducible, connected except Leo, and the demo answers identical to the 24-person core's |
| `test_db_loading.py` | the graph read from SQLite equals the seed file |
| `test_forking.py` | independent sessions, account linking, fork permissions, merging, synchronization and onward-sharing isolation |
| `test_personal.py` | CSV validation and deduplication, contributor provenance, personal routes and search |

[`docs/demo-verification.md`](docs/demo-verification.md) works the three demo
cases by hand, including the engine's step-by-step Dijkstra trace.

---

## Performance

`python -m perf.benchmark` generates networks from 250 to 16,000 people
(`perf/generate.py`: fixed seeds, always connected), times the algorithms, and
writes [`perf/RESULTS.md`](perf/RESULTS.md) and the data behind the
**Performance** page. Each experiment tests one claim from the complexity
analysis. In the committed run:

| Claim | Predicted | Measured |
|---|---|---|
| BFS is O(V + E) | ×2.00 per doubling of the network | ×2.14 |
| Dijkstra is O((V + E) log V) | ×2.18 | ×2.15 |
| Merge sort is O(n log n) | ×2.18 | ×2.20 |
| BST lookup is O(log n) | ×1.09 | ×1.10 |
| DFS is exponential in depth | ×b per extra hop | ×5.5 to ×7.9 per hop |
| A BST's worst case is O(n) | height n when names arrive sorted | height 4,000 vs. 27 for random order |

Absolute times depend on the machine (two runs on one laptop differed by up to
2×); the ratios between sizes are what test the claims. Timing is done like
`timeit`: garbage collection paused, best of 3, median over random start/target
pairs.

To run the app on a large generated network:
```powershell
.venv\Scripts\python -m perf.generate --people 5000
```
```powershell
$env:CONNECTPATH_DB = "data\generated_5000.db"; .venv\Scripts\python -m uvicorn app.main:app
```

---

## API

| Endpoint | Returns | Uses |
|---|---|---|
| `GET /api/people?q=ti&limit=10` | people whose name starts with `q`, alphabetical | BST |
| `GET /api/people/{id}` | one profile and its connections, strongest first | merge sort |
| `GET /api/graph?source=1` | all people and connections; with `source`, each person's BFS distance | graph, BFS |
| `GET /api/routes?source=1&target=3&k=5&max_hops=4&max_routes=20` | shortest, strongest, top-K alternatives, DFS routes, per-algorithm timings | BFS, Dijkstra, Yen, DFS, merge sort |
| `GET /api/search?source=1&q=AI Engineer` | title/company matches ranked by cost, then hops, then name | Dijkstra, BFS, merge sort |
| `GET /api/performance` | the latest benchmark results | — |

"No path" is a normal answer (`reachable: false` with a message); an unknown
person returns 404. `max_hops` is capped at 6 because DFS work grows
exponentially with it.

---

## Project layout

| Path | Contents |
|---|---|
| `engine/` | the hand-written data structures and algorithms |
| `app/` | FastAPI: `main.py` (app), `api.py` (endpoints), `network.py` (engine bridge), `schemas.py` (response shapes) |
| `frontend/` | the web page (`index.html`, `app.js`, `styles.css`), the Performance page, and `vendor/` (Cytoscape.js) |
| `data/` | `schema.sql`, `seed_network.py` (hand-made core) and `network.py` (the 500-person demo network) |
| `perf/` | network generator, benchmark, and the latest results |
| `tests/` | the test suite |
| `docs/` | `demo-verification.md` (demo cases by hand) and `demo-script.md` (presentation run-sheet) |
| `load_seed.py`, `demo.py` | rebuild the database; terminal demo |
| `CONNECTPATH_TODO.md` | the project plan with time estimates |

Configuration: `CONNECTPATH_DB` points the app at a different database file.

---

## Credits

- Graph drawing: [Cytoscape.js](https://js.cytoscape.org/) 3.30.4, MIT license
  (`frontend/vendor/cytoscape.LICENSE.txt`).
- Developed with AI assistance (Claude), which the course permits for this project.
