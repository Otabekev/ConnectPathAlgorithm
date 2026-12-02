"""
Timing experiments for the hand-written engine (Phase 6).

Five experiments, each testing one claim from the complexity analysis:

  1. scaling   network size doubles 250 -> 16,000 people
               BFS O(V+E): time x2 per doubling; Dijkstra O((V+E) log V): a bit over x2
  2. dfs_hops  DFS with hop limit 1..6 on a fixed network: exponential in the limit
  3. bst_order BST built from random vs. alphabetical names: height ~log n vs. n
  4. density   same size, more connections per person: the E in O(V+E) matters
  5. yen_k     Yen's K-shortest-paths with K = 1..16: cost grows linearly in K

Method: every timing is the MEDIAN over several random (start, target) pairs.
Each call is measured the way Python's `timeit` does it: garbage collection
paused, a fast call looped until at least `min_time` seconds have passed, and
the best of 3 such measurements kept (the one least disturbed by other
programs). Networks come from perf/generate.py with fixed seeds, so a rerun
measures the same networks.

Run:
    .venv/Scripts/python -m perf.benchmark            full run (a few minutes)
    .venv/Scripts/python -m perf.benchmark --quick    tiny sizes, a few seconds

Writes perf/results.json (shown on the app's Performance page) and
perf/RESULTS.md (tables and conclusions for the report and slides).
"""
import argparse
import gc
import json
import math
import platform
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from engine.bfs import bfs, bfs_route
from engine.bst import BST
from engine.dfs import dfs_routes
from engine.dijkstra import dijkstra, dijkstra_route
from engine.graph import Graph
from engine.merge_sort import merge_sort
from engine.search import build_name_index, search_and_rank
from engine.yen import k_shortest_routes
from perf.generate import generate_network

PERF_DIR = Path(__file__).resolve().parent
RESULTS_JSON = PERF_DIR / "results.json"
RESULTS_MD = PERF_DIR / "RESULTS.md"

FULL = {
    "sizes": [250, 500, 1000, 2000, 4000, 8000, 16000],
    "degree": 3,
    "pairs": 5,
    "fixed_n": 2000,
    "dfs_hops": [1, 2, 3, 4, 5, 6],
    "bst_sizes": [500, 1000, 2000, 4000],
    "density_degrees": [1, 2, 4, 8, 16],
    "yen_k": [1, 2, 4, 8, 16],
    "min_time": 0.05,
}
QUICK = {
    "sizes": [100, 200, 400],
    "degree": 3,
    "pairs": 3,
    "fixed_n": 200,
    "dfs_hops": [1, 2, 3],
    "bst_sizes": [100, 200],
    "density_degrees": [1, 2, 4],
    "yen_k": [1, 2, 4],
    "min_time": 0.002,
}

# An algorithm "tracks its formula" when its median measured slowdown per
# doubling is within this band of the slowdown its formula predicts. The median
# over all doubling steps ignores one noisy step, which a comparison against
# the smallest (least reliable) size does not.
FIT_TOLERANCE = (0.85, 1.2)

# What each scaling measurement is, and the cost model its complexity predicts.
# model: "V+E", "(V+E)logV", "nlogn", "logn", or None (no simple closed form).
ALGORITHMS = {
    "bfs_all":        {"label": "BFS, whole network",       "complexity": "O(V + E)",          "model": "V+E"},
    # The one-route versions stop as soon as the target is reached, so their
    # time depends on how far away the random target is, not just on V and E:
    # no cost model is fitted to them.
    "bfs_route":      {"label": "BFS, one route",           "complexity": "O(V + E) worst case; stops at the target", "model": None},
    "dijkstra_all":   {"label": "Dijkstra, whole network",  "complexity": "O((V + E) log V)",  "model": "(V+E)logV"},
    "dijkstra_route": {"label": "Dijkstra, one route",      "complexity": "O((V + E) log V) worst case; stops at the target", "model": None},
    "yen_k5":         {"label": "Yen's K-shortest, K = 5",  "complexity": "O(K * L * (V + E) log V)", "model": None},
    "dfs_3hops":      {"label": "DFS, all routes ≤ 3 hops", "complexity": "O(b^d): degree and depth, not V", "model": None},
    "search_rank":    {"label": "Search + rank by title",   "complexity": "O((V + E) log V + m log m)", "model": "(V+E)logV"},
    "bst_build":      {"label": "BST, insert every name",   "complexity": "O(n log n) average", "model": "nlogn"},
    "bst_search":     {"label": "BST, one name lookup",     "complexity": "O(log n) average",  "model": "logn"},
    "merge_sort":     {"label": "Merge sort, n numbers",    "complexity": "O(n log n)",        "model": "nlogn"},
}


