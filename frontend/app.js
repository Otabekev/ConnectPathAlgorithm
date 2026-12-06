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
const personalMode = location.pathname === "/personal";
const categories = personalMode ? personalCategories : demoCategories;

const state = {
  source: null,        // {id, name, ...}
  target: null,
  routes: null,        // last /api/routes response
  searchMatchIds: null,// people in the last search result (highlighted in search mode)
};

let cy = null;         // Cytoscape instance (null if the library did not load)

/* ------------------------------------------------------------------ utils */
function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(path, options) {
  const res = await fetch(personalMode ? `/personal${path}` : path, options);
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
  if (!p.title && !p.company) return personalMode ? "No company or position supplied" : "Your profile";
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
        <span>${esc(p.name)}</span><small>${esc(role(p))}${personalMode ? ` · #${p.id}` : ""}</small>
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
    set(person) {
      selected = person;
      input.value = person ? person.name : "";
      requestNo++;
      clearTimeout(timer);
      close();
    },
    text: () => input.value.trim(),
  };
}

function markEndpoints() {
  if (!cy) return;
  cy.nodes().removeClass("src dst");
  const source = state.source?.id ?? graphData?.source_id;
  if (source != null) cy.getElementById(String(source)).addClass("src");
  if (state.target) cy.getElementById(String(state.target.id)).addClass("dst");
  scheduleLabels();
}

function renderStats(stats, forks = 0) {
  $("#stats").innerHTML = `
    <li><b>${stats.people}</b> people</li>
    <li><b>${stats.connections}</b> connections</li>
    <li><b>${stats.companies}</b> companies</li>
    ${personalMode ? `<li><b>${stats.direct}</b> direct</li>
      <li><b>${stats.direct + stats.indirect}</b> reachable</li>
      <li><b>${forks}</b> approved contributors</li>
      <li><b>${stats.components}</b> components</li>` : ""}`;
}

/* ---------------------------------------------------------- profile card */
async function showProfile(id, { expandFork = false } = {}) {
  expandedNeighborhood = false;
  selected = id;
  if (expandFork && hubMap?.forkHubs.has(id) && hubMap.hubSet.has(id)) setHubExpanded(id, true);
  else inspectNode(id);
  try {
    const p = await api(`/api/people/${id}`);
    if (selected !== id) return;
    const node = graphData?.nodes.find((n) => n.id === id);
    const dates = [...(datesById.get(id) ?? [])];
    const url = profilesById.get(id)?.profile_url;
    const link = /^https?:\/\//i.test(url || "") ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${/^https?:\/\/([\w-]+\.)?linkedin\.com\//i.test(url) ? "LinkedIn profile" : "Profile link"}</a>` : "";
    const top = p.connections.slice(0, 6);   // the API already lists strongest first
    const card = $("#profile-card");
    card.innerHTML = `
      <button type="button" class="close" aria-label="Close">&times;</button>
      <h3>${esc(p.name)}</h3>
      <dl class="profile-fields">
        <dt>Position</dt><dd>${esc(p.title || "Unknown")}</dd>
        <dt>Company</dt><dd>${esc(p.company || "Unknown")}</dd>
        <dt>Category (inferred)</dt><dd>${categories[categoryOf(p.title)][0]}</dd>
        <dt>From start</dt><dd>${node?.hops == null ? "Unreachable or no start selected" : node.hops === 0 ? "Starting person" : "Degree " + node.hops}</dd>
        <dt>Known connections</dt><dd>${p.degree}</dd>
        ${dates.length ? `<dt>Connected to owner</dt><dd>${esc(dates.join(", "))}</dd>` : ""}
        ${link ? `<dt>Link</dt><dd>${link}</dd>` : ""}
      </dl>
      ${top.length ? `<ul class="conn-list">${top.map((c) => `
        <li><span>${esc(c.person.name)}</span>${personalMode ? "" : `<span class="strength">strength ${c.strength}</span>`}</li>`).join("")}
      </ul>` : `<p class="hint">No connections: nobody can introduce you to this person.</p>`}
      <div class="actions">
        <button type="button" class="primary" data-act="target">Route to here</button>
        <button type="button" class="secondary" data-act="source">Start from here</button>
        ${hubMap?.hubSet.has(id) ? '<button type="button" class="secondary" data-act="hub"></button>' : ""}
        ${personalMode && p.degree && !hubMap?.hubSet.has(id) ? '<button type="button" class="secondary" data-act="expand" aria-pressed="false">Expand neighborhood</button>' : ""}
      </div>`;
    card.hidden = false;
    const hubButton = card.querySelector('[data-act="hub"]');
    if (hubButton) {
      configureHubButton(hubButton, id);
      refreshHubButtons();
    }
    if (personalMode) showMembership(id, card).catch((error) => toast(error.message));
    card.querySelector(".close").onclick = hideProfile;
    card.querySelector('[data-act="target"]').onclick = () => { hideProfile(); setTarget(p); switchTab("route"); runRoutes(); };
    card.querySelector('[data-act="source"]').onclick = () => { hideProfile(); setSource(p); };
    const expand = card.querySelector('[data-act="expand"]');
    if (expand) expand.onclick = () => {
      expandedNeighborhood = !expandedNeighborhood;
      expand.setAttribute("aria-pressed", String(expandedNeighborhood));
      expand.textContent = expandedNeighborhood ? "Show direct connections" : "Expand neighborhood";
      inspectNode(id);
    };
  } catch (err) {
    toast(`Could not load profile: ${err.message}`);
  }
}

