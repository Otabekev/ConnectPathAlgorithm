# ConnectPath

## Quick start (Windows CMD)

Use Python 3.10 or newer. Open Command Prompt in the repository root.

On a fresh checkout, create the environment and install dependencies:

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start ConnectPath:

```bat
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

FastAPI serves both the API and the browser frontend. Open
[Demo Network](http://127.0.0.1:8000/) or
[My Network](http://127.0.0.1:8000/personal). Cytoscape.js ships in the repository.
On first launch, the server seeds the fictional `connectpath.db` if needed.
New accounts get separate graphs under `private_network/`. The launch command
turns off HTTP access logging so personal search queries do not appear in
the terminal.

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
   last synchronization time. **View Hub** expands the approved fork and
   highlights its connections. Clicking that hub in the graph does the same.
   An authorized update to the contributor's export automatically updates
   approved networks. **Sync Network** checks for an update on demand.
6. A contributor can use **Fork Requests → Incoming requests → Revoke access**
   on an approved request. The request becomes **Revoked** and the recipient
   loses the data backed solely by that grant. A new request needs fresh approval.

### Repeat a fork without resetting the database

After rehearsal, A opens **Contributors → Remove Fork** for B and confirms.
A's graph drops the data supported solely by that fork and recalculates the
counts and connection degrees. B's account, export, and graph remain available.
For the next run, A can open B's profile and send another request, or use **Fork
Requests → Sent requests → Request Again** on the removed fork. B approves the
new request from **Incoming requests**.

On **Contributors**, use **Manual contributor imports → Remove Import** to
remove one manually imported LinkedIn dataset. The list distinguishes exports
by contributor and dataset label. Other imports, approved forks, and your own
LinkedIn export remain available. You can reimport the original CSV later.
Older imports with no recorded contributing profile may need to be managed as
individual relationships because their source cannot be identified reliably.

My Network uses the Connection Hubs layout. Collapsed forked hubs show a
limited preview and report visible and total contact counts. Expanded forked
hubs show all contacts allowed by the active category and degree filters.
Search by name, company, or position. Professional categories are inferred
from saved job titles at display time. Existing imports are classified
without reimporting them. The route panel shows the BFS shortest path,
bounded DFS alternatives ranked by merge sort, and algorithm timings.

### Account storage and sharing limits

- SQLite stores accounts, hashed session tokens, confirmed account links and fork
  permissions in `private_network/network.accounts/accounts.db`. Werkzeug hashes
  passwords with scrypt. Session cookies expire after 14 days and are scoped to
  personal mode. The personal site and APIs require local same-origin access.
- Each account has an independent SQLite graph database in the same ignored
  directory. The existing schema stores profiles, relationships and provenance.
  Additional tables store eligible source contacts, the export version and the
  version applied to each approved fork. Revocations are recorded in the account
  database alongside requester removals. Per-fork provenance lets the app
  remove a shared copy while keeping independent imports and other approved forks.
  Each graph merge or removal runs in one transaction. Existing account stores
  are upgraded in place. Stop the server and back up the ignored
  `private_network` directory before upgrading an existing installation.
- The older `private_network/network.db` is kept in place. Existing data has no
  automatic account assignment. Import a source file again under the desired
  account to use it there. Account creation does not migrate the legacy database.
- A confirmation code establishes an association between ConnectPath profiles.
  LinkedIn ownership and email addresses are self-reported. Shareable contacts
  need a normalizable LinkedIn profile URL. Sharing copies names, companies,
  positions and profile URLs. Imported email addresses, connection dates,
  credentials and previously received forks are excluded.
- Synchronization adds contacts from subsequent shareable exports. A missing
  row in an updated CSV does not remove a previously shared contact. Revoking
  the grant removes its graph data and prevents future synchronization. The app
  cannot recall data the requester saved elsewhere. Older installs tracked
  relationship sources but not the source of fields on overlapping profiles.
  Upgrades preserve independently evidenced legacy profiles and their existing
  fields, which cannot be attributed retroactively.
- A profile needs a usable LinkedIn `/in/` URL for account matching and sharing.
  Rows without URLs can still be imported privately. Reimporting the exact file
  for the same contributing profile reuses unidentified rows. Changed exports
  with missing URLs cannot be reliably deduplicated.

### Test with your own exports

1. Start the local server from the repository root. Open
   `http://127.0.0.1:8000/personal` in two different browsers or two separate
   browser profiles on that computer. Both sessions should use the same server.
2. Register your own ConnectPath accounts with your actual LinkedIn profile URLs.
   In each account, open **My Network → Import CSV**, select **LinkedIn
   connections**, and choose the exporting profile and its `Connections.csv`.
   B should mark B's own export shareable if authorized. A only needs to mark
   A's export shareable if A also wants to contribute. Preview and confirm.
3. Previously collected exports can be imported under the actual contributing
   professional's profile. Create that profile with the **People and account
   owner** controls if needed, choose it as the contributor, and leave the
   sharing checkbox clear. The graph can show these existing hubs alongside
   approved forks. Keep the original exports and the local database private.
4. For the presentation, pick an existing known connection between A and B
   and identify one authorized contact from B's export who has a profile URL
   and is absent from A's graph. If B's row in A's export has a blank URL,
   update the existing profile with the correct URL after confirming the
   identity directly. Account matching never guesses from names.
5. In B's browser, open **Account** and give the confirmation code directly
   to A. In A's graph, open B's profile and enter the code. Confirm the
   card displays **ConnectPath member**. Prepare both sessions before presenting.

### Two- to three-minute classroom walkthrough

