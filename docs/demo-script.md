# Demo script

A run-sheet for the presentation: what to click, what to say, and what to do if
something goes wrong. About **9 minutes of demo** plus questions. The numbers
below are from the seeded network, so they are the same on every run.

For the arithmetic behind every answer, keep
[`demo-verification.md`](demo-verification.md) open in a second tab.

---

## Before you start (10 minutes ahead)

- [ ] `.venv\Scripts\python -m unittest discover -s tests -t .`: should end with `OK`.
- [ ] Start the server: `.venv\Scripts\python -m uvicorn app.main:app`
- [ ] Open http://127.0.0.1:8000 and http://127.0.0.1:8000/performance in two tabs.
- [ ] Browser full screen (F11). On a projector, zoom to 110–125% (Ctrl +) so the
      names on the graph are readable from the back.
- [ ] Close other tabs and notifications. Internet is **not** needed.

**If something breaks:**

| Problem | Fix |
|---|---|
| "address already in use" when starting the server | another server is still running. Use `--port 8001` and open http://127.0.0.1:8001 |
| The page looks old after a change | press Ctrl+F5 once |
| The browser fails completely | run `.venv\Scripts\python demo.py`: the same three cases in the terminal |
| The graph doesn't draw | the routes and search still work; point at the cards on the left |

---

## Run-sheet

### 0:00. The problem (30 s)
**Say:** "You want to reach an AI engineer at Samsung, but you don't know them.
Who can introduce you? ConnectPath searches a network of people for chains of
introductions. Every algorithm in it is written by hand: no heapq, no deque, no
sorted, and a test enforces that."

### 0:30. The network (1 min)
**Show:** the graph, without clicking anything.
**Say:** "500 fictional people at 18 companies, with 1,506 connections, built the way a
professional network forms: teams, companies, universities, former colleagues
and recruiters. Each connection has a strength from 1 to 10. The rings are BFS
levels from me: my 4 direct contacts first, their contacts next, out to 7 steps
away. Leo Martin, alone on the outermost ring, has no connections at all.
Remember him." (Hover over a dot to see a name.)

### 1:30. Case 1: the shortest route (1 min)
**Click:** demo button **1**.
**See:** You → Ali Hassan → Tim Park in blue dashed, 2 hops.
**Say:** "BFS explores ring by ring with a queue, so the first time it reaches Tim
is through the fewest introductions: 2 hops, through Ali. But look at the
strengths on the line: 3 and 4. Ali barely knows either of us."

### 2:30. Case 2: shortest vs. strongest (2 min)
**Click:** demo button **2**.
**See:** the blue route plus You → Bob → Fred → Tim in orange; the message
"The strongest route needs 1 more introduction(s) but costs 8 less."
**Say:** "Dijkstra treats each connection as a cost, 11 minus the strength, so a
strength-9 friendship costs 2. It uses our binary min-heap to always expand the
cheapest person next. The shortest route costs 8 + 7 = 15. Through Bob and Fred
it's 2 + 2 + 3 = 7. One more introduction, but much stronger relationships.
Shortest is not the same as best."

**Scroll:** to "Top 5 routes".
**Say:** "These are the next-best routes, in guaranteed cost order, from Yen's
algorithm. It reruns our Dijkstra with parts of the previous routes blocked,
so every new route branches off an old one. Three routes tie at 13."
**Click:** route #2 to show it in purple.

**Open:** the DFS section. **Say:** "DFS with a stack lists every route up to 4
hops (12 of them), ranked with our merge sort. We cap the hops because DFS is
exponential; the performance page will show it."

### 4:30. Case 3: search and the no-path case (1 min)
**Click:** demo button **3**.
**See:** 17 AI engineers; Nina and Tim tied at cost 7; Leo last with
"No available path"; the matches highlighted on the graph.
**Say:** "Search ranks everyone with the title by route cost, then hops, then
name. That is one Dijkstra and one BFS for everybody, then a merge sort. Nina and
Tim tie at 7 and 2 hops, so the name decides. Leo has no path: we list him
instead of hiding him."
**Scroll** to the bottom of the list. **Click:** Leo. **See:** the no-path explanation.

**Optional (30 s), a long chain:** type **Anika Hayashi** in *Reach* and press
Enter. **Say:** "Across the whole network: the strongest route takes 9
introductions, where the shortest takes 6. Same algorithms, much longer chain."

### 5:30. Performance (2 min)
**Switch:** to the Performance tab.
**Say:** "We generated networks from 250 up to 16,000 people. Each time the
network doubles, BFS takes ×2.14 longer; O(V + E) predicts ×2. Dijkstra ×2.15,
predicted ×2.18. Merge sort ×2.20, predicted ×2.18. On this log-log chart,
straight lines mean polynomial growth, and DFS limited to 3 hops stays flat
because its work doesn't depend on the network size."
**Scroll:** to section 2. **Say:** "But DFS is exponential in depth: about ×6–8
per extra hop. That is why the API caps it at 6."
**Scroll:** to section 3. **Say:** "And our BST: with names inserted in random
order it is 27 levels deep for 4,000 names. In alphabetical order it is 4,000
levels deep, a linked list. Lookups get 100 times slower. A balanced tree would
fix that."

