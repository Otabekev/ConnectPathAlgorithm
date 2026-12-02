/*
 * ConnectPath performance page.
 *
 * Displays perf/results.json, which `python -m perf.benchmark` measured
 * offline. Everything shown, including the expected-vs-measured ratios, was
 * computed in Python; this file only draws it. Charts are plain SVG.
 */
"use strict";

const SVG_NS = "http://www.w3.org/2000/svg";

/* Categorical slots, validated together (light mode, white surface):
   CVD dE >= 9.1, normal-vision dE >= 22.9. Aqua and yellow are under 3:1
   against white, so every line also gets a text label and a table. */
const SERIES = {
  bfs_all:      { color: "#2a78d6", short: "BFS" },
  dijkstra_all: { color: "#eb6834", short: "Dijkstra" },
  yen_k5:       { color: "#1baf7a", short: "Yen K=5" },
  dfs_3hops:    { color: "#eda100", short: "DFS ≤ 3 hops" },
};
const CHART_KEYS = ["bfs_all", "dijkstra_all", "yen_k5", "dfs_3hops"];

/* ------------------------------------------------------------- formatting */
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function fmtMs(v) {
  if (v === null || v === undefined) return "–";
  if (v >= 1000) return `${(v / 1000).toFixed(v >= 10000 ? 1 : 2)} s`;
  if (v >= 100) return `${v.toFixed(0)} ms`;
  if (v >= 10) return `${v.toFixed(1)} ms`;
  if (v >= 1) return `${v.toFixed(2)} ms`;
  const us = v * 1000;
  if (us >= 100) return `${us.toFixed(0)} µs`;
  if (us >= 10) return `${us.toFixed(1)} µs`;
  return `${us.toFixed(2)} µs`;
}

function tickMs(v) {          // decade ticks: 1 µs, 10 µs, ... 1 ms ... 1 s
  if (v >= 1000) return `${v / 1000} s`;
  if (v >= 1) return `${v} ms`;
  return `${Math.round(v * 1000)} µs`;
}

function fmtInt(n) { return Number(n).toLocaleString("en-US"); }
function fmtSize(n) { return n >= 1000 ? `${n / 1000}K` : String(n); }
function fmtRatio(r) { return r === null || r === undefined ? "–" : `×${r.toFixed(2)}`; }

/* ------------------------------------------------------------- svg helpers */
function el(name, attrs = {}, parent = null) {
  const node = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (parent) parent.appendChild(node);
  return node;
}

/*
 * Line chart with a log-scale y axis (times span microseconds to seconds).
 *   xs:      x values (sizes or hop limits), in order
 *   xMode:   "log2" (sizes doubling) or "linear"
 *   series:  [{ key, label, color, values: [ms per x] }]
 *   xTitle:  axis title; xTick(v): tick label; xHead(v): tooltip header
 */
