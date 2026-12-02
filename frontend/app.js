/*
 * ConnectPath frontend.
 *
 * This file only DISPLAYS results. Every route, ranking and ordering comes
 * from the hand-written Python engine through the /api endpoints. Nothing here
 * searches, finds paths or sorts. Even the ring layout of the graph uses BFS
 * hop levels computed by the server.
 */
"use strict";

const $ = (sel) => document.querySelector(sel);

const state = {
  source: null,        // {id, name, ...}
  target: null,
  routes: null,        // last /api/routes response
  graphSourceId: null, // whose BFS rings the graph currently shows
  searchMatchIds: null,// people in the last search result (highlighted in search mode)
};

let cy = null;         // Cytoscape instance (null if the library did not load)

/* ------------------------------------------------------------------ utils */
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(path) {
  const res = await fetch(path);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch (_) { /* keep statusText */ }
    throw new Error(detail);
  }
  return res.json();
}

let toastTimer = null;
function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 3500);
}

function role(p) {
  if (!p.title && !p.company) return "Your profile";
  return [p.title, p.company].filter(Boolean).join(" · ");
}

function clampInput(el, lo, hi) {
  let v = parseInt(el.value, 10);
  if (Number.isNaN(v)) v = lo;
  v = Math.min(hi, Math.max(lo, v));
  el.value = v;
  return v;
}

async function findPersonByName(name) {
  const found = await api(`/api/people?q=${encodeURIComponent(name)}&limit=1`);
  return found.length ? found[0] : null;
}

/* ---------------------------------------------------------- name pickers */
/*
 * options:
 *   onSelect(person)  a suggestion was chosen
 *   onType()          the text was edited, so any earlier choice no longer applies
 *   onEnter()         Enter pressed (after choosing the highlighted suggestion, if any)
 *   restore()         returns the person to show again if the box is left
 *                     without a choice (for a box that must never be empty)
 */
function createPicker(input, list, { onSelect, onType, onEnter, restore }) {
  let items = [];
  let active = -1;
  let timer = null;
  let selected = null;
  let requestNo = 0;

  async function load() {
    const mine = ++requestNo;
    try {
      const q = selected && input.value === selected.name ? "" : input.value.trim();
      const people = await api(`/api/people?q=${encodeURIComponent(q)}&limit=1000`);   // everyone; the list scrolls
      if (mine !== requestNo) return;          // a newer keystroke won
      items = people;
      active = items.length ? 0 : -1;
      render();
    } catch (err) {
      toast(`Name search failed: ${err.message}`);
    }
  }

  function render() {
    list.innerHTML = items.map((p, i) => `
      <li role="option" data-index="${i}" aria-selected="${i === active}">
        <span>${esc(p.name)}</span><small>${esc(role(p))}</small>
      </li>`).join("");
    list.hidden = items.length === 0;
    const current = list.querySelector('[aria-selected="true"]');
    if (current) current.scrollIntoView({ block: "nearest" });   // follow the arrow keys
    input.setAttribute("aria-expanded", String(!list.hidden));
  }

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
  }

  function choose(person) {
    selected = person;
    input.value = person.name;
    close();
    onSelect(person);
  }

  input.addEventListener("input", () => {
    selected = null;
    if (onType) onType();
    clearTimeout(timer);
    timer = setTimeout(load, 120);
  });
  input.addEventListener("focus", () => { input.select(); load(); });
  input.addEventListener("blur", () => setTimeout(() => {
    close();
    if (restore && !selected) {
      const person = restore();
      if (person) { selected = person; input.value = person.name; }
    }
  }, 120));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      if (!list.hidden && active >= 0) choose(items[active]);
      if (onEnter) onEnter();
      return;
    }
    if (list.hidden) return;
    if (e.key === "ArrowDown") { active = Math.min(active + 1, items.length - 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { active = Math.max(active - 1, 0); render(); e.preventDefault(); }
    else if (e.key === "Escape") { close(); }
  });
  list.addEventListener("mousedown", (e) => {
    const li = e.target.closest("li");
    if (!li) return;
    e.preventDefault();
    choose(items[Number(li.dataset.index)]);
  });

  return {
    get: () => selected,
    set(person) { selected = person; input.value = person ? person.name : ""; },
    text: () => input.value.trim(),
  };
}