function hideProfile() {
  $("#profile-card").hidden = true;
  $("#graph-tooltip").hidden = true;
  if (selected !== null) {
    selected = null;
    expandedNeighborhood = false;
    clearGraphEmphasis();
    applyOverview();
    scheduleLabels();
  }
}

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
      const edge = route.edges[i];
      parts.push(personalMode ? '<span aria-hidden="true">&rarr;</span>' :
        `<span class="edge" title="Relationship strength">${edge.strength}</span>`);
    }
  });
  return `<span class="chain">${parts.join("")}</span>`;
}

function metricsHtml(route) {
  const avg = route.average_strength === null ? "–" : route.average_strength.toFixed(1);
  return `<span class="metrics">
      <span class="m"><span class="m-label">Hops</span><span class="m-val">${route.hops}</span></span>
      ${personalMode ? "" : `<span class="m"><span class="m-label">Cost</span><span class="m-val">${route.cost}</span></span>
      <span class="m"><span class="m-label">Avg strength</span><span class="m-val">${avg}</span></span>`}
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
      <p class="section-note">${why}</p>`;
    return;
  }
  const same = r.same_route;
  let html = `<div class="banner ok">${esc(r.message)}</div>`;
  html += routeCard(r.shortest, { key: "bfs", cls: "bfs", title: same ? "Shortest and strongest" : "Shortest route",
                                  subtitle: "BFS · fewest introductions" });
  if (!personalMode && !same) {
    html += routeCard(r.strongest, { key: "dij", cls: "dij", title: "Strongest route",
                                     subtitle: "Dijkstra · lowest total cost (11 − strength)" });
  }
  if (!personalMode || r.alternatives.length) html += `<h3>${personalMode ? "Other routes" : "Top " + r.alternatives.length + " routes"} <small>${personalMode ? "DFS results ranked by hops" : "Yen's K-shortest-paths, cheapest first"}</small></h3>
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
  if (!r || !r.reachable) {
    highlight([]);
    return;
  }
  if (personalMode && (focus === 'both' || focus === 'dij')) focus = 'bfs';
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

let analysisRevision = 0;

async function runRoutes({ focus = "both" } = {}) {
  const revision = analysisRevision;
  if (!state.source) { toast("Pick who to start from first."); return; }
  if (!state.target) {
    const typed = targetPicker.text();
    if (typed) {
      const p = await findPersonByName(typed).catch(() => null);
      if (revision !== analysisRevision) return;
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
    if (revision !== analysisRevision) return;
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
  const revision = analysisRevision;
  const q = $("#search-input").value.trim();
  if (!q) { toast("Type a job title or company."); return; }
  if (!state.source) { toast("Pick who to start from first."); return; }
  try {
    const s = await api(`/api/search?source=${state.source.id}&q=${encodeURIComponent(q)}`);
    if (revision === analysisRevision) renderSearch(s);
  } catch (err) {
    toast(`Search failed: ${err.message}`);
  }
}

function renderSearch(s) {
  const box = $("#search-results");
  state.searchResults = s.results;
  state.searchMatchIds = s.results.map((m) => m.person.id);
  highlightMatches(state.searchMatchIds);
  if (!s.total) {
    box.innerHTML = `<div class="banner warn">Nobody matches “${esc(s.query)}”.</div>`;
    return;
  }
  box.innerHTML = `
    <p class="section-note"><strong>${s.total}</strong> match${s.total === 1 ? "" : "es"}, <strong>${s.reachable}</strong> reachable from ${esc(s.source.name)}.
      Ranked by ${personalMode ? "match quality, then hops and name" : "route cost, then hops, then name"} (merge sort). Click one to see the routes.</p>
    <ol class="rank-list">${s.results.map((m) => `
      <li><button type="button" class="rank-item ${m.reachable ? "" : "unreachable"}" data-id="${m.person.id}">
        <span class="rank">${m.rank}</span>
        <span class="who"><strong>${esc(m.person.name)}</strong><small>${esc(role(m.person))}</small></span>
        <span class="score">${m.reachable
          ? `${personalMode ? "" : `cost <strong>${m.cost}</strong><br>`}<small>${m.hops} hop${m.hops === 1 ? "" : "s"} min</small>`
          : `<span class="badge">No available path</span>`}</span>
      </button></li>`).join("")}
    </ol>
    ${personalMode ? "" : `<h3>Algorithm timings <small>measured on the server for this request</small></h3>${timingsHtml(s.timings_ms)}`}`;
  const byId = new Map(s.results.map((m) => [m.person.id, m.person]));
  box.querySelectorAll(".rank-item").forEach((el) => {
    el.addEventListener("click", () => {
      setTarget(byId.get(Number(el.dataset.id)));
      if (cy) focusNode(cy.getElementById(el.dataset.id));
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
  setupGraphControls();
  document.querySelectorAll(".demo-btn").forEach((b) =>
    b.addEventListener("click", () => runDemoCase(Number(b.dataset.case))));

  try {
    const first = await api("/api/graph");
    const defaultId = first.stats.default_source_id ?? (personalMode ? null : first.nodes[0]?.id);
    const me = first.nodes.find((n) => n.id === defaultId);
    if (me) await setSource(me, { rerun: false });
    else if (personalMode) await loadGraph(null, first);
    else renderStats(first.stats);
  } catch (err) {
    toast(`Could not reach the server: ${err.message}`);
  }
}

if (personalMode) {
  document.body.classList.add("personal-mode");
  $(".demo-strip").hidden = true;
  $("#network-mode").href = "/";
  $("#network-mode").textContent = "Demo network";
  $("#graph-layout").closest("label").remove();
  $("#full-graph-control").hidden = false;
  $("#legacy-recovery-control").hidden = false;
  $("#hub-legend").hidden = false;
  $(".demo-legend").hidden = true;

}
const networkReady = init();
