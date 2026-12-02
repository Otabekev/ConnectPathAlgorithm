# ConnectPath: performance results

Generated 2026-12-02 03:14:06 UTC on Windows 11, AMD64, Python 3.12.0.

Every time is the **median** over 5 random (start, target) pairs, each measured like Python's `timeit` (garbage collection paused, best of 3). Networks come from `perf/generate.py` with fixed seeds. All times are in milliseconds unless marked otherwise.

**Absolute times depend on the machine and on what else it is doing.** Two runs on the same laptop differed by up to about 2x. What tests the complexity claims is how times change *between sizes* in the same run, and that is what the analysis below uses.

## 1. Network size doubles: how does each algorithm slow down?

Each new person connects to 3 earlier people, so the average person has about 6 connections and the number of connections E grows in step with the number of people V.

| People (V) | Connections (E) | BFS all | BFS route | Dijkstra all | Dijkstra route | Yen K=5 | DFS ≤ 3 hops | Search + rank | BST build | Merge sort |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 250 | 744 | 0.118 | 0.056 | 0.862 | 0.394 | 33.2 | 0.104 | 3.088 | 0.399 | 0.933 |
| 500 | 1,494 | 0.703 | 0.184 | 5.939 | 4.171 | 81.3 | 0.208 | 6.860 | 0.916 | 1.847 |
| 1,000 | 2,994 | 1.506 | 0.090 | 12.6 | 3.014 | 131 | 0.266 | 15.6 | 1.756 | 4.124 |
| 2,000 | 5,994 | 3.138 | 0.305 | 30.5 | 14.5 | 625 | 0.135 | 35.9 | 3.732 | 9.051 |
| 4,000 | 11,994 | 6.879 | 1.229 | 65.3 | 19.2 | 1,288 | 0.199 | 77.5 | 7.835 | 20.1 |
| 8,000 | 23,994 | 14.7 | 3.959 | 147 | 78.6 | 3,612 | 0.311 | 180 | 17.8 | 44.8 |
| 16,000 | 47,994 | 32.0 | 4.652 | 317 | 113 | 5,299 | 0.238 | 373 | 32.4 | 98.4 |

**Reading it:** the sizes double each row, so compare each time with the row above. A linear algorithm takes about **2x** as long; an O(n log n) or O((V+E) log V) one a bit more (about 2.1-2.3x at these sizes); an O(n^2) one would take 4x.

| Algorithm | Complexity | Expected slowdown per doubling | Measured (median) | Time / formula across sizes (1.00 = typical) |
|---|---|---:|---:|---|
| BFS, whole network | O(V + E) | x2.00 | x2.14 | 0.30 to 1.27 |
| BFS, one route | O(V + E) worst case; stops at the target | - | x3.22 | - |
| Dijkstra, whole network | O((V + E) log V) | x2.18 | x2.15 | 0.32 to 1.04 |
| Dijkstra, one route | O((V + E) log V) worst case; stops at the target | - | x1.43 | - |
| Yen's K-shortest, K = 5 | O(K * L * (V + E) log V) | - | x2.06 | - |
| DFS, all routes ≤ 3 hops | O(b^d): degree and depth, not V | - | x1.28 | - |
| Search + rank by title | O((V + E) log V + m log m) | x2.18 | x2.22 | 0.95 to 1.07 |
| BST, insert every name | O(n log n) average | x2.18 | x2.10 | 0.85 to 1.19 |
| BST, one name lookup | O(log n) average | x1.09 | x1.10 | 0.92 to 1.02 |
| Merge sort, n numbers | O(n log n) | x2.18 | x2.20 | 0.98 to 1.12 |

**The verdict uses the median slowdown per doubling**, compared with what the formula predicts. The median over all six doubling steps is not thrown off by one noisy step, and the smallest networks are the noisiest: at a few microseconds per call, Python's fixed per-call overhead weighs more than the algorithm. The last column divides each time by its formula, relative to the typical value. A single size far from 1.00 is usually such a noisy step, not a trend.