### 7:30. How we know it's right (1 min)
**Say:** "Correctness: 105 tests. The main ones compare every algorithm with a
brute-force search that tries every possible path, on our hand-made core and on 300
random graphs, including disconnected ones and ones where every connection has
the same strength. A separate test reads our source code and fails if it finds
heapq, deque or sorted. And we worked the demo cases by hand, including a
step-by-step Dijkstra trace."

### 8:30. Questions

---

## Likely questions, short answers

**Why is BFS's first route to a person the one with the fewest hops?**
The queue is first-in, first-out, so BFS finishes all people at distance d before
anyone at distance d + 1. The first time it reaches someone, no shorter chain can
exist. O(V + E): each person is queued once and each connection checked twice.

**Why "11 − strength"? Why not just use the strength?**
Dijkstra finds the *minimum* total. A strong relationship should be cheap, so we
turn strength into a cost. Strength 10 → cost 1, strength 1 → cost 10. All costs
stay positive, which Dijkstra requires.

**Why does Dijkstra need positive costs?**
When it takes the cheapest unsettled person off the heap, it assumes no later
route can reach them more cheaply. That holds only if adding a connection never
lowers a total. A negative cost would break it (you would need Bellman-Ford).

**Your Dijkstra pushes duplicates onto the heap. Isn't that wrong?**
That's lazy deletion. Instead of a decrease-key operation, we push the improved
cost and skip stale entries when they're popped (`if u in settled: continue`).
The heap can hold up to one entry per relaxation, O(E), so it is still
O((V + E) log V) and simpler than an indexed heap.

**How does the heap work?**
A complete binary tree stored in an array. The parent of index i is (i − 1) // 2,
its children are 2i + 1 and 2i + 2. Push appends and sifts up; pop moves the last
item to the root and sifts down by swapping with the smaller child. Both are
O(log n). Ties come out first-in, first-out (an insertion counter), so results are
deterministic.

**Why a linked-list queue instead of a Python list?**
`list.pop(0)` shifts every element: O(n) per dequeue, O(V²) for BFS. With head and
tail pointers both ends are O(1).

**Why Yen's algorithm when you already have DFS?**
DFS lists routes in the order it finds them, not by cost, and it is exponential,
so it must be capped. Yen's returns the K cheapest loopless routes in guaranteed
order, using only K · L Dijkstra runs.

**How does Yen avoid loops and repeats?**
For each spur node on the previous route, it blocks the root path's other people
(no loops) and the next connection of every accepted route with the same root (no
repeats), then runs Dijkstra from the spur node. Candidates wait in our min-heap;
the cheapest becomes the next route.

**Why push DFS neighbors in reverse?**
A stack pops the last item pushed. Pushing in reverse means neighbors are explored
in their natural order, which makes the output deterministic.

**Your BST has height 23 for 500 names. Isn't that bad?**
A balanced tree would need about 9 levels. Names go in by id, in no particular order, and an unbalanced BST gives no guarantee. Average
O(log n) becomes O(n) when a BST is unbalanced. The Performance page measures it:
27 vs. 4,000 levels. An AVL or red-black tree would fix it, and that is our first
planned improvement. All BST operations are iterative, so even a 4,000-deep tree
can't hit Python's recursion limit.

**Why does merge sort need to be stable?**
Ranking uses several keys: cost, then hops, then name. Stability keeps equal items
in their original order, so ties are broken consistently. When equal keys meet
in a merge, the left item always goes first.

**How do you know the algorithms are correct?**
A brute-force oracle walks every simple path (about 11,000–14,000 per start on the
seed network) and shares no code with the engine. BFS, Dijkstra, Yen and DFS must
agree with it for every pair, on the seed network and on 300 random graphs (5,761
pairs, many with ties or no path).

**Did you use any libraries for the algorithms?**
No. `test_no_libraries.py` parses `engine/`, `app/` and `perf/` as syntax trees and
fails on heapq, deque, bisect, networkx, sorted() or .sort(). Another test feeds it
bad code to prove it catches them. Libraries are used only for the web server,
SQLite and drawing the graph.

**Why are the measured ratios not exactly the predicted ones?**
Big-O counts steps, not the cost of each step. Python's per-step cost changes a
little with size (memory, caches), and the smallest networks are dominated by
fixed per-call overhead. We use the median over all six doublings, so one noisy
step can't decide the verdict. Absolute times varied up to 2× between two runs on
the same laptop, which is why we compare ratios.

**Why is "one route" faster than "whole network" and noisier?**
They stop as soon as they reach the target, so the time depends on how far away
the random target is. That is why we don't compare them with a formula.

**Why SQLite instead of PostgreSQL?**
The algorithms run on an in-memory graph; the database only stores it. SQLite
needs no installation. The schema is standard SQL, and only `engine/db.py` knows
it's SQLite, so moving to PostgreSQL changes one file.

**Would this work at LinkedIn's size?**
Not as is. LinkedIn has around a billion members. We would search from both ends
at once (bidirectional BFS/Dijkstra), use A* with a good estimate, precompute
paths to "hub" people, and keep the graph in a graph database or distributed
memory. The algorithms stay the same; the scale changes the engineering.

**What would you improve next?**
A self-balancing BST (AVL), bidirectional search for single routes, an indexed heap
with decrease-key, and caching the single-source results that search already
computes.
