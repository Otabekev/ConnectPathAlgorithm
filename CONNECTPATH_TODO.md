# ConnectPath — Full Project Todo (you + Claude, working together)

**What this is:** every task to finish ConnectPath end to end, with a time estimate for each.
**How to read the estimates:** these are *together-hours* — real working time with me helping. I generate and scaffold the code quickly, so the hours below are mostly for **you reviewing/understanding each piece, setting things up, testing, and debugging** (the parts that actually take time). The course requires the algorithms be written manually, so each one includes time for you to read and be able to explain it.

> Reminder: ConnectPath has **no ML model**. "Testing" = checking the algorithms return correct routes (small seeded network) and measuring how fast they run (large generated networks).

**Grand total: ~33 hours** (vs. the PDF's ~70 solo human-hours for two people). Fits the 10-day plan with buffer.

---

## Phase 0 — Setup & foundations  ·  ~3 h
- [x] Create repo, Python virtual env, install dependencies (FastAPI, uvicorn) — **0.5 h**
- [x] ~~Install & configure PostgreSQL~~ → **chose SQLite** (zero install, code kept Postgres-ready; confirm DB freedom with TA) — **1.5 h saved**
- [x] FastAPI "hello world" running locally, confirm it serves a page — **1 h**

## Phase 1 — Data model & seed network  ·  ~3.5 h  ✅
- [x] Design DB schema: `people`, `companies`, `connections` (with relationship strength 1–10) — **1 h**
- [x] Build the **small seeded network** by hand (24 people, 9 companies, 36 connections) — **1.5 h**
- [x] Loader script to insert seed data into SQLite (`load_seed.py`) — **1 h**

## Phase 2 — Core algorithms (the heart, written manually)  ·  ~9 h  ✅
- [x] Graph data structure (adjacency map) + load from DB — **1 h**
- [x] **BFS + queue** (hand-written linked-list queue) — shortest route (fewest connections) — **1.5 h**
- [x] **Dijkstra + min-heap** (hand-written binary heap) — lowest-cost route (cost = 11 − strength) — **2 h**
- [x] **DFS + stack** — alternative routes within a search limit — **1.5 h**
- [x] **BST** — find profiles by name (exact + prefix search, iterative) — **1.5 h**
- [x] **Merge Sort** + ranking score — rank matching professionals — **1.5 h**
- [x] *Extra depth:* **Yen's K-shortest-paths** — truly cheapest K alternative routes, built on our Dijkstra
- [x] *Extra:* 43 tests — brute-force oracle for every algorithm + automatic "no libraries" guard
- [ ] **You:** study each algorithm until you can explain it (budgeted inside the hours above)

## Phase 3 — Backend API (FastAPI)  ·  ~4 h  ✅
- [x] Endpoints: name search, profile detail, graph JSON, routes (BFS + Dijkstra + Yen + DFS), ranked title/company search — **2.5 h**
- [x] Wire algorithms to real DB data (loaded once at startup), "no path" = `reachable: false`, unknown person = 404 — **1.5 h**
- [x] *Extra:* per-algorithm timings in every response, auto-build DB on a fresh clone, 21 API tests + no-libraries guard over `app/` (65 total)

## Phase 4 — Frontend (HTML / CSS / JS + Cytoscape.js)  ·  ~6 h  ✅
- [x] Page layout: name pickers (start + target), route and search tabs, ranked results — **2 h**
- [x] Cytoscape.js graph, laid out in rings by BFS distance (levels computed by the Python engine) — **2 h**
- [x] Highlight & compare routes: BFS blue dashed, Dijkstra orange, selected alternative purple; strength labels — **2 h**
- [x] *Extra:* 3 one-click demo-case buttons, profile card on node click, timings panel, search matches shown on the graph, phone layout, offline fallback if the CDN is unreachable

## Phase 5 — Integration & correctness testing  ·  ~4 h  ✅
- [x] Connect frontend ↔ API end to end: real server on a fresh DB over real HTTP; endpoints cross-checked (`tests/test_end_to_end.py`) — **1.5 h**
- [x] Verify the 3 demo cases **by hand**, incl. a step-by-step Dijkstra trace (`docs/demo-verification.md`) — **1.5 h**
- [x] Fix bugs found during integration — **1 h**
  - typing a new name in "Reach" without picking still routed to the old person
  - browsers cached the page itself, so fixed CSS/JS never loaded (page now sent `no-cache`)
  - "Start from" could be left blank; it now snaps back to the current person
  - "1 hops" grammar
- [x] *Extra:* every algorithm checked against brute force on 300 random graphs (disconnected, dense, all-ties)
- [x] *Extra:* `CONNECTPATH_DB` setting to point the app at another database (used by the E2E test, needed for Phase 6)

## Phase 6 — Performance experiments  ·  ~3 h  ✅
- [x] Generate large random networks, 250 → 16,000 people, always connected (`perf/generate.py`; can also write a DB the app runs on) — **1 h**
- [x] Timing harness, timeit-style (GC paused, best of 3, median over pairs), 5 experiments (`perf/benchmark.py`) — **1 h**
  - network size doubling · DFS hop limit · BST insertion order · density · Yen's K
- [x] Results: `perf/RESULTS.md` (tables + conclusions computed from the data) and a **Performance page** in the app with charts — **1 h**

## Phase 7 — Delivery & demo  ·  ~4 h  ✅ (except what only you can do)
- [x] README rewritten for a reader: quick start, how it works, correctness, performance — **1 h**
- [x] Slides: 16-slide deck (problem, algorithms, 3 demo cases as backup, performance, correctness), speaker notes on every slide — **1.5 h**
- [x] Demo run-sheet with timings, backup plans and likely questions with answers (`docs/demo-script.md`) — **1.5 h**
- [x] Cytoscape.js stored in the project, so the demo needs no internet
- [x] Fresh-clone check: clean copy builds its database, all tests pass, every page loads
- [x] Rehearsal in the browser: every step of the run-sheet matches what the app shows
- [x] Demo network grown to 500 fictional, professionally structured people; demo answers unchanged
- [ ] **You:** fill in the slide placeholders (team names, course, date)
- [ ] **You:** rehearse it out loud with the run-sheet, and study the Q&A section

---

## Totals by phase
| Phase | Hours |
|---|---|
| 0. Setup & foundations | 3.0 |
| 1. Data model & seed network | 3.5 |
| 2. Core algorithms | 9.0 |
| 3. Backend API | 4.0 |
| 4. Frontend | 6.0 |
| 5. Integration & testing | 4.0 |
| 6. Performance experiments | 3.0 |
| 7. Delivery & demo | 4.0 |
| **Total** | **~33 h** |

## Map to the PDF's 10-day plan
| Days | Target | Phases here |
|---|---|---|
| 1 | Scope, interfaces, sample data | 0 + 1 |
| 2–4 | Implement & test core algorithms | 2 |
| 5–6 | Database, API, simple frontend | 3 + 4 |
| 7–8 | Connect everything, test workflows | 5 |
| 9 | Measure performance; slides + README | 6 + 7 (start) |
| 10 | Fix bugs, rehearse demo | 7 (finish) |

## Notes / risks
- **PostgreSQL setup** is the most common place to lose time — if it fights us, we can fall back to SQLite with the same schema and lose almost nothing.
- **Dijkstra + min-heap** is the trickiest algorithm to get right *and* explain — budgeted the most time for it.
- If the deadline gets tight, the PDF says to protect **core pathfinding first** and simplify ranking/visualization. Phases 2, 3, 5 are the must-haves; parts of 4 and 6 are the first to trim.
- Finish the **core pathfinding + one clean demo case** early — that alone is a passing project.