- **Tracks its formula** (median slowdown within 15% below to 20% above the prediction): BFS, whole network (x2.14 measured vs x2.00 expected); Dijkstra, whole network (x2.15 measured vs x2.18 expected); Search + rank by title (x2.22 measured vs x2.18 expected); BST, insert every name (x2.10 measured vs x2.18 expected); BST, one name lookup (x1.10 measured vs x1.09 expected); Merge sort, n numbers (x2.20 measured vs x2.18 expected).
- **The one-route versions** of BFS and Dijkstra stop as soon as they reach the target, so their time depends on how far away the random target is. They are not compared with a formula.
- **DFS limited to 3 hops** barely depends on V at all. Its work is set by connections per person and depth (about b^d paths), which the next experiment shows.

## 2. DFS is exponential in the hop limit (V = 2,000, average degree 5.99)

| Hop limit | Routes found | Time | x previous |
|---:|---:|---:|---:|
| 1 | 0 | 0.007 | - |
| 2 | 0 | 0.037 | x5.5 |
| 3 | 0 | 0.235 | x6.4 |
| 4 | 1 | 1.775 | x7.5 |
| 5 | 4 | 14.0 | x7.9 |
| 6 | 69 | 99.0 | x7.1 |

Each extra hop multiplies the work by roughly the branching factor b (connections per person, minus the one you arrived from). That is O(b^d), and it is why the API caps `max_hops` at 6, and why Yen's algorithm, not DFS, provides the ranked alternatives.

## 3. The BST: insertion order decides the height

| n | log2 n | Height, random order | Height, alphabetical order | Lookup, random (us) | Lookup, alphabetical (us) | Build, random | Build, alphabetical |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 500 | 9.0 | 17 | 500 | 1.57 | 32.3 | 0.829 | 16.7 |
| 1,000 | 10.0 | 25 | 1,000 | 1.52 | 64.1 | 1.873 | 58.3 |
| 2,000 | 11.0 | 26 | 2,000 | 1.66 | 91.7 | 4.925 | 272 |
| 4,000 | 12.0 | 27 | 4,000 | 1.91 | 259 | 9.132 | 1,096 |

Names inserted in random order give a height of a small multiple of log2 n, so lookups stay fast. Inserted already in alphabetical order, every new name goes to the right of the last one: the tree becomes a linked list of height n, and lookups degrade from O(log n) to O(n). A self-balancing tree (AVL or red-black) would guarantee O(log n) whatever the order. (The demo's 24-name index has height 12 for the same reason: its names were inserted in id order.)

## 4. Denser networks: the E in O(V + E) (V = 2,000 fixed)

| Links per new person | Connections (E) | Average degree | BFS all | Dijkstra all |
|---:|---:|---:|---:|---:|
| 1 | 1,999 | 2.0 | 2.337 | 13.7 |
| 2 | 3,997 | 4.0 | 2.659 | 22.6 |
| 4 | 7,990 | 7.99 | 3.292 | 30.3 |
| 8 | 15,964 | 15.96 | 4.503 | 44.1 |
| 16 | 31,864 | 31.86 | 6.540 | 56.1 |

Same 2,000 people, x16 more connections: Dijkstra gets x4.1 slower and BFS x2.8 slower. Time does grow with E, because every connection is looked at from both ends, but by much less than E itself. Looking at a connection costs one comparison, while each person costs a queue operation (BFS) or a heap push/pop (Dijkstra, O(log V)). So at these densities the per-person V term still dominates the per-connection E term in O(V + E).

## 5. Yen's K-shortest-paths: what each extra route costs (V = 2,000)

| K | Routes returned | Hops in the K-th route | Time | Time per route |
|---:|---:|---:|---:|---:|
| 1 | 1 | 7 | 22.2 | 22.2 |
| 2 | 2 | 8 | 166 | 83.0 |
| 4 | 4 | 7 | 180 | 44.9 |
| 8 | 8 | 9 | 426 | 53.3 |
| 16 | 16 | 9 | 1,046 | 65.4 |

K = 1 is a single Dijkstra run. From K = 2 to K = 16 the time per route goes from 83.0 to 65.4 ms, so the total grows no faster than linearly in K. Each round runs one Dijkstra per spur node of the previous route, so a round's cost depends on how long that route is: the L in O(K * L * (V + E) log V). L changes from round to round (see the hops column), which is why the time per route is not constant. With only 5 random pairs these numbers vary a lot between runs, because every pair's alternatives have different lengths.
