# ConnectPath

Find the best introduction route to reach a professional through mutual contacts.
A weighted graph of people where edge weight = relationship strength (1–10); we find
routes by fewest hops (BFS), strongest total path (Dijkstra), and ranked alternatives
(DFS / K-shortest-paths), plus name search (BST) and ranking (merge sort).

## Ground rule: algorithms are hand-written
Everything in `engine/` is written from scratch — **no** `heapq`, `collections.deque`,
`sorted()`/`.sort()`/`bisect`, or `networkx`. We build our own binary min-heap, queue,
stack, BST, and merge sort. Libraries are used **only** for non-algorithm plumbing
(FastAPI, the DB driver, Cytoscape.js rendering).

## Run it locally (Windows)
```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload
```
Then open http://127.0.0.1:8000. Interactive API docs are at http://127.0.0.1:8000/docs.
On a fresh clone the server builds `connectpath.db` from the seed file by itself.

## Using the app
- **Demo cases** (top row): one click each for the three presentation cases:
  shortest route to Tim Park, shortest vs. strongest with alternatives, and the
  "AI Engineer" search including a person with no available path.
- **Find a route:** pick who to start from and who to reach. The page shows the
  shortest route (BFS, blue dashed), the strongest route (Dijkstra, orange), the
  top-K alternatives (Yen's; click one to see it in purple), every DFS route within
  the hop limit, and how long each algorithm took on the server.
- **Search role or company:** ranked matches; people with no route are listed last.
- **The graph:** people are arranged in rings by BFS distance from the start
  profile; thicker lines mean stronger relationships. Click a person for their
  profile, then "Route to here" or "Start from here".

The browser only displays results. Every route, ranking and ordering comes from
the Python engine (a test checks that `app.js` contains no sorting).
Cytoscape.js loads from a CDN; without internet the graph is replaced by a notice
and everything else keeps working.

First-time setup (already done in Phase 0):
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Rebuild the database by hand, or run the terminal demo:
```powershell
.venv\Scripts\python load_seed.py
.venv\Scripts\python demo.py
```

## Testing
97 tests, about 10 seconds:
```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```
| File | Checks |
|---|---|
| `test_structures.py` | queue, stack, heap, BST, merge sort |
| `test_pathfinding.py` | BFS, Dijkstra, DFS, Yen vs. a brute-force oracle on the seed network |
| `test_random_graphs.py` | the same on 300 random graphs (disconnected, dense, full of ties) |
| `test_search.py` | name search and ranked title/company search |
| `test_api.py` | every endpoint, including no-path and bad input |
| `test_end_to_end.py` | the real server on a fresh database over real HTTP; endpoints cross-checked |
| `test_perf.py` | network generator (connected, reproducible), benchmark harness and report, Performance page |
| `test_no_libraries.py` | no `heapq` / `deque` / `sorted()` / `.sort()` / `bisect` / `networkx` in `engine/`, `app/` or `perf/` |
| `test_db_loading.py` | the graph read from SQLite equals the seed file |

`docs/demo-verification.md` checks the three demo cases by hand, including a
step-by-step Dijkstra trace, for the presentation.

To run the app on a different database (for example a large generated network),
set `CONNECTPATH_DB`:
```powershell
$env:CONNECTPATH_DB = "C:\path\to\other.db"; .venv\Scripts\python -m uvicorn app.main:app
```

## Performance experiments
```powershell
.venv\Scripts\python -m perf.benchmark
```
Takes a couple of minutes. It generates networks from 250 to 16,000 people
(`perf/generate.py`, fixed seeds, always connected), times the hand-written
algorithms on them, and writes:
- `perf/results.json`, shown with charts on the app's **Performance** page (`/performance`);
- `perf/RESULTS.md`, with tables and conclusions computed from the measurements.

Five experiments, each testing a claim from the complexity analysis: doubling the
network size (BFS O(V+E) vs. Dijkstra O((V+E) log V) vs. merge sort O(n log n)),
DFS against its hop limit (exponential), the BST with random vs. alphabetical
insertion order (height log n vs. n), denser networks (the E in O(V+E)), and
Yen's K. Timing is done like `timeit`: garbage collection paused, best of 3,
median over random start/target pairs. `--quick` runs tiny sizes in seconds.

To run the app itself on a large generated network:
```powershell
.venv\Scripts\python -m perf.generate --people 5000
```
```powershell
$env:CONNECTPATH_DB = "data\generated_5000.db"; .venv\Scripts\python -m uvicorn app.main:app
```

## API
The graph is loaded from the database once at startup and kept in memory; each
request runs the hand-written algorithms on it. Try everything at `/docs`.

| Endpoint | Returns | Uses |
|---|---|---|
| `GET /api/people?q=ti&limit=10` | People whose name starts with `q`, alphabetical | BST |
| `GET /api/people/{id}` | One profile + connections, strongest first | merge sort |
| `GET /api/graph` | All nodes and edges (for the graph view) + stats | graph |
| `GET /api/routes?source=1&target=3&k=5&max_hops=4&max_routes=20` | Shortest, strongest, top-K alternatives, DFS routes, timings | BFS, Dijkstra, Yen, DFS, merge sort |
| `GET /api/search?source=1&q=AI Engineer` | Title/company matches ranked by cost → hops → name | Dijkstra, BFS, merge sort |

"No path" is a normal answer (`reachable: false` with a message), not an error;
an unknown person id returns 404. `max_hops` is capped at 6 because DFS work
grows exponentially with it.

## Project layout
| Path | What lives here |
|---|---|
| `app/` | FastAPI plumbing: `main.py` (app), `api.py` (endpoints), `network.py` (engine bridge), `schemas.py` (response shapes). No algorithms. |
| `engine/` | Hand-written data structures + algorithms. The graded core. |
| `data/` | Schema, the small seeded network, (Phase 6) generated networks. |
| `frontend/` | The web page: `index.html`, `styles.css`, `app.js` (display only) + Cytoscape.js graph. |
| `tests/` | Correctness tests, brute-force oracle, "no libraries" guard. |
| `perf/` | Large-network generator and the timing experiments; `RESULTS.md` holds the latest results. |
| `docs/` | `demo-verification.md`: the three demo cases worked by hand. |

### The engine, file by file
| File | What it is | Complexity |
|---|---|---|
| `linked_queue.py` | FIFO queue on a singly linked list | O(1) enqueue/dequeue |
| `stack.py` | LIFO stack on a dynamic array | O(1) push/pop |
| `min_heap.py` | Binary min-heap priority queue | O(log n) push/pop |
| `bst.py` | Binary search tree: name index, prefix search | O(log n) avg, O(n) worst |
| `merge_sort.py` | Stable merge sort | O(n log n) |
| `graph.py` | Adjacency-map graph; cost = 11 − strength | O(V + E) memory |
| `bfs.py` | Fewest-hops route (uses the queue) | O(V + E) |
| `dijkstra.py` | Lowest-cost route (uses the heap) | O((V + E) log V) |
| `dfs.py` | Alternative routes within a hop limit (uses the stack) | O(b^d) |
| `yen.py` | K cheapest loopless routes (on Dijkstra + heap) | O(K·L·(V + E) log V) |
| `search.py` | Name search (BST) + company/title ranking (merge sort) | O(Dijkstra + m log m) |
| `paths.py` | Route type, path reconstruction, route ranking | — |
| `db.py` | The only file that knows it's SQLite (plumbing) | — |

## Status
- [x] Phase 0 — setup, venv, FastAPI skeleton running (SQLite chosen over PostgreSQL)
- [x] Phase 1 — schema + small seeded network (24 people, 36 connections)
- [x] Phase 2 — core algorithms, hand-written
- [x] Phase 3 — FastAPI endpoints over the engine
- [x] Phase 4 — web page with the graph, route comparison, ranked search
- [x] Phase 5 — integration testing: random graphs, real-server end-to-end, UI fixes
- [x] Phase 6 — performance experiments on networks up to 16,000 people, Performance page
- [ ] Phase 7 — delivery: slides, rehearsal, final fixes

See `CONNECTPATH_TODO.md` for the full task list and time estimates.
