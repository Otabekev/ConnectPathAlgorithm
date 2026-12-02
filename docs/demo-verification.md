# Checking the demo by hand

Every answer the demo shows can be checked with pencil and paper. This sheet
does that for the three presentation cases. The 500-person demo network
(`data/network.py`) is a hand-made 24-person core (`data/seed_network.py`) plus
generated people who reach the core only through weak ties, so every answer
below is decided inside the core; `tests/test_network.py` checks that. Keep it open during the defense in case someone asks
"how do you know that's right?"

**Cost rule:** moving along a connection costs `11 − strength`.
A strength-9 friendship costs 2; a strength-3 acquaintance costs 8.
Lower total cost = stronger chain of introductions.

---

## Case 1: the shortest route to Tim Park (BFS)

BFS explores in rings, counting every connection as 1 hop:

| Ring | People | Why |
|---|---|---|
| 0 | You | the start |
| 1 | Ali, Bob, Sara, Raj | You's four connections |
| 2 | Tim, Fred, Lena, Tom, Nina, Omar, Hana, Peter, Sam, Kofi, Marco | connected to ring 1, not seen yet |

- Tim is not connected to You, so there is no 1-hop route.
- Of the ring-1 people, **only Ali** is connected to Tim (strength 4).
- So the shortest route is **You → Ali → Tim, 2 hops**, and it is the only 2-hop route.
- Its cost: (11 − 3) + (11 − 4) = 8 + 7 = **15**.

## Case 2: the strongest route (Dijkstra)

Dijkstra always settles the person with the lowest known cost next. This is the
exact order the engine follows from You (traced from `engine/dijkstra.py`):

| Step | Settle | Cost | Via | New or improved costs |
|---|---|---|---|---|
| 1 | You | 0 | — | Ali 8, Bob 2, Sara 4, Raj 6 |
| 2 | Bob | 2 | You | Fred 4, Lena 7, Tom 7 |
| 3 | Sara | 4 | You | Nina 7, Omar 11, Hana 9 |
| 4 | Fred | 4 | Bob | **Tim 7**, Yuki 8 |
| 5 | Raj | 6 | You | Peter 9, Sam 13, Kofi 12, Marco 14 |
| 6 | Lena | 7 | Bob | Marco 14 → 11 *(Tim via Lena would be 15: no improvement)* |
| 7 | Tom | 7 | Bob | Mia 11 |
| 8 | Nina | 7 | Sara | Elena 12, Aisha 11, Diego 14 *(Tim via Nina would be 13: no improvement)* |
| 9 | **Tim** | **7** | Fred | target settled, stop |

Following the "via" column back from Tim: **Tim ← Fred ← Bob ← You**, which is
**You → Bob → Fred → Tim**, cost (11−9) + (11−9) + (11−8) = 2 + 2 + 3 = **7**.

**Why 7 is guaranteed to be the best:** when Tim is taken off the heap at cost 7,
every person not yet settled already costs at least 7, and every connection
costs at least 1. Any other route to Tim would have to pass through one of
them, so it would cost more than 7.

**Shortest vs. strongest:** the strongest route takes one more introduction
(3 hops instead of 2) but costs 8 less (7 instead of 15), because 9-9-8
friendships are much stronger than a 3-4 chain.

**The alternatives (Yen's algorithm), cheapest first:**

| # | Route | Strengths | Cost |
|---|---|---|---|
| 1 | You → Bob → Fred → Tim | 9, 9, 8 | 2 + 2 + 3 = **7** |
| 2 | You → Sara → Nina → Tim | 7, 8, 5 | 4 + 3 + 6 = **13** |
| 3 | You → Sara → Omar → Tim | 7, 4, 9 | 4 + 7 + 2 = **13** |
| 4 | You → Bob → Fred → Yuki → Tim | 9, 9, 7, 6 | 2 + 2 + 4 + 5 = **13** |
| 5 | You → Ali → Tim | 3, 4 | 8 + 7 = **15** |

Routes 2–4 tie at 13. Yen's algorithm guarantees the costs come out in order
(7, 13, 13, 13, 15). The order among tied routes is decided by when each was
found.

## Case 3: search "AI Engineer", ranked, with a no-path case

17 people have the title *AI Engineer*. Each is ranked by the cost of their
strongest route, then by fewest hops, then by name. The top four are from the
core and can be checked by hand:

| Rank | Person | Strongest route | Cost | Fewest hops |
|---|---|---|---|---|
| 1 | Nina Patel (OpenAI) | You → Sara → Nina | 4 + 3 = **7** | 2 |
| 2 | Tim Park (Samsung) | You → Bob → Fred → Tim | 2 + 2 + 3 = **7** | 2 |
| 3 | Hana Cho (Google) | You → Sara → Hana | 4 + 5 = **9** | 2 |
| 4 | Ivy Zhang (Samsung) | You → Bob → Fred → Tim → Ivy | 2 + 2 + 3 + 4 = **11** | 3 |
| 5–16 | 12 generated people | long routes | 22 to 34 | 4–6 |
| 17 | Leo Martin (Apple) | none | — | — |

- **Nina before Tim:** same cost (7), same fewest hops (2), so the alphabetical
  tie-break decides. "Nina" comes before "Tim".
- **Leo Martin** has **no connections at all**, so no route exists. BFS,
  Dijkstra, Yen and DFS all return nothing, and he is listed last as
  "No available path" rather than being dropped.

---

## How the code is checked automatically

| Layer | What is checked | Where |
|---|---|---|
| Data structures | Queue, stack, heap, BST and merge sort against Python's own behavior | `tests/test_structures.py` |
| Algorithms, seed network | BFS, Dijkstra, DFS, Yen against a brute-force search of every simple path (about 11–14 thousand per source) | `tests/test_pathfinding.py` |
| Algorithms, random networks | The same, on 300 random graphs: disconnected, dense, and full of ties (5,761 source–target pairs) | `tests/test_random_graphs.py` |
| Hand-written rule | No `heapq`, `deque`, `sorted()`, `.sort()`, `bisect` or `networkx` anywhere in `engine/` or `app/` | `tests/test_no_libraries.py` |
| API | Every endpoint, including "no path" and bad input | `tests/test_api.py` |
| Whole system | The real server on a fresh database over real HTTP; every endpoint agrees with every other | `tests/test_end_to_end.py` |

Run them all:

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```