function lineChart(host, { xs, xMode, series, xTitle, xTick, xHead, ariaLabel }) {
  const height = 320;
  const margin = { top: 14, right: 132, bottom: 48, left: 64 };

  function render() {
    host.innerHTML = "";
    const width = Math.max(260, host.clientWidth);
    const narrow = width < 560;
    const m = { ...margin, right: narrow ? 16 : margin.right };
    const plotW = width - m.left - m.right;
    const plotH = height - m.top - m.bottom;

    let lo = Infinity, hi = -Infinity;
    for (const s of series) for (const v of s.values) {
      if (v > 0 && v < lo) lo = v;
      if (v > hi) hi = v;
    }
    const dLo = Math.floor(Math.log10(lo));
    const dHi = Math.ceil(Math.log10(hi));
    const xPos = (v) => (xMode === "log2" ? Math.log2(v) : v);
    const x0 = xPos(xs[0]), x1 = xPos(xs[xs.length - 1]);
    const sx = (v) => m.left + ((xPos(v) - x0) / (x1 - x0)) * plotW;
    const sy = (v) => m.top + plotH - ((Math.log10(v) - dLo) / (dHi - dLo)) * plotH;

    const svg = el("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img",
                            "aria-label": ariaLabel, tabindex: "0", class: "chart-svg" }, host);

    // grid + y ticks (decades; every other one if crowded)
    const step = dHi - dLo > 6 ? 2 : 1;
    for (let d = dLo; d <= dHi; d += step) {
      const v = 10 ** d;
      const y = sy(v);
      el("line", { x1: m.left, x2: m.left + plotW, y1: y, y2: y, class: "grid" }, svg);
      const t = el("text", { x: m.left - 8, y: y + 4, class: "tick", "text-anchor": "end" }, svg);
      t.textContent = tickMs(v);
    }
    // x ticks + baseline
    el("line", { x1: m.left, x2: m.left + plotW, y1: m.top + plotH, y2: m.top + plotH, class: "axis" }, svg);
    xs.forEach((v, i) => {
      if (narrow && xs.length > 5 && i % 2 === 1) return;
      const t = el("text", { x: sx(v), y: m.top + plotH + 18, class: "tick", "text-anchor": "middle" }, svg);
      t.textContent = xTick(v);
    });
    const xt = el("text", { x: m.left + plotW / 2, y: height - 6, class: "axis-title", "text-anchor": "middle" }, svg);
    xt.textContent = xTitle;
    const yt = el("text", { x: 14, y: m.top + plotH / 2, class: "axis-title", "text-anchor": "middle",
                            transform: `rotate(-90 14 ${m.top + plotH / 2})` }, svg);
    yt.textContent = "time (log scale)";

    // lines + markers
    const markerSets = [];
    for (const s of series) {
      let d = "";
      s.values.forEach((v, i) => { d += `${i ? "L" : "M"}${sx(xs[i]).toFixed(1)},${sy(v).toFixed(1)}`; });
      el("path", { d, fill: "none", stroke: s.color, "stroke-width": 2,
                   "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      markerSets.push(s.values.map((v, i) => el("circle", {
        cx: sx(xs[i]), cy: sy(v), r: 4, fill: s.color, stroke: "#ffffff", "stroke-width": 2 }, svg)));
    }

    // direct end labels (skipped on narrow screens, and when one would
    // overlap another; the legend above the chart always names every line)
    if (!narrow) {
      const placed = [];
      for (const s of series) {
        const last = s.values.length - 1;
        const y = sy(s.values[last]);
        let clash = false;
        for (const p of placed) if (Math.abs(p - y) < 26) clash = true;
        if (clash) continue;
        placed.push(y);
        const x = sx(xs[last]) + 10;
        const name = el("text", { x, y: y - 2, class: "end-label" }, svg);
        name.textContent = s.label;
        const val = el("text", { x, y: y + 12, class: "end-value" }, svg);
        val.textContent = fmtMs(s.values[last]);
      }
    }

    // hover / keyboard layer: crosshair snaps to the nearest x
    const cross = el("line", { y1: m.top, y2: m.top + plotH, class: "crosshair", visibility: "hidden" }, svg);
    const hit = el("rect", { x: m.left, y: m.top, width: plotW, height: plotH, fill: "transparent" }, svg);
    const tip = document.getElementById("chart-tooltip");
    let current = -1;

    function show(i) {
      current = i;
      const x = sx(xs[i]);
      cross.setAttribute("x1", x);
      cross.setAttribute("x2", x);
      cross.setAttribute("visibility", "visible");
      markerSets.forEach((set) => set.forEach((c, j) => c.setAttribute("r", j === i ? 6 : 4)));

      tip.replaceChildren();
      const head = document.createElement("div");
      head.className = "tip-head";
      head.textContent = xHead(xs[i]);
      tip.appendChild(head);
      for (const s of series) {
        const row = document.createElement("div");
        row.className = "tip-row";
        const key = document.createElement("span");
        key.className = "tip-key";
        key.style.borderColor = s.color;
        const value = document.createElement("strong");
        value.textContent = fmtMs(s.values[i]);
        const label = document.createElement("span");
        label.className = "tip-label";
        label.textContent = s.label;
        row.append(key, value, label);
        tip.appendChild(row);
      }
      tip.hidden = false;
      const box = svg.getBoundingClientRect();
      const tipW = tip.offsetWidth;
      let left = box.left + window.scrollX + x + 14;
      if (left + tipW > window.scrollX + document.documentElement.clientWidth - 8) left -= tipW + 28;
      tip.style.left = `${left}px`;
      tip.style.top = `${box.top + window.scrollY + m.top}px`;
    }

    function hide() {
      current = -1;
      cross.setAttribute("visibility", "hidden");
      markerSets.forEach((set) => set.forEach((c) => c.setAttribute("r", 4)));
      tip.hidden = true;
    }

    function nearest(clientX) {
      const px = clientX - svg.getBoundingClientRect().left;
      let best = 0, bestD = Infinity;
      xs.forEach((v, i) => {
        const dist = Math.abs(sx(v) - px);
        if (dist < bestD) { bestD = dist; best = i; }
      });
      return best;
    }

    hit.addEventListener("pointermove", (e) => show(nearest(e.clientX)));
    hit.addEventListener("pointerleave", hide);
    svg.addEventListener("focus", () => show(current >= 0 ? current : xs.length - 1));
    svg.addEventListener("blur", hide);
    svg.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { show(Math.min(xs.length - 1, current + 1)); e.preventDefault(); }
      if (e.key === "ArrowLeft") { show(Math.max(0, current - 1)); e.preventDefault(); }
      if (e.key === "Escape") { hide(); svg.blur(); }
    });
  }

  render();
  let timer = null;
  new ResizeObserver(() => { clearTimeout(timer); timer = setTimeout(render, 80); }).observe(host);
}