/* ------------------------------------------------------------------ graph */
const CY_STYLE = [
  { selector: "node", style: {
      "background-color": "#ffffff",
      "border-width": 2, "border-color": "#64748b",
      "width": "mapData(degree, 0, 15, 20, 38)", "height": "mapData(degree, 0, 15, 20, 38)",
      "label": "data(name)", "font-size": 12, "color": "#0f172a",
      "text-valign": "bottom", "text-margin-y": 4,
      "text-background-color": "#ffffff", "text-background-opacity": 0.85, "text-background-padding": 2,
      "transition-property": "opacity", "transition-duration": "180ms",
      "z-index-compare": "manual", "z-index": 5,
  } },
  { selector: "node.unreachable", style: { "border-style": "dashed", "color": "#64748b" } },
  { selector: "edge", style: {
      "width": "mapData(strength, 1, 10, 1, 6)",
      "line-color": "#cbd5e1", "curve-style": "bezier",
      "transition-property": "opacity", "transition-duration": "180ms",
      "z-index-compare": "manual", "z-index": 1,
  } },
  { selector: ".faded", style: { "opacity": 0.14 } },
  /* Route edges (and their strength labels) draw ABOVE the people, so a label
     is never hidden under a node that sits between two route stops. */
  { selector: "edge.route", style: {
      "label": "data(strength)", "font-size": 13, "font-weight": 700, "color": "#0f172a",
      "text-background-color": "#ffffff", "text-background-opacity": 1, "text-background-padding": 3,
      "text-background-shape": "roundrectangle", "text-border-width": 1, "text-border-color": "#94a3b8",
      "text-border-opacity": 1, "z-index": 20,
  } },
  { selector: "edge.bfs", style: { "line-color": "#1d4ed8", "line-style": "dashed", "line-dash-pattern": [9, 5], "width": 5 } },
  { selector: "edge.dij", style: { "line-color": "#c2410c", "line-style": "solid", "width": 6 } },
  { selector: "edge.alt", style: { "line-color": "#7e22ce", "line-style": "solid", "width": 6 } },
  { selector: "node.on-route", style: { "border-width": 3, "border-color": "#0f172a" } },
  { selector: "node.match", style: { "border-width": 4, "border-color": "#0f172a", "font-weight": 700 } },
  { selector: "node.src", style: { "background-color": "#0f172a", "border-color": "#0f172a", "font-weight": 700 } },
  { selector: "node.dst", style: { "background-color": "#facc15", "border-color": "#0f172a", "border-width": 3, "font-weight": 700 } },
  { selector: "node:selected", style: { "overlay-color": "#1d4ed8", "overlay-opacity": 0.15, "overlay-padding": 6 } },
  /* Large networks: names would overlap, so only the people that matter get one. */
  { selector: "node.big", style: { "text-opacity": 0, "text-background-opacity": 0,
      "width": 34, "height": 34, "border-width": 5, "background-color": "#cbd5e1" } },
  { selector: "node.big.src", style: { "background-color": "#0f172a", "width": 52, "height": 52 } },
  { selector: "node.big.dst", style: { "background-color": "#facc15", "width": 52, "height": 52 } },
  { selector: "node.big.on-route", style: { "background-color": "#ffffff" } },
  { selector: "node.big.src.on-route", style: { "background-color": "#0f172a" } },
  { selector: "node.big.dst.on-route", style: { "background-color": "#facc15" } },
  { selector: "node.big.on-route, node.big.match, node.big.src, node.big.dst, node.big.hover", style: {
      "text-opacity": 1, "text-background-opacity": 0.9, "font-size": 26, "z-index": 30,
  } },
  { selector: "edge.big", style: { "width": 1, "opacity": 0.35 } },
  { selector: "edge.big.faded", style: { "opacity": 0.06 } },
  { selector: "edge.big.route", style: { "width": 8, "opacity": 1, "font-size": 22 } },
];

const BIG_NETWORK = 60;       // above this, use ring positions and hide most names

/* Positions for a large network: one band of rings per BFS level, so a crowded
   level wraps onto several concentric circles instead of one enormous one.
   People are placed company by company (grouped, not sorted). */
