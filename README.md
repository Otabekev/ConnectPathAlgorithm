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
Then open http://127.0.0.1:8000  (health check at `/health`).

First-time setup (already done in Phase 0):
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Build the database, run the tests, run the terminal demo:
```powershell
.venv\Scripts\python load_seed.py
.venv\Scripts\python -m unittest discover -s tests -t . -v
.venv\Scripts\python demo.py
```

## Project layout
| Path | What lives here |
|---|---|
| `app/` | FastAPI plumbing (HTTP ↔ engine). No algorithms. |
| `engine/` | Hand-written data structures + algorithms. The graded core. |
| `data/` | Schema, the small seeded network, (Phase 6) generated networks. |
| `frontend/` | HTML/CSS/JS + Cytoscape.js graph (Phase 4). |
| `tests/` | Correctness tests, brute-force oracle, "no libraries" guard. |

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
- [x] Phase 2 — core algorithms, hand-written, 43 passing tests
- [ ] Phases 3–7 — API, frontend, integration, performance, delivery

See `CONNECTPATH_TODO.md` for the full task list and time estimates.