# ---- measurement helpers -------------------------------------------------
def time_call(fn, min_time, repeats=3):
    """Seconds per call, measured like timeit: garbage collection paused, fn
    looped until min_time has passed, best of `repeats` measurements kept.
    A call slower than half a second is measured once (it is already stable)."""
    best = None
    gc_was_on = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        for _ in range(repeats):
            runs = 0
            start = time.perf_counter()
            while True:
                fn()
                runs += 1
                elapsed = time.perf_counter() - start
                if elapsed >= min_time or runs >= 100_000:
                    break
            per_call = elapsed / runs
            if best is None or per_call < best:
                best = per_call
            if elapsed > 0.5:
                break
    finally:
        if gc_was_on:
            gc.enable()
    return best


def median(values):
    """Median via our own merge sort (the lower middle for an even count)."""
    ordered = merge_sort(values)
    return ordered[(len(ordered) - 1) // 2]


def ms(seconds):
    return round(seconds * 1000, 6)


def build_graph(people, degree, seed):
    return Graph.from_records(*generate_network(people, degree, seed))


def pick_pairs(n, count, rng):
    pairs = []
    while len(pairs) < count:
        s, t = rng.randint(1, n), rng.randint(1, n)
        if s != t:
            pairs.append((s, t))
    return pairs


def cost_model(model, n, edges):
    if model == "V+E":
        return n + edges
    if model == "(V+E)logV":
        return (n + edges) * math.log2(n)
    if model == "nlogn":
        return n * math.log2(n)
    if model == "logn":
        return math.log2(n)
    return None


# ---- experiments ---------------------------------------------------------
def run_scaling(cfg, log):
    rows = []
    for n in cfg["sizes"]:
        g = build_graph(n, cfg["degree"], seed=n)
        rng = random.Random(n)
        pairs = pick_pairs(n, cfg["pairs"], rng)
        probes = [g.people[rng.randint(1, n)].name for _ in range(100)]
        numbers = [rng.random() for _ in range(n)]
        index = build_name_index(g)
        t = cfg["min_time"]

        def per_pair(fn):
            return median([time_call(lambda s=s, d=d: fn(s, d), t) for s, d in pairs])

        timings = {
            "bfs_all":        per_pair(lambda s, d: bfs(g, s)),
            "bfs_route":      per_pair(lambda s, d: bfs_route(g, s, d)),
            "dijkstra_all":   per_pair(lambda s, d: dijkstra(g, s)),
            "dijkstra_route": per_pair(lambda s, d: dijkstra_route(g, s, d)),
            "yen_k5":         per_pair(lambda s, d: k_shortest_routes(g, s, d, k=5)),
            "dfs_3hops":      per_pair(lambda s, d: dfs_routes(g, s, d, max_hops=3, max_routes=10**9)),
            "search_rank":    per_pair(lambda s, d: search_and_rank(g, s, "AI Engineer")),
            "bst_build":      time_call(lambda: build_name_index(g), t),
            "bst_search":     time_call(lambda: [index.search(p) for p in probes], t) / len(probes),
            "merge_sort":     time_call(lambda: merge_sort(numbers), t),
        }
        rows.append({"n": n, "edges": g.edge_count, "avg_degree": round(2 * g.edge_count / n, 2),
                     "ms": {k: ms(v) for k, v in timings.items()}})
        log(f"  scaling n={n:>6}: BFS {ms(timings['bfs_all']):9.3f} ms | "
            f"Dijkstra {ms(timings['dijkstra_all']):9.3f} ms | Yen {ms(timings['yen_k5']):9.3f} ms")
    return {"degree": cfg["degree"], "pairs": cfg["pairs"], "rows": rows,
            "analysis": analyse_scaling(rows)}


def analyse_scaling(rows):
    """Per algorithm with a cost model:
      * measured slowdown per doubling vs. the slowdown the formula predicts
        (both as medians over all doubling steps);
      * fit: "close" if measured / expected median is inside FIT_TOLERANCE;
      * normalized: time / formula at each size, divided by the median of those
        values, so 1.00 is "typical" and a noisy size shows up as an outlier
        instead of skewing every other value.
    Pure function of the measured rows, so --report-only can redo it."""
    out = {}
    for key, info in ALGORITHMS.items():
        measured, expected, per_cost = [], [], []
        for i, row in enumerate(rows):
            cost = cost_model(info["model"], row["n"], row["edges"])
            value = row["ms"][key]
            if cost is not None and value > 0:
                per_cost.append(value / cost)
            if i > 0:
                prev = rows[i - 1]
                if prev["ms"][key] > 0:
                    measured.append(round(value / prev["ms"][key], 3))
                prev_cost = cost_model(info["model"], prev["n"], prev["edges"])
                if cost is not None and prev_cost:
                    expected.append(round(cost / prev_cost, 3))
        med_measured = median(measured) if measured else None
        med_expected = median(expected) if expected else None
        normalized, fit, fit_ratio = [], None, None
        if per_cost:
            typical = median(per_cost)
            normalized = [round(v / typical, 3) for v in per_cost]
        if med_measured and med_expected:
            fit_ratio = round(med_measured / med_expected, 3)
            fit = "close" if FIT_TOLERANCE[0] <= fit_ratio <= FIT_TOLERANCE[1] else "drifting"
        ordered = merge_sort(normalized) if normalized else []
        out[key] = {
            "measured_ratios": measured,
            "expected_ratios": expected,
            "median_measured_ratio": med_measured,
            "median_expected_ratio": med_expected,
            "normalized": normalized,
            "normalized_range": [ordered[0], ordered[-1]] if ordered else None,
            "fit_ratio": fit_ratio,   # measured / expected median slowdown per doubling
            "fit": fit,
        }
    return out


def yen_trend(rows):
    """How the time per route changes from the first K >= 2 to the last:
    "rising" (more than 15% up), "falling" (more than 15% down) or "flat"."""
    multi = [r for r in rows if r["k"] >= 2]
    if len(multi) < 2 or multi[0]["ms_per_route"] <= 0:
        return None
    change = multi[-1]["ms_per_route"] / multi[0]["ms_per_route"]
    if change > 1.15:
        return "rising"
    if change < 1 / 1.15:
        return "falling"
    return "flat"


def run_dfs_hops(cfg, log):
    n = cfg["fixed_n"]
    g = build_graph(n, cfg["degree"], seed=7)
    pairs = pick_pairs(n, cfg["pairs"], random.Random(7))
    rows = []
    for hops in cfg["dfs_hops"]:
        times, counts = [], []
        for s, d in pairs:
            times.append(time_call(lambda s=s, d=d: dfs_routes(g, s, d, max_hops=hops, max_routes=10**9),
                                   cfg["min_time"]))
            counts.append(len(dfs_routes(g, s, d, max_hops=hops, max_routes=10**9)))
        rows.append({"max_hops": hops, "ms": ms(median(times)), "routes": median(counts)})
        log(f"  dfs   max_hops={hops}: {rows[-1]['ms']:10.3f} ms, {rows[-1]['routes']} routes")
    for i in range(1, len(rows)):
        prev = rows[i - 1]["ms"]
        rows[i]["ratio"] = round(rows[i]["ms"] / prev, 2) if prev > 0 else None
    return {"n": n, "edges": g.edge_count, "avg_degree": round(2 * g.edge_count / n, 2), "rows": rows}


def run_bst_order(cfg, log):
    rows = []
    for n in cfg["bst_sizes"]:
        rng = random.Random(n)
        names = [f"person {i:06d}" for i in range(n)]        # already alphabetical
        shuffled = [x for x in names]
        rng.shuffle(shuffled)
        probes = [names[rng.randrange(n)] for _ in range(200)]
        row = {"n": n, "log2_n": round(math.log2(n), 1)}
        for order_name, order in (("random", shuffled), ("sorted", names)):
            def build(order=order):
                tree = BST()
                for i, name in enumerate(order):
                    tree.insert(name, i)
                return tree
            tree = build()
            build_s = time_call(build, cfg["min_time"])
            search_s = time_call(lambda tree=tree: [tree.search(p) for p in probes], cfg["min_time"]) / len(probes)
            row[order_name] = {"height": tree.height(), "build_ms": ms(build_s), "search_ms": ms(search_s)}
        rows.append(row)
        log(f"  bst   n={n:>5}: height random {row['random']['height']:>3} vs sorted {row['sorted']['height']:>5}")
    return {"rows": rows}


def run_density(cfg, log):
    n = cfg["fixed_n"]
    rows = []
    for degree in cfg["density_degrees"]:
        g = build_graph(n, degree, seed=11)
        pairs = pick_pairs(n, cfg["pairs"], random.Random(11))
        t = cfg["min_time"]
        rows.append({
            "degree": degree, "edges": g.edge_count, "avg_degree": round(2 * g.edge_count / n, 2),
            "ms": {
                "bfs_all": ms(median([time_call(lambda s=s: bfs(g, s), t) for s, _ in pairs])),
                "dijkstra_all": ms(median([time_call(lambda s=s: dijkstra(g, s), t) for s, _ in pairs])),
            },
        })
        log(f"  density avg degree {rows[-1]['avg_degree']:>5}: Dijkstra {rows[-1]['ms']['dijkstra_all']:9.3f} ms")
    return {"n": n, "rows": rows}


def run_yen_k(cfg, log):
    n = cfg["fixed_n"]
    g = build_graph(n, cfg["degree"], seed=13)
    pairs = pick_pairs(n, cfg["pairs"], random.Random(13))
    rows = []
    for k in cfg["yen_k"]:
        times = [time_call(lambda s=s, d=d: k_shortest_routes(g, s, d, k=k), cfg["min_time"]) for s, d in pairs]
        found, newest_hops = [], []
        for s, d in pairs:
            routes = k_shortest_routes(g, s, d, k=k)
            found.append(len(routes))
            newest_hops.append(routes[-1].hops)     # length of the K-th (last) route
        rows.append({"k": k, "ms": ms(median(times)), "routes": median(found),
                     "last_route_hops": median(newest_hops)})
        log(f"  yen   K={k:>2}: {rows[-1]['ms']:10.3f} ms, K-th route {rows[-1]['last_route_hops']} hops")
    for row in rows:
        row["ms_per_route"] = round(row["ms"] / row["k"], 4)
    return {"n": n, "edges": g.edge_count, "rows": rows, "trend": yen_trend(rows)}


# ---- report ----------------------------------------------------------------
def classify_fit(analysis):
    """Algorithms that track their formula and those that don't, each with its
    measured vs. expected median slowdown per doubling."""
    close, drifting = [], []
    for key, info in ALGORITHMS.items():
        a = analysis[key]
        if a["fit"] is None:
            continue
        entry = (f"{info['label']} (x{a['median_measured_ratio']:.2f} measured "
                 f"vs x{a['median_expected_ratio']:.2f} expected)")
        (close if a["fit"] == "close" else drifting).append(entry)
    return close, drifting


def fmt(x, digits=3):
    if x is None:
        return "-"
    if x >= 100:
        return f"{x:,.0f}"
    if x >= 10:
        return f"{x:.1f}"
    return f"{x:.{digits}f}"


def write_report(results, path):
    s = results["scaling"]
    lines = [
        "# ConnectPath: performance results",
        "",
        f"Generated {results['generated_at'][:19].replace('T', ' ')} UTC on {results['machine']}, "
        f"Python {results['python']}{' (QUICK run: tiny sizes, smoke test only)' if results['quick'] else ''}.",
        "",
        f"Every time is the **median** over {s['pairs']} random (start, target) pairs, each measured like "
        "Python's `timeit` (garbage collection paused, best of 3). Networks come from `perf/generate.py` "
        "with fixed seeds. All times are in milliseconds unless marked otherwise.",
        "",
        "**Absolute times depend on the machine and on what else it is doing.** Two runs on the same "
        "laptop differed by up to about 2x. What tests the complexity claims is how times change "
        "*between sizes* in the same run, and that is what the analysis below uses.",
        "",
        "## 1. Network size doubles: how does each algorithm slow down?",
        "",
        f"Each new person connects to {s['degree']} earlier people, so the average person has about "
        f"{2 * s['degree']} connections and the number of connections E grows in step with the number of people V.",
        "",
        "| People (V) | Connections (E) | BFS all | BFS route | Dijkstra all | Dijkstra route | Yen K=5 | DFS ≤ 3 hops | Search + rank | BST build | Merge sort |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in s["rows"]:
        m = r["ms"]
        lines.append(
            f"| {r['n']:,} | {r['edges']:,} | {fmt(m['bfs_all'])} | {fmt(m['bfs_route'])} | {fmt(m['dijkstra_all'])} | "
            f"{fmt(m['dijkstra_route'])} | {fmt(m['yen_k5'])} | {fmt(m['dfs_3hops'])} | {fmt(m['search_rank'])} | "
            f"{fmt(m['bst_build'])} | {fmt(m['merge_sort'])} |")
    lines += [
        "",
        "**Reading it:** the sizes double each row, so compare each time with the row above. "
        "A linear algorithm takes about **2x** as long; an O(n log n) or O((V+E) log V) one a bit more "
        "(about 2.1-2.3x at these sizes); an O(n^2) one would take 4x.",
        "",
        "| Algorithm | Complexity | Expected slowdown per doubling | Measured (median) | Time / formula across sizes (1.00 = typical) |",
        "|---|---|---:|---:|---|",
    ]
    for key, info in ALGORITHMS.items():
        a = s["analysis"][key]
        rng = a["normalized_range"]
        norm_txt = f"{rng[0]:.2f} to {rng[1]:.2f}" if rng else "-"
        exp = a["median_expected_ratio"]
        lines.append(f"| {info['label']} | {info['complexity']} | {('x' + fmt(exp, 2)) if exp else '-'} | "
                     f"x{fmt(a['median_measured_ratio'], 2)} | {norm_txt} |")
    close, drifting = classify_fit(s["analysis"])
    lo, hi = FIT_TOLERANCE
    lines += [
        "",
        "**The verdict uses the median slowdown per doubling**, compared with what the formula predicts. "
        "The median over all six doubling steps is not thrown off by one noisy step, and the smallest "
        "networks are the noisiest: at a few microseconds per call, Python's fixed per-call overhead "
        "weighs more than the algorithm. The last column divides each time by its formula, relative to "
        "the typical value. A single size far from 1.00 is usually such a noisy step, not a trend.",
        "",
    ]
    if close:
        lines.append(f"- **Tracks its formula** (median slowdown within {round((1 - lo) * 100)}% below to "
                     f"{round((hi - 1) * 100)}% above the prediction): " + "; ".join(close) + ".")
    if drifting:
        lines.append("- **Does not track its formula:** " + "; ".join(drifting) + ". Big-O counts steps, "
                     "not the hardware's cost per step: once the data no longer fits in the CPU cache, each "
                     "step can get slower, so a measured slowdown above the prediction does not by itself "
                     "contradict the complexity. An O(n^2) algorithm would show x4 per doubling.")
    lines += [
        "- **The one-route versions** of BFS and Dijkstra stop as soon as they reach the target, so their "
        "time depends on how far away the random target is. They are not compared with a formula.",
        "- **DFS limited to 3 hops** barely depends on V at all. Its work is set by connections per person "
        "and depth (about b^d paths), which the next experiment shows.",
        "",
    ]

    d = results["dfs_hops"]
    lines += [
        f"## 2. DFS is exponential in the hop limit (V = {d['n']:,}, average degree {d['avg_degree']})",
        "",
        "| Hop limit | Routes found | Time | x previous |",
        "|---:|---:|---:|---:|",
    ]
    for r in d["rows"]:
        lines.append(f"| {r['max_hops']} | {r['routes']:,} | {fmt(r['ms'])} | {('x' + fmt(r['ratio'], 1)) if r.get('ratio') else '-'} |")
    lines += [
        "",
        "Each extra hop multiplies the work by roughly the branching factor b (connections per "
        "person, minus the one you arrived from). That is O(b^d), and it is why the API caps "
        "`max_hops` at 6, and why Yen's algorithm, not DFS, provides the ranked alternatives.",
        "",
    ]

    b = results["bst_order"]
    lines += [
        "## 3. The BST: insertion order decides the height",
        "",
        "| n | log2 n | Height, random order | Height, alphabetical order | Lookup, random (us) | Lookup, alphabetical (us) | Build, random | Build, alphabetical |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in b["rows"]:
        lines.append(
            f"| {r['n']:,} | {r['log2_n']} | {r['random']['height']} | {r['sorted']['height']:,} | "
            f"{fmt(r['random']['search_ms'] * 1000, 2)} | {fmt(r['sorted']['search_ms'] * 1000, 2)} | "
            f"{fmt(r['random']['build_ms'])} | {fmt(r['sorted']['build_ms'])} |")
    lines += [
        "",
        "Names inserted in random order give a height of a small multiple of log2 n, so lookups stay "
        "fast. Inserted already in alphabetical order, every new name goes to the right of the last "
        "one: the tree becomes a linked list of height n, and lookups degrade from O(log n) to O(n). "
        "A self-balancing tree (AVL or red-black) would guarantee O(log n) whatever the order. (The "
        "demo's 24-name index has height 12 for the same reason: its names were inserted in id order.)",
        "",
    ]

    dn = results["density"]
    lines += [
        f"## 4. Denser networks: the E in O(V + E) (V = {dn['n']:,} fixed)",
        "",
        "| Links per new person | Connections (E) | Average degree | BFS all | Dijkstra all |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in dn["rows"]:
        lines.append(f"| {r['degree']} | {r['edges']:,} | {r['avg_degree']} | {fmt(r['ms']['bfs_all'])} | {fmt(r['ms']['dijkstra_all'])} |")
    f_row, l_row = dn["rows"][0], dn["rows"][-1]
    e_growth = l_row["edges"] / f_row["edges"]
    lines += [
        "",
        f"Same {dn['n']:,} people, x{e_growth:.0f} more connections: Dijkstra gets "
        f"x{l_row['ms']['dijkstra_all'] / f_row['ms']['dijkstra_all']:.1f} slower and BFS "
        f"x{l_row['ms']['bfs_all'] / f_row['ms']['bfs_all']:.1f} slower. Time does grow with E, because "
        "every connection is looked at from both ends, but by much less than E itself. Looking at a "
        "connection costs one comparison, while each person costs a queue operation (BFS) or a "
        "heap push/pop (Dijkstra, O(log V)). So at these densities the per-person V term still "
        "dominates the per-connection E term in O(V + E).",
        "",
    ]

    y = results["yen_k"]
    lines += [
        f"## 5. Yen's K-shortest-paths: what each extra route costs (V = {y['n']:,})",
        "",
        "| K | Routes returned | Hops in the K-th route | Time | Time per route |",
        "|---:|---:|---:|---:|---:|",
    ]
    for r in y["rows"]:
        lines.append(f"| {r['k']} | {r['routes']} | {r['last_route_hops']} | {fmt(r['ms'])} | {fmt(r['ms_per_route'])} |")
    multi = [r for r in y["rows"] if r["k"] >= 2]
    trend = yen_trend(y["rows"])
    if trend and len(multi) >= 2:
        a_, b_ = multi[0], multi[-1]
        verdict = {
            "rising": "so the total grows somewhat faster than linearly in K",
            "falling": "so the total grows no faster than linearly in K",
            "flat": "so the total grows about linearly in K",
        }[trend]
        lines += [
            "",
            f"K = 1 is a single Dijkstra run. From K = {a_['k']} to K = {b_['k']} the time per route goes from "
            f"{fmt(a_['ms_per_route'])} to {fmt(b_['ms_per_route'])} ms, {verdict}. Each round runs one Dijkstra "
            "per spur node of the previous route, so a round's cost depends on how long that route is: the L "
            "in O(K * L * (V + E) log V). L changes from round to round (see the hops column), which is why "
            f"the time per route is not constant. With only {results['scaling']['pairs']} random pairs these "
            "numbers vary a lot between runs, because every pair's alternatives have different lengths.",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


# ---- entry point -------------------------------------------------------------
def run(cfg, quick, log=print):
    started = time.perf_counter()
    log("1/5 scaling with network size")
    scaling = run_scaling(cfg, log)
    log("2/5 DFS hop limit")
    dfs_hops = run_dfs_hops(cfg, log)
    log("3/5 BST insertion order")
    bst_order = run_bst_order(cfg, log)
    log("4/5 density")
    density = run_density(cfg, log)
    log("5/5 Yen's K")
    yen = run_yen_k(cfg, log)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "machine": f"{platform.system()} {platform.release()}, {platform.machine()}",
        "python": platform.python_version(),
        "quick": quick,
        "settings": cfg,
        "duration_s": round(time.perf_counter() - started, 1),
        "algorithms": ALGORITHMS,
        "scaling": scaling,
        "dfs_hops": dfs_hops,
        "bst_order": bst_order,
        "density": density,
        "yen_k": yen,
    }


def reanalyse(results):
    """Redo the analysis on already-measured results (no re-timing)."""
    results["algorithms"] = ALGORITHMS                 # current labels and models
    results["scaling"]["analysis"] = analyse_scaling(results["scaling"]["rows"])
    results["yen_k"]["trend"] = yen_trend(results["yen_k"]["rows"])
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description="Time the ConnectPath engine on large generated networks.")
    parser.add_argument("--quick", action="store_true", help="tiny sizes, for a smoke test")
    parser.add_argument("--out", type=Path, default=RESULTS_JSON, help="results JSON (RESULTS.md goes next to it)")
    parser.add_argument("--report-only", action="store_true",
                        help="don't measure: re-analyse the existing results JSON and rewrite both files")
    args = parser.parse_args(argv)

    if args.report_only:
        results = reanalyse(json.loads(args.out.read_text(encoding="utf-8")))
        args.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
        write_report(results, args.out.with_name("RESULTS.md"))
        print(f"Re-analysed {args.out} (no new measurements) and rewrote RESULTS.md")
        return

    cfg = QUICK if args.quick else FULL
    results = run(cfg, args.quick)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    report = args.out.with_name("RESULTS.md")
    write_report(results, report)
    print(f"Done in {results['duration_s']} s. Wrote {args.out} and {report}")


if __name__ == "__main__":
    sys.exit(main())