function ringPositions(nodes) {
  const levels = new Map();
  let maxHops = 0;
  for (const n of nodes) if (n.hops !== null && n.hops > maxHops) maxHops = n.hops;
  for (const n of nodes) {
    const level = n.hops === null ? maxHops + 1 : n.hops;
    if (!levels.has(level)) levels.set(level, new Map());
    const groups = levels.get(level);
    if (!groups.has(n.company)) groups.set(n.company, []);
    groups.get(n.company).push(n);
  }
  const positions = {};
  const spacing = 46;
  let radius = 0;
  for (let level = 0; level <= maxHops + 1; level++) {
    if (!levels.has(level)) continue;
    const members = [];
    for (const group of levels.get(level).values()) members.push(...group);
    if (level === 0) { positions[members[0].id] = { x: 0, y: 0 }; continue; }
    radius += 150;
    let placed = 0;
    while (placed < members.length) {
      const room = Math.max(4, Math.floor((2 * Math.PI * radius) / spacing));
      const count = Math.min(room, members.length - placed);
      for (let i = 0; i < count; i++) {
        const angle = (2 * Math.PI * i) / count - Math.PI / 2;
        positions[members[placed + i].id] = { x: radius * Math.cos(angle), y: radius * Math.sin(angle) };
      }
      placed += count;
      if (placed < members.length) radius += spacing;
    }
  }
  return positions;
}

function edgeId(a, b) { return a < b ? `e${a}-${b}` : `e${b}-${a}`; }

function ringOf(node, maxHops) {
  // Cytoscape's concentric layout puts HIGHER values nearer the middle.
  return node.hops === null ? 0 : maxHops + 1 - node.hops;
}

async function loadGraph(sourceId) {
  const data = await api(`/api/graph?source=${sourceId}`);
  renderStats(data.stats);
  state.graphSourceId = sourceId;
  if (typeof cytoscape === "undefined") {
    $("#graph-fallback").hidden = false;
    return data;
  }
  let maxHops = 0;
  for (const n of data.nodes) if (n.hops !== null && n.hops > maxHops) maxHops = n.hops;

  const big = data.nodes.length > BIG_NETWORK;
  const elements = [];
  for (const n of data.nodes) {
    elements.push({ group: "nodes", data: { ...n, id: String(n.id), ring: ringOf(n, maxHops) },
                    classes: `${n.hops === null ? "unreachable" : ""} ${big ? "big" : ""}` });
  }
  for (const e of data.edges) {
    elements.push({ group: "edges", data: { id: edgeId(e.source, e.target),
      source: String(e.source), target: String(e.target), strength: e.strength, cost: e.cost },
      classes: big ? "big" : "" });
  }

  if (!cy) {
    cy = cytoscape({
      container: $("#graph"), elements, style: CY_STYLE,
      minZoom: 0.05, maxZoom: 2.5,
    });
    cy.on("tap", "node", (evt) => showProfile(Number(evt.target.id())));
    cy.on("mouseover", "node", (evt) => evt.target.addClass("hover"));
    cy.on("mouseout", "node", (evt) => evt.target.removeClass("hover"));
    cy.on("tap", (evt) => { if (evt.target === cy) hideProfile(); });
    // When the panel changes size (window resize, layout settling), keep the
    // whole network in view.
    let fitTimer = null;
    new ResizeObserver(() => {
      clearTimeout(fitTimer);
      fitTimer = setTimeout(() => { cy.resize(); cy.fit(undefined, 30); }, 60);
    }).observe($("#graph"));
  } else {
    cy.elements().remove();
    cy.add(elements);
  }
  cy.resize();                       // measure the container before laying out
  const positions = big ? ringPositions(data.nodes) : null;
  cy.layout(big ? {
    name: "preset",
    positions: (node) => positions[node.id()],
    padding: 20,
    animate: false,
  } : {
    name: "concentric",
    concentric: (node) => node.data("ring"),
    levelWidth: () => 1,
    minNodeSpacing: 30,
    spacingFactor: 1.25,
    startAngle: (3 / 2) * Math.PI,
    padding: 30,
    animate: false,
  }).run();
  cy.fit(undefined, 30);
  markEndpoints();
  return data;
}