1. In A, show **My Network** with A as the starting profile. Note the people,
   connections, and reachable counts. Open B's card and select **Request Network
   Fork**. Point out the pending state.
2. In B, show the original counts briefly. Open **Fork Requests → Incoming
   requests**, confirm authorization, and approve A's request.
3. In A, return to **My Network** and compare the counts. Open **Contributors
   → View Hub** and show B's shared-contact count and hub.
4. In A's graph search, find the prepared contact by name or company, open the
   profile, and select **Route to here**. Show the BFS route through B and the
   degree from A. Available DFS alternatives and timings appear in the route
   results. Return to B's **My Network** to confirm its counts are unchanged.
5. After presenting, optionally test **Revoke access** in B's incoming
   requests. In A, check that B's approved contributor entry disappears and
   the fork-only contact and route are unavailable. Independently imported
   relationships remain. Restart the server from the same repo and log back in
   to verify the saved networks and request history.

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

## Using Demo Network

- **Demo cases** (top row): one click each for the three presentation cases.
  1. The shortest route to Tim Park (BFS).
  2. Shortest vs. strongest, with the ranked alternatives.
  3. Search "AI Engineer", ranked by reachability, including a person with no available path.
- **Find a route:** choose *Start from* and *Reach* (type a name and press Enter).
  You see the shortest route (BFS, **blue dashed**), the strongest route (Dijkstra,
  **orange**), the top-K alternatives (Yen's; click one to show it in **purple**),
  DFS routes within the selected hop and result limits, and algorithm timings.
- **Search role or company:** everyone matching a job title or company, ranked by
  route cost, then hops, then name. People with no route are listed last, not dropped.
- **The graph:** people are arranged in **rings by BFS distance** from the start
  profile: direct contacts on ring 1, their contacts on ring 2, and so on. Thicker
  lines are stronger relationships. Click a person for their profile, then
  *Route to here* or *Start from here*.

The Python engine computes routes, ranked route search results, and BFS hop
levels. The browser handles graph layout, visual filters, and graph-search
matching.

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

### Algorithms and source files

| Algorithm or structure | Source | Current use |
|---|---|---|
| Breadth-first search and linked queue | [`engine/bfs.py`](engine/bfs.py), [`engine/linked_queue.py`](engine/linked_queue.py) | Fewest-hop paths, connection degrees, and reachability in both views |
| Iterative depth-first search and stack | [`engine/dfs.py`](engine/dfs.py), [`engine/stack.py`](engine/stack.py) | Bounded simple-route enumeration in both views and connected component counts in My Network |
| Dijkstra and binary min-heap | [`engine/dijkstra.py`](engine/dijkstra.py), [`engine/min_heap.py`](engine/min_heap.py) | Lowest-cost demo routes using cost `11 - strength` |
| Yen’s K-shortest loopless paths | [`engine/yen.py`](engine/yen.py) | Ranked weighted route alternatives in Demo Network |
| Binary search tree and name index | [`engine/bst.py`](engine/bst.py), [`engine/search.py`](engine/search.py) | Name-prefix lookup in both views |
| Stable merge sort and route reconstruction | [`engine/merge_sort.py`](engine/merge_sort.py), [`engine/paths.py`](engine/paths.py) | Route and search ranking, with predecessor-based path reconstruction |
| Ranked company and position search | [`engine/search.py`](engine/search.py), [`app/personal.py`](app/personal.py) | Demo ranks by weighted cost, hops and name. My Network ranks by match quality, BFS hops and name |
| Undirected adjacency-map graph | [`engine/graph.py`](engine/graph.py) | Weighted demo edges and unit-cost personal edges |
| CSV identity matching and contributor provenance | [`app/import_csv.py`](app/import_csv.py), [`app/personal.py`](app/personal.py), [`app/forks.py`](app/forks.py) | Transactional imports, deduplication, permissioned synchronization and source-specific removal |
| Title classification and hub presentation | [`frontend/graph.js`](frontend/graph.js) | Keyword categories, visibility filters, and rendering of collapsed and expanded hubs |

[ALGORITHM_GUIDE.md](ALGORITHM_GUIDE.md) contains worked examples and complexity
analysis.

---

## Correctness

From the repository root in Windows CMD, run the Python and browser-logic
suites. The JavaScript tests use Node.js and its built-in test runner.
Node.js is only needed for these tests.

```bat
.venv\Scripts\python.exe -m unittest discover -s tests -t .
node --test tests\test_hub_overview.cjs tests\test_professional_categories.cjs
```

The HTTP and account tests use temporary databases and synthetic datasets.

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
| `test_forking.py` | independent sessions, account linking, fork permissions, merging, synchronization, revocation, restart persistence and onward-sharing isolation |
| `test_personal.py` | CSV validation and deduplication, contributor provenance, personal routes and search |
| `test_hub_overview.cjs` | fork visibility, spacing, highlighting, filters, and collapse in a 1,200-profile graph |
| `test_professional_categories.cjs` | title classification, overlapping categories, and Demo Network categories |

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

These are the public Demo Network endpoints. My Network uses authenticated
`/personal/api/` endpoints. See the [interactive API docs](http://127.0.0.1:8000/docs) for route definitions.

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

`CONNECTPATH_DB` overrides the fictional demo database path. Personal account
files are stored separately under `private_network/`.

---

## Credits

- Graph drawing: [Cytoscape.js](https://js.cytoscape.org/) 3.30.4, MIT license
  (`frontend/vendor/cytoscape.LICENSE.txt`).
- Developed with AI assistance. See [ALGORITHM_GUIDE.md](ALGORITHM_GUIDE.md).