function legendHtml(series) {
  return `<ul class="chart-legend">${series.map((s) =>
    `<li><span class="legend-key" style="border-color:${s.color}"></span>${esc(s.label)}</li>`).join("")}</ul>`;
}

/* ------------------------------------------------------------------ page */
function render(r) {
  const s = r.scaling;
  const algos = r.algorithms;
  const rows = s.rows;
  const first = rows[0], last = rows[rows.length - 1];
  const growth = last.n / first.n;
  const a = s.analysis;

  const scalingSeries = CHART_KEYS.map((k) => ({
    key: k, label: algos[k].label, color: SERIES[k].color, values: rows.map((row) => row.ms[k]) }));

  const doublingRows = Object.keys(algos).map((k) => {
    const an = a[k];
    const norm = an.normalized_range ? `${an.normalized_range[0].toFixed(2)} – ${an.normalized_range[1].toFixed(2)}` : "–";
    const verdict = an.fit === "close" ? "tracks its formula"
      : an.fit === "drifting" ? "does not track its formula" : "–";
    return `<tr><th scope="row">${esc(algos[k].label)}</th><td>${esc(algos[k].complexity)}</td>
      <td class="num">${an.median_expected_ratio ? fmtRatio(an.median_expected_ratio) : "–"}</td>
      <td class="num"><strong>${fmtRatio(an.median_measured_ratio)}</strong></td>
      <td class="num">${norm}</td><td class="verdict verdict-${an.fit || "none"}">${verdict}</td></tr>`;
  }).join("");

  const fullKeys = Object.keys(algos);
  const fullTable = `<table class="data-table">
    <thead><tr><th scope="col">People</th><th scope="col">Connections</th>${fullKeys.map((k) =>
      `<th scope="col">${esc(algos[k].label)}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((row) => `<tr><th scope="row">${fmtInt(row.n)}</th><td class="num">${fmtInt(row.edges)}</td>${fullKeys.map((k) =>
      `<td class="num">${fmtMs(row.ms[k])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;

  const d = r.dfs_hops;
  // One series: the section heading names it, so its label stays short.
  const dfsSeries = [{ key: "dfs", label: "DFS", color: SERIES.bfs_all.color,
                       values: d.rows.map((row) => row.ms) }];

  const b = r.bst_order;
  const lastBst = b.rows[b.rows.length - 1];
  const dn = r.density;
  const y = r.yen_k;
  const when = r.generated_at.slice(0, 16).replace("T", " ");

  document.getElementById("perf-root").innerHTML = `
    <section class="perf-intro card">
      <p>Every algorithm here is the hand-written one the app uses. Networks of up to
        <strong>${fmtInt(last.n)} people</strong> were generated with fixed seeds (each new person links to
        ${s.degree} earlier people), and every time is the <strong>median over ${s.pairs} random start/target pairs</strong>.
        Measured ${esc(when)} UTC on ${esc(r.machine)}, Python ${esc(r.python)}${r.quick ? " &middot; <strong>quick smoke-test run</strong>" : ""}.</p>
      <p class="hint">Reproduce: <code>.venv\\Scripts\\python -m perf.benchmark</code> (about ${Math.max(1, Math.round(r.duration_s / 60))} min). Full tables: <code>perf/RESULTS.md</code>.</p>
    </section>

    <section class="card perf-section">
      <h2>1. Double the network: how much slower does each algorithm get?</h2>
      <p class="lede">The network grows ${growth}&times;, from ${fmtInt(first.n)} to ${fmtInt(last.n)} people. On log-log axes a
        straight line means polynomial growth, and steeper means a higher power. DFS limited to 3 hops stays almost flat,
        because its work depends on connections per person and depth, not on network size.</p>
      ${legendHtml(scalingSeries)}
      <div class="chart" id="chart-scaling"></div>
      <h3>Slowdown each time the network doubles</h3>
      <p class="section-note">Linear O(V + E) predicts &times;2; O((V + E) log V) and O(n log n) predict a little more;
        O(n&sup2;) would be &times;4. The verdict compares the <strong>median</strong> measured slowdown over all doubling steps
        with the prediction, so one noisy step can't sway it. &ldquo;Time &divide; formula&rdquo; is each size's time divided by
        its formula, relative to the typical value; a single size far from 1.00 is usually a noisy step (the smallest
        networks are the noisiest). The one-route versions stop at the target, so their time depends on where it is,
        and they are not compared with a formula. Absolute times vary with the machine and its load; the ratios are
        what matter.</p>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th scope="col">Algorithm</th><th scope="col">Complexity</th><th scope="col" class="num">Expected</th>
          <th scope="col" class="num">Measured</th><th scope="col" class="num">Time &divide; formula</th><th scope="col">Verdict</th></tr></thead>
        <tbody>${doublingRows}</tbody></table></div>
      <details class="table-toggle"><summary>All measured times</summary><div class="table-wrap">${fullTable}</div></details>
    </section>

    <section class="card perf-section">
      <h2>2. DFS is exponential in the hop limit</h2>
      <p class="lede">${fmtInt(d.n)} people, average ${d.avg_degree} connections each. On a log scale, exponential growth is a
        straight line: every extra hop multiplies the work by roughly the branching factor. That is O(b<sup>d</sup>), why the API caps
        <code>max_hops</code> at 6, and why the ranked alternatives come from Yen's algorithm instead.</p>
      <div class="chart" id="chart-dfs"></div>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th scope="col">Hop limit</th><th scope="col" class="num">Routes found</th><th scope="col" class="num">Time</th><th scope="col" class="num">&times; previous</th></tr></thead>
        <tbody>${d.rows.map((row) => `<tr><th scope="row">${row.max_hops}</th><td class="num">${fmtInt(row.routes)}</td>
          <td class="num">${fmtMs(row.ms)}</td><td class="num">${row.ratio ? `&times;${row.ratio.toFixed(1)}` : "–"}</td></tr>`).join("")}</tbody>
      </table></div>
    </section>

    <section class="card perf-section">
      <h2>3. The BST: insertion order decides everything</h2>
      <p class="lede">With ${fmtInt(lastBst.n)} names inserted in random order, the tree is <strong>${lastBst.random.height}</strong> levels deep.
        Inserted in alphabetical order, it is <strong>${fmtInt(lastBst.sorted.height)}</strong> levels deep: a linked list, where a lookup checks
        every name. Average O(log n) becomes worst-case O(n). A self-balancing tree (AVL, red-black) would prevent this.</p>
      <div class="table-wrap"><table class="data-table">
        <thead><tr><th scope="col">Names</th><th scope="col" class="num">log₂ n</th><th scope="col" class="num">Height, random</th>
          <th scope="col" class="num">Height, alphabetical</th><th scope="col" class="num">Lookup, random</th><th scope="col" class="num">Lookup, alphabetical</th></tr></thead>
        <tbody>${b.rows.map((row) => `<tr><th scope="row">${fmtInt(row.n)}</th><td class="num">${row.log2_n}</td>
          <td class="num">${row.random.height}</td><td class="num">${fmtInt(row.sorted.height)}</td>
          <td class="num">${fmtMs(row.random.search_ms)}</td><td class="num">${fmtMs(row.sorted.search_ms)}</td></tr>`).join("")}</tbody>
      </table></div>
    </section>

    <div class="perf-pair">
      <section class="card perf-section">
        <h2>4. More connections, same people</h2>
        <p class="lede">${fmtInt(dn.n)} people each time. Going from ${fmtInt(dn.rows[0].edges)} to ${fmtInt(dn.rows[dn.rows.length - 1].edges)}
          connections, Dijkstra goes from ${fmtMs(dn.rows[0].ms.dijkstra_all)} to ${fmtMs(dn.rows[dn.rows.length - 1].ms.dijkstra_all)}.
          Time grows with E, but much less than E itself: checking a connection is one comparison, while each
          person costs a heap operation, so the V part of O(V + E) still dominates.</p>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th scope="col" class="num">Avg. connections</th><th scope="col" class="num">E</th><th scope="col" class="num">BFS</th><th scope="col" class="num">Dijkstra</th></tr></thead>
          <tbody>${dn.rows.map((row) => `<tr><th scope="row" class="num">${row.avg_degree}</th><td class="num">${fmtInt(row.edges)}</td>
            <td class="num">${fmtMs(row.ms.bfs_all)}</td><td class="num">${fmtMs(row.ms.dijkstra_all)}</td></tr>`).join("")}</tbody>
        </table></div>
      </section>
      <section class="card perf-section">
        <h2>5. What each extra Yen route costs</h2>
        <p class="lede">${fmtInt(y.n)} people. K = 1 is a single Dijkstra run. In this run the time per route
          ${{ rising: "rises with K, so the total grows somewhat faster than linearly",
              falling: "falls with K, so the total grows no faster than linearly",
              flat: "stays about flat, so the total grows about linearly" }[y.trend] || "varies"}.
          Each round runs one Dijkstra per stop of the previous route, so its cost depends on that route's length:
          the L in O(K &middot; L &middot; (V + E) log V). With few random pairs, these numbers vary between runs.</p>
        <div class="table-wrap"><table class="data-table">
          <thead><tr><th scope="col" class="num">K</th><th scope="col" class="num">K-th route hops</th><th scope="col" class="num">Time</th><th scope="col" class="num">Per route</th></tr></thead>
          <tbody>${y.rows.map((row) => `<tr><th scope="row" class="num">${row.k}</th><td class="num">${row.last_route_hops ?? "–"}</td>
            <td class="num">${fmtMs(row.ms)}</td><td class="num">${fmtMs(row.ms_per_route)}</td></tr>`).join("")}</tbody>
        </table></div>
      </section>
    </div>`;

  lineChart(document.getElementById("chart-scaling"), {
    xs: rows.map((row) => row.n), xMode: "log2", series: scalingSeries,
    xTitle: "people in the network (log scale, doubling)", xTick: fmtSize,
    xHead: (n) => `${fmtInt(n)} people`,
    ariaLabel: `Running time against network size for ${scalingSeries.map((x) => x.label).join(", ")}. Values are in the table below.`,
  });
  lineChart(document.getElementById("chart-dfs"), {
    xs: d.rows.map((row) => row.max_hops), xMode: "linear", series: dfsSeries,
    xTitle: "DFS hop limit", xTick: (h) => String(h), xHead: (h) => `Hop limit ${h}`,
    ariaLabel: "DFS running time against hop limit, log scale. Values are in the table below.",
  });
}

async function init() {
  const root = document.getElementById("perf-root");
  try {
    const res = await fetch("/api/performance");
    if (res.status === 404) {
      root.innerHTML = `<section class="card perf-section"><h2>No results yet</h2>
        <p>Run the benchmark once, then reload this page:</p>
        <pre><code>.venv\\Scripts\\python -m perf.benchmark</code></pre></section>`;
      return;
    }
    if (!res.ok) throw new Error(res.statusText);
    render(await res.json());
  } catch (err) {
    root.innerHTML = `<section class="card perf-section"><div class="banner warn">Could not load the results: ${esc(err.message)}</div></section>`;
  }
}

init();