function markEndpoints() {
  if (!cy) return;
  cy.nodes().removeClass("src dst");
  if (state.source) cy.getElementById(String(state.source.id)).addClass("src");
  if (state.target) cy.getElementById(String(state.target.id)).addClass("dst");
}

/* Highlight a list of {route, cls}; everything else fades. Empty = clear. */
function highlight(items) {
  if (!cy) return;
  cy.batch(() => {
    cy.elements().removeStyle();
    cy.elements().removeClass("faded route bfs dij alt on-route match");
    if (!items.length) return;
    cy.elements().addClass("faded");
    for (const { route, cls } of items) {
      const ids = route.people.map((p) => p.id);
      for (const id of ids) cy.getElementById(String(id)).removeClass("faded").addClass("on-route");
      for (let i = 0; i + 1 < ids.length; i++) {
        cy.getElementById(edgeId(ids[i], ids[i + 1])).removeClass("faded").addClass(`route ${cls}`);
      }
    }
    cy.nodes(".src, .dst").removeClass("faded");
  });
  // In a large network, zoom to the route so its names can be read.
  if (items.length && cy.nodes(".big").length) {
    cy.fit(cy.elements(".on-route, .src, .dst"), 50);
    keepReadable();
  } else if (cy.nodes(".big").length) {
    cy.fit(undefined, 20);
  }
}

/* A long route zooms far out; enlarge its names, dots and lines to match. */
function keepReadable() {
  const k = 1 / cy.zoom();             // model units per screen pixel
  if (k <= 1) return;
  cy.nodes(".on-route, .src, .dst").style({
    "font-size": 12 * k, "width": 16 * k, "height": 16 * k, "border-width": 2 * k, "text-margin-y": 3 * k,
  });
  cy.edges(".route").style({ "width": 4 * k, "font-size": 11 * k, "line-dash-pattern": [7 * k, 4 * k] });
}

/* Search mode: keep the matching people (and the start) bold, fade the rest. */
function highlightMatches(ids) {
  if (!cy) return;
  cy.batch(() => {
    cy.elements().removeStyle();
    cy.elements().removeClass("faded route bfs dij alt on-route match");
    if (!ids.length) return;
    cy.elements().addClass("faded");
    for (const id of ids) cy.getElementById(String(id)).removeClass("faded").addClass("match");
    cy.nodes(".src").removeClass("faded");
  });
}

function renderStats(stats) {
  $("#stats").innerHTML = `
    <li><b>${stats.people}</b> people</li>
    <li><b>${stats.connections}</b> connections</li>
    <li><b>${stats.companies}</b> companies</li>`;
}

/* ---------------------------------------------------------- profile card */
async function showProfile(id) {
  try {
    const p = await api(`/api/people/${id}`);
    const top = p.connections.slice(0, 6);   // the API already lists strongest first
    const card = $("#profile-card");
    card.innerHTML = `
      <button type="button" class="close" aria-label="Close">&times;</button>
      <h3>${esc(p.name)}</h3>
      <p class="role">${esc(role(p))} &middot; ${p.degree} connection${p.degree === 1 ? "" : "s"}</p>
      ${top.length ? `<ul class="conn-list">${top.map((c) => `
        <li><span>${esc(c.person.name)}</span><span class="strength">strength ${c.strength}</span></li>`).join("")}
      </ul>` : `<p class="hint">No connections: nobody can introduce you to this person.</p>`}
      <div class="actions">
        <button type="button" class="primary" data-act="target">Route to here</button>
        <button type="button" class="secondary" data-act="source">Start from here</button>
      </div>`;
    card.hidden = false;
    card.querySelector(".close").onclick = hideProfile;
    card.querySelector('[data-act="target"]').onclick = () => { hideProfile(); setTarget(p); switchTab("route"); runRoutes(); };
    card.querySelector('[data-act="source"]').onclick = () => { hideProfile(); setSource(p); };
  } catch (err) {
    toast(`Could not load profile: ${err.message}`);
  }
}

function hideProfile() { $("#profile-card").hidden = true; }

/* ------------------------------------------------------------ selection */
let sourcePicker, targetPicker;

