# ConnectPath

## Personal networks

Open **Personal network** from the home page at `http://127.0.0.1:8000/`.
Import custom people and relationship CSVs or a LinkedIn connections export,
review the preview, then confirm. For LinkedIn imports, choose the contributing
profile that owns the export. You can also add and edit profiles and add known
relationships manually.

Use Connection Hubs to explore contributing accounts, or switch to Organic
Network, Connection Degrees, or Professional Groups. The graph supports name,
company and position search, category and degree filters, and profile inspection.
Personal routes use BFS for the fewest hops and DFS with merge sort for ranked
alternatives, with execution timings. The separate fictional demo supports
weighted routes using Dijkstra and Yen's algorithm.

Personal data is stored locally in the ignored `private_network/network.db`.
Keep the server bound to loopback and use only data you are authorized to
process. Custom IDs identify people within a dataset label. Use a new label
when importing an unrelated ID namespace. Profiles without a reliable shared
ID or URL remain separate, including repeated LinkedIn rows without URLs.
Each known relationship counts as one hop in personal routes. The app stores
provenance for each source label without saving the CSV.
Clear personal data using the dashboard.

See [DEMO_GUIDE.md](DEMO_GUIDE.md) for startup and synthetic examples, and
[ALGORITHM_GUIDE.md](ALGORITHM_GUIDE.md) for the data flow and algorithms.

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

## Quick start (Windows)

Needs Python 3.10 or newer (tested on 3.12).

```powershell
git clone https://github.com/Otabekev/ConnectPathAlgorithm.git
```
```powershell
cd ConnectPathAlgorithm; python -m venv .venv
```
```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```
```powershell
.venv\Scripts\python -m uvicorn app.main:app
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
runs the algorithms directly on it. `engine/db.py` is the only file that knows
the database is SQLite; switching to PostgreSQL would change only that file.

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

Run the full suite:
```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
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