async function setSource(person, { rerun = true } = {}) {
  state.source = person;
  sourcePicker.set(person);
  try {
    await loadGraph(person.id);
  } catch (err) {
    toast(`Could not load the network: ${err.message}`);
  }
  if (!rerun) return;
  if (!$("#panel-route").hidden && state.target) runRoutes();
  else if (!$("#panel-search").hidden && $("#search-input").value.trim()) runSearch();
  else clearRouteResults();
}

function setTarget(person) {
  state.target = person;
  targetPicker.set(person);
  markEndpoints();
}

function clearRouteResults() {
  state.routes = null;
  $("#route-results").innerHTML = "";
  highlight([]);
}

/* ------------------------------------------------------------------ tabs */
function switchTab(name) {
  const route = name === "route";
  $("#tab-route").setAttribute("aria-selected", String(route));
  $("#tab-search").setAttribute("aria-selected", String(!route));
  $("#panel-route").hidden = !route;
  $("#panel-search").hidden = route;
  if (route && state.routes) applyFocus(currentFocus);
  else if (!route && state.searchMatchIds) highlightMatches(state.searchMatchIds);
  else highlight([]);
}

/* ---------------------------------------------------------------- routes */
let currentFocus = "both";

function chainHtml(route) {
  const parts = [];
  route.people.forEach((p, i) => {
    parts.push(`<span class="pname">${esc(p.name)}</span>`);
    if (i < route.edges.length) {
      parts.push(`<span class="edge" title="relationship strength ${route.edges[i].strength}">${route.edges[i].strength}</span>`);
    }
  });
  return `<span class="chain">${parts.join("")}</span>`;
}

function metricsHtml(route) {
  const avg = route.average_strength === null ? "–" : route.average_strength.toFixed(1);
  return `<span class="metrics">
      <span class="m"><span class="m-label">Hops</span><span class="m-val">${route.hops}</span></span>
      <span class="m"><span class="m-label">Cost</span><span class="m-val">${route.cost}</span></span>
      <span class="m"><span class="m-label">Avg strength</span><span class="m-val">${avg}</span></span>
    </span>`;
}

function routeCard(route, { key, cls, title, subtitle }) {
  return `<button type="button" class="route-card ${cls}" data-focus="${key}">
      <span class="rc-head"><strong>${title}</strong><small>${subtitle}</small></span>
      ${chainHtml(route)}
      ${metricsHtml(route)}
    </button>`;
}

const TIMING_LABELS = {
  bfs: "BFS", dijkstra: "Dijkstra", yen: "Yen's K-shortest", dfs: "DFS", merge_sort: "Merge sort",
  search_and_rank: "Search + rank (Dijkstra, BFS, merge sort)",
};

function timingsHtml(timings) {
  let max = 0;
  for (const v of Object.values(timings)) if (v > max) max = v;
  const rows = Object.entries(timings).map(([k, v]) => {
    const pct = max > 0 ? Math.max(2, (v / max) * 100) : 2;
    return `<span>${esc(TIMING_LABELS[k] || k)}</span>
            <span class="bar"><span style="width:${pct.toFixed(1)}%"></span></span>
            <span class="ms">${v.toFixed(3)} ms</span>`;
  });
  return `<div class="timings">${rows.join("")}</div>`;
}

function renderRouteResults(r) {
  const box = $("#route-results");
  if (!r.reachable) {
    const name = esc(r.target.name);
    const deg = r.target.degree;
    const why = deg === 0
      ? `${name} has no connections at all, so nobody in the network can make the introduction.`
      : `${name} has ${deg} connection${deg === 1 ? "" : "s"}, but none of them lead back to anyone reachable from ${esc(r.source.name)}.`;
    box.innerHTML = `<div class="banner warn">${esc(r.message)}</div>
      <p class="section-note">${why} BFS, Dijkstra, Yen and DFS all agree: there is no route.</p>`;
    return;
  }
  const same = r.same_route;
  let html = `<div class="banner ok">${esc(r.message)}</div>`;
  html += routeCard(r.shortest, { key: "bfs", cls: "bfs", title: same ? "Shortest and strongest" : "Shortest route",
                                  subtitle: "BFS · fewest introductions" });
  if (!same) {
    html += routeCard(r.strongest, { key: "dij", cls: "dij", title: "Strongest route",
                                     subtitle: "Dijkstra · lowest total cost (11 − strength)" });
  }
  html += `<h3>Top ${r.alternatives.length} route${r.alternatives.length === 1 ? "" : "s"} <small>Yen's K-shortest-paths, cheapest first</small></h3>
    <ol class="alt-list">${r.alternatives.map((a, i) => `<li>${routeCard(a, {
      key: `alt-${i}`, cls: "alt", title: `<span class="alt-num">#${i + 1}</span>`, subtitle: "click to show on the graph" })}</li>`).join("")}
    </ol>`;
  const dfs = r.dfs;
  html += `<details class="dfs">
      <summary>DFS: ${dfs.found}${dfs.truncated ? "+" : ""} route${dfs.found === 1 ? "" : "s"} within ${dfs.max_hops} hop${dfs.max_hops === 1 ? "" : "s"}</summary>
      <p class="section-note">Every simple route up to the hop limit, found by depth-first search and ranked by merge sort.${dfs.truncated ? ` Stopped at the cap of ${dfs.max_routes}.` : ""}</p>
      <ol class="dfs-list">${dfs.routes.map((d, i) => `<li>${routeCard(d, {
        key: `dfs-${i}`, cls: "alt", title: `<span class="alt-num">${i + 1}.</span>`, subtitle: "" })}</li>`).join("")}
      </ol>
    </details>`;
  html += `<h3>Algorithm timings <small>measured on the server for this request</small></h3>${timingsHtml(r.timings_ms)}`;
  box.innerHTML = html;

  box.querySelectorAll(".route-card").forEach((el) => {
    el.addEventListener("click", () => applyFocus(el.dataset.focus));
  });
}

function routeForFocus(focus) {
  const r = state.routes;
  if (focus.startsWith("alt-")) return r.alternatives[Number(focus.slice(4))];
  if (focus.startsWith("dfs-")) return r.dfs.routes[Number(focus.slice(4))];
  return null;
}

function applyFocus(focus) {
  const r = state.routes;
  if (!r || !r.reachable) { highlight([]); return; }
  currentFocus = focus;
  if (focus === "bfs" && r.same_route) focus = "both";
  let items;
  if (focus === "both") items = [{ route: r.shortest, cls: "bfs" }, { route: r.strongest, cls: "dij" }];
  else if (focus === "bfs") items = [{ route: r.shortest, cls: "bfs" }];
  else if (focus === "dij") items = [{ route: r.strongest, cls: "dij" }];
  else items = [{ route: routeForFocus(focus), cls: "alt" }];
  highlight(items);
  document.querySelectorAll("#route-results .route-card").forEach((el) => {
    const f = el.dataset.focus;
    el.classList.toggle("active", f === focus || (focus === "both" && (f === "bfs" || f === "dij")));
  });
}

async function runRoutes({ focus = "both" } = {}) {
  if (!state.source) { toast("Pick who to start from first."); return; }
  if (!state.target) {
    const typed = targetPicker.text();
    if (typed) {
      const p = await findPersonByName(typed).catch(() => null);
      if (p) setTarget(p);
    }
    if (!state.target) { toast("Pick the person you want to reach."); return; }
  }
  const k = clampInput($("#opt-k"), 1, 10);
  const hops = clampInput($("#opt-hops"), 1, 6);
  const btn = $("#find-btn");
  btn.disabled = true;
  try {
    const r = await api(`/api/routes?source=${state.source.id}&target=${state.target.id}&k=${k}&max_hops=${hops}&max_routes=50`);
    state.routes = r;
    renderRouteResults(r);
    markEndpoints();
    applyFocus(focus);
  } catch (err) {
    toast(`Route search failed: ${err.message}`);
  } finally {
    btn.disabled = false;
  }
}

/* ---------------------------------------------------------------- search */
async function runSearch() {
  const q = $("#search-input").value.trim();
  if (!q) { toast("Type a job title or company."); return; }
  if (!state.source) { toast("Pick who to start from first."); return; }
  try {
    const s = await api(`/api/search?source=${state.source.id}&q=${encodeURIComponent(q)}`);
    renderSearch(s);
  } catch (err) {
    toast(`Search failed: ${err.message}`);
  }
}

function renderSearch(s) {
  const box = $("#search-results");
  state.searchMatchIds = s.results.map((m) => m.person.id);
  highlightMatches(state.searchMatchIds);
  if (!s.total) {
    box.innerHTML = `<div class="banner warn">Nobody matches “${esc(s.query)}”.</div>`;
    return;
  }
  box.innerHTML = `
    <p class="section-note"><strong>${s.total}</strong> match${s.total === 1 ? "" : "es"}, <strong>${s.reachable}</strong> reachable from ${esc(s.source.name)}.
      Ranked by route cost, then hops, then name (merge sort). Click one to see the routes.</p>
    <ol class="rank-list">${s.results.map((m) => `
      <li><button type="button" class="rank-item ${m.reachable ? "" : "unreachable"}" data-id="${m.person.id}">
        <span class="rank">${m.rank}</span>
        <span class="who"><strong>${esc(m.person.name)}</strong><small>${esc(role(m.person))}</small></span>
        <span class="score">${m.reachable
          ? `cost <strong>${m.cost}</strong><br><small>${m.hops} hop${m.hops === 1 ? "" : "s"} min</small>`
          : `<span class="badge">No available path</span>`}</span>
      </button></li>`).join("")}
    </ol>
    <h3>Algorithm timings <small>measured on the server for this request</small></h3>${timingsHtml(s.timings_ms)}`;
  const byId = new Map(s.results.map((m) => [m.person.id, m.person]));
  box.querySelectorAll(".rank-item").forEach((el) => {
    el.addEventListener("click", () => {
      setTarget(byId.get(Number(el.dataset.id)));
      switchTab("route");
      runRoutes({ focus: "dij" });
    });
  });
}

/* ------------------------------------------------------------- demo cases */
async function ensureSource(name) {
  if (state.source && state.source.name === name) return;
  const p = await findPersonByName(name);
  if (p) await setSource(p, { rerun: false });
}

async function runDemoCase(n) {
  try {
    hideProfile();
    await ensureSource("You");
    if (n === 1 || n === 2) {
      const tim = await findPersonByName("Tim Park");
      setTarget(tim);
      switchTab("route");
      await runRoutes({ focus: n === 1 ? "bfs" : "both" });
      if (n === 2) {
        const alts = document.querySelector("#route-results h3");
        if (alts) alts.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    } else {
      switchTab("search");
      $("#search-input").value = "AI Engineer";
      await runSearch();
      const noPath = document.querySelector("#search-results .rank-item.unreachable");
      if (noPath) noPath.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  } catch (err) {
    toast(`Demo case failed: ${err.message}`);
  }
}

/* ------------------------------------------------------------------ init */
async function init() {
  sourcePicker = createPicker($("#source-input"), $("#source-list"), {
    onSelect: (p) => setSource(p),
    restore: () => state.source,          // the start profile can never be blank
  });
  targetPicker = createPicker($("#target-input"), $("#target-list"), {
    onSelect: (p) => setTarget(p),
    onType: () => {                       // typed over the old choice: forget it
      if (state.target) { state.target = null; markEndpoints(); }
    },
    onEnter: () => runRoutes(),
  });

  $("#find-btn").addEventListener("click", () => runRoutes());
  $("#search-form").addEventListener("submit", (e) => { e.preventDefault(); runSearch(); });
  $("#tab-route").addEventListener("click", () => switchTab("route"));
  $("#tab-search").addEventListener("click", () => switchTab("search"));
  $("#reset-view").addEventListener("click", () => {
    hideProfile();
    if (state.routes && !$("#panel-route").hidden) applyFocus("both");
    else highlight([]);
    if (cy) cy.fit(undefined, 30);
  });
  document.querySelectorAll(".demo-btn").forEach((b) =>
    b.addEventListener("click", () => runDemoCase(Number(b.dataset.case))));

  try {
    const first = await api("/api/graph");
    const defaultId = first.stats.default_source_id || (first.nodes[0] && first.nodes[0].id);
    const me = first.nodes.find((n) => n.id === defaultId);
    if (me) await setSource(me, { rerun: false });
    else renderStats(first.stats);
  } catch (err) {
    toast(`Could not reach the server: ${err.message}`);
  }
}

init();
