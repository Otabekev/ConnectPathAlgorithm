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

/* ------------------------------------------------------------------ graph */
const CY_STYLE = [
  { selector: "node", style: {
      "background-color": "#ffffff",
      "border-width": 2, "border-color": "#64748b",
      "width": "mapData(degree, 0, 15, 20, 38)", "height": "mapData(degree, 0, 15, 20, 38)",
      "label": "data(label)", "font-size": 12, "color": "#0f172a",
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
  /* Large networks: a map of the network grouped by company. The map scales
     with the zoom like any map; only the few labelled things are resized each
     frame to stay readable (scaleLabels). Unlabelled people carry no text at
     all, so a frame never measures 500 hidden names. */
  /* Every map colour is opaque: blending ~1,500 see-through lines and 500
     outlined dots on every frame was most of the cost of moving the map. */
  { selector: "node.big", style: { "label": "", "width": 52, "height": 52, "border-width": 0,
      "background-color": "#aab5c3", "transition-property": "none" } },
  { selector: "node.big.unreachable", style: { "border-width": 3, "border-style": "dashed",
      "border-color": "#475569", "background-color": "#ffffff" } },
  { selector: "edge.big", style: { "line-color": "#d3d9e1", "opacity": 1, "width": 3,
      "curve-style": "haystack", "haystack-radius": 0, "transition-property": "none" } },
  { selector: "edge.big.inter", style: { "line-color": "#e5e8ed" } },
  { selector: "node.big.faded", style: { "background-color": "#dde2e8", "opacity": 1 } },
  { selector: "edge.big.faded", style: { "line-color": "#f2f4f7", "opacity": 1 } },
  /* Level of detail, as on a map: zoomed out, the connections inside a
     company are an unreadable blur, so they are not drawn (half the work of
     every frame); they appear once you zoom in. A route is always drawn. */
  { selector: "edge.big.lod", style: { "display": "none" } },
  { selector: "edge.big.lod.route", style: { "display": "element" } },
  { selector: "node.big.on-route, node.big.match, node.big.src, node.big.dst", style: {
      "label": "data(label)", "text-opacity": 1, "text-background-opacity": 0.92, "opacity": 1, "z-index": 30,
      "border-color": "#0f172a", "background-color": "#ffffff", "font-weight": 700 } },
  { selector: "node.big.src", style: { "background-color": "#0f172a" } },
  { selector: "node.big.dst", style: { "background-color": "#facc15" } },
  { selector: "edge.big.route", style: { "opacity": 1, "curve-style": "straight" } },
  { selector: "edge.big.bfs", style: { "line-color": "#1d4ed8" } },
  { selector: "edge.big.dij", style: { "line-color": "#c2410c" } },
  { selector: "edge.big.alt", style: { "line-color": "#7e22ce" } },
  { selector: "node.big.faded", style: { "label": "", "border-width": 0, "background-color": "#dde2e8" } },
  /* Company names are page text floating over the map (see placeMapLabels);
     these invisible anchors only mark where each name goes. */
  { selector: "node.company", style: { "label": "", "width": 1, "height": 1, "border-width": 0,
      "background-opacity": 0, "events": "no", "transition-property": "none" } },
];

/* Keep the labelled people, route lines and company names the same size on
   screen whatever the zoom (k = model units per screen pixel). Only a few
   dozen elements, so it runs on every animation frame while zooming. */
let scaleFrame = 0;
function scaleLabels() {
  if (!isBig()) return;
  const k = 1 / cy.zoom();
  cy.batch(() => {
    cy.nodes(".on-route, .match, .src, .dst").not(".faded").style({
      "width": 15 * k, "height": 15 * k, "border-width": 2.5 * k, "font-size": 13 * k,
      "text-margin-y": 3 * k, "text-background-padding": 2 * k,
    });
    cy.nodes(".src, .dst").not(".faded").style({ "width": 21 * k, "height": 21 * k });
    cy.edges(".route").style({ "width": 4.5 * k, "font-size": 12 * k,
                               "text-background-padding": 2 * k, "text-border-width": k });
    cy.edges(".bfs").style({ "line-dash-pattern": [8 * k, 5 * k] });
    cy.nodes(".hover").style({ "font-size": 14 * k });
  });
}
/* One update per animation frame while the map moves: keep labels readable
   (only when the zoom changed) and carry the company names along. */
let scaledAt = 0;
function scheduleScale() {
  if (scaleFrame) return;
  scaleFrame = requestAnimationFrame(() => {
    scaleFrame = 0;
    if (cy.zoom() !== scaledAt) { scaledAt = cy.zoom(); scaleLabels(); levelOfDetail(); }
    placeMapLabels();
  });
}

const DETAIL_ZOOM = 0.3;      // closer than this, show the connections inside companies
let detailShown = null;
function levelOfDetail() {
  if (!isBig()) return;
  const show = cy.zoom() >= DETAIL_ZOOM;
  if (show === detailShown) return;
  detailShown = show;
  cy.batch(() => {
    if (show) cy.edges(".intra").removeClass("lod");
    else cy.edges(".intra").addClass("lod");
  });
}

/* Company names: ordinary page text over the map. Moving 18 bits of page
   text costs the browser almost nothing; drawing them into the graph on every
   frame was about a third of each frame. */
let mapLabels = [];
const LABEL_SHIFT = {
  right: "translate(6px, -50%)", left: "translate(calc(-100% - 6px), -50%)",
  top: "translate(-50%, calc(-100% - 4px))", bottom: "translate(-50%, 4px)",
  center: "translate(-50%, -50%)",
};
function buildMapLabels(labels) {
  const layer = $("#map-labels");
  layer.replaceChildren();
  mapLabels = labels.map((l, i) => {
    const el = document.createElement("span");
    el.className = "map-label";
    el.textContent = l.name;
    layer.appendChild(el);
    return { id: `company-${i}`, el, shift: LABEL_SHIFT[l.side] };
  });
  layer.hidden = labels.length === 0;
}
function placeMapLabels() {
  if (!mapLabels.length) return;
  const g = $("#graph"), layer = $("#map-labels");
  layer.style.left = `${g.offsetLeft}px`;
  layer.style.top = `${g.offsetTop}px`;
  layer.style.width = `${g.offsetWidth}px`;
  layer.style.height = `${g.offsetHeight}px`;
  layer.classList.toggle("dim", state.view !== "overview");
  for (const m of mapLabels) {
    const p = cy.getElementById(m.id).renderedPosition();
    m.el.style.transform = `translate(${p.x}px, ${p.y}px) ${m.shift}`;
  }
}

/* -------------------------------------------------------- network map */
/* What the large-network map is currently showing; used to redraw after a
   resize. Nothing here computes a route or an order: it only frames and
   labels what the API returned. */
const CAPTIONS = {
  rings: "Rings = BFS distance from the start profile · thicker line = stronger relationship · hover or click a person for details · all profiles are fictional",
  overview: "Each cluster is a company · lines are connections · hover a dot for a name, click it for details · all profiles are fictional",
  routes: "The route across the network map: each line is one introduction · everyone else is faded · scroll to zoom, “Reset view” shows the whole map",
  matches: "The matches on the network map · everyone else is faded · click a person for details",
  nopath: "No route: the target is not connected to the start’s part of the network",
};

function isBig() { return !!cy && cy.nodes(".big").length > 0; }

function setCaption(type) {
  state.view = type;
  requestAnimationFrame(placeMapLabels);
  const caption = CAPTIONS[type === "overview" && !isBig() ? "rings" : type];
  $(".graph-caption").textContent = personalMode
    ? caption.replace(" · all profiles are fictional", " · personal network")
    : caption;
}

let basePos = {};             // each person's place on the map
let moved = [];               // people nudged aside so their names stay readable

function restorePositions() {
  if (!moved.length) return;
  cy.batch(() => { for (const id of moved) cy.getElementById(id).position(basePos[id]); });
  moved = [];
}

/* Labelled people that end up on top of each other (colleagues in the same
   company disc) are nudged apart vertically until their name boxes, about
   170 x 34 screen pixels each, no longer overlap. Everyone else stays put. */
function declutter(nodes) {
  const list = nodes.toArray();
  if (list.length < 2) return;
  const k = 1 / cy.zoom();
  const boxW = 170 * k, boxH = 34 * k;
  const pos = list.map((n) => ({ ...n.position() }));
  for (let iter = 0; iter < 80; iter++) {
    let clash = false;
    for (let i = 0; i < pos.length; i++) {
      for (let j = i + 1; j < pos.length; j++) {
        const dx = pos[j].x - pos[i].x, dy = pos[j].y - pos[i].y;
        if (Math.abs(dx) >= boxW || Math.abs(dy) >= boxH) continue;
        clash = true;
        const push = (boxH - Math.abs(dy)) / 2 + 0.5 * k;
        const dir = dy > 0 || (dy === 0 && j % 2) ? 1 : -1;
        pos[i].y -= dir * push;
        pos[j].y += dir * push;
      }
    }
    if (!clash) break;
  }
  cy.batch(() => list.forEach((n, i) => {
    const p = pos[i], b = n.position();
    if (p.x !== b.x || p.y !== b.y) { n.position(p); moved.push(n.id()); }
  }));
}

/* Frame some people (plus padding), keep their names readable and apart. */
function frame(eles, type) {
  restorePositions();
  cy.fit(eles, 60);
  scaleLabels();
  declutter(eles);
  cy.fit(eles, 60);
  scaleLabels();
  levelOfDetail();
  setCaption(type);
}

function showOverview() {
  if (!cy) return;
  restorePositions();
  cy.fit(undefined, 20);
  scaleLabels();
  levelOfDetail();
  setCaption("overview");
}

function refreshView() {
  if (!cy) return;
  if (!isBig()) { cy.fit(undefined, 30); return; }
  const v = state.view || "overview";
  if (v === "routes") frame(cy.nodes(".on-route, .src, .dst"), v);
  else if (v === "matches") frame(cy.nodes(".match, .src"), v);
  else if (v === "nopath") frame(cy.nodes(".src, .dst"), v);
  else showOverview();
}

const BIG_NETWORK = 60;       // above this, draw the company map

/* Points along a spiral, each `step` apart from the previous one, so people
   next to each other in the list (teammates) sit side by side. */
function spiral(count, step) {
  const pts = [];
  const b = step / (2 * Math.PI);           // the arms are `step` apart
  let theta = Math.PI;
  for (let i = 0; i < count; i++) {
    const r = b * theta;
    pts.push({ x: r * Math.cos(theta), y: r * Math.sin(theta) });
    theta += step / Math.max(r, step / 2);
  }
  return pts;
}

/* The map of a large network: every company is a disc of its people (in id
   order, so teams stay together), the discs sit on a ring, and anyone with
   no company (the start profile "You") sits in the middle. */
function companyMap(nodes) {
  const step = 95;            // space between neighbours inside a company
  const groups = new Map();
  const middle = [];
  for (const n of nodes) {
    if (!n.company) { middle.push(n); continue; }
    if (!groups.has(n.company)) groups.set(n.company, []);
    groups.get(n.company).push(n);
  }
  const discs = [];
  for (const [name, members] of groups) {
    const pts = spiral(members.length, step);
    let radius = step;
    for (const p of pts) radius = Math.max(radius, Math.hypot(p.x, p.y) + step * 0.6);
    discs.push({ name, members, pts, radius });
  }
  /* Two staggered rings: every second company sits on an inner ring, the
     others on an outer ring, all at equal angles. Neighbours then share the
     circle instead of queueing round one long ring, so the whole map is much
     smaller and everything shows bigger on screen. Each ring is pulled in as
     close as it can come without any two discs (or You) touching. */
  const gap = 90;             // the least space between two companies
  const n = discs.length;
  const angleOf = (i) => -Math.PI / 2 + (2 * Math.PI * i) / n;
  const place = (rIn, rOut, i) => {
    const R = i % 2 ? rIn : rOut, a = angleOf(i);
    return { x: R * Math.cos(a), y: R * Math.sin(a) };
  };
  const clear = (rIn, rOut) => {
    for (let i = 0; i < n; i++) {
      const p = place(rIn, rOut, i);
      if (Math.hypot(p.x, p.y) < discs[i].radius + gap + 40) return false;      // keep You visible
      for (const j of [i + 1, i + 2]) {                                         // neighbours on both rings
        if (n < 3 || j - i >= n) continue;
        const k = j % n, q = place(rIn, rOut, k);
        if (Math.hypot(p.x - q.x, p.y - q.y) < discs[i].radius + discs[k].radius + gap) return false;
      }
      if (i === n - 1 && n > 2) {                                               // the ring closes
        for (const k of [0, 1]) {
          const q = place(rIn, rOut, k);
          if (Math.hypot(p.x - q.x, p.y - q.y) < discs[i].radius + discs[k].radius + gap) return false;
        }
      }
    }
    return true;
  };
  let rIn = 200;
  while (rIn < 20000 && !clear(rIn, Math.max(rIn, 1))) {
    // grow the inner ring until inner discs clear each other and You
    let innerOk = true;
    for (let i = 1; i < n; i += 2) {
      const p = place(rIn, rIn, i);
      if (Math.hypot(p.x, p.y) < discs[i].radius + gap + 40) innerOk = false;
      const k = (i + 2) % n;
      if (n > 3 && k % 2 === 1) {
        const q = place(rIn, rIn, k);
        if (Math.hypot(p.x - q.x, p.y - q.y) < discs[i].radius + discs[k].radius + gap) innerOk = false;
      }
    }
    if (innerOk) break;
    rIn += 10;
  }
  let rOut = rIn;
  while (rOut < 30000 && !clear(rIn, rOut)) rOut += 10;

  const positions = {}, labels = [];
  discs.forEach((d, i) => {
    const a = angleOf(i);
    const { x: x0, y: y0 } = place(rIn, rOut, i);
    d.members.forEach((m, j) => { positions[m.id] = { x: x0 + d.pts[j].x, y: y0 + d.pts[j].y }; });
    // outer discs: the name goes outside, away from the centre; inner discs
    // have no free side, so their name sits on the disc itself (with a white
    // halo) and can only ever cover its own people
    if (i % 2) {
      labels.push({ name: d.name, side: "center", x: x0, y: y0 });
    } else {
      const ux = Math.cos(a), uy = Math.sin(a);
      const side = ux > 0.15 ? "right" : ux < -0.15 ? "left" : uy < 0 ? "top" : "bottom";
      labels.push({ name: d.name, side, x: x0 + ux * (d.radius + 14), y: y0 + uy * (d.radius + 14) });
    }
  });
  const centre = spiral(middle.length, step);
  middle.forEach((n, i) => { positions[n.id] = i === 0 ? { x: 0, y: 0 } : centre[i]; });
  return { positions, labels };
}

function edgeId(a, b) { return a < b ? `e${a}-${b}` : `e${b}-${a}`; }

function ringOf(node, maxHops) {
  // Cytoscape's concentric layout puts HIGHER values nearer the middle.
  return node.hops === null ? 0 : maxHops + 1 - node.hops;
}

async function loadGraph(sourceId) {
  const data = await api(sourceId == null ? "/api/graph" : `/api/graph?source=${sourceId}`);
  renderStats(data.stats);
  state.graphSourceId = sourceId;
  if (typeof cytoscape === "undefined") {
    $("#graph-fallback").hidden = false;
    return data;
  }
  $("#graph-empty").hidden = data.nodes.length > 0;
  let maxHops = 0;
  for (const n of data.nodes) if (n.hops !== null && n.hops > maxHops) maxHops = n.hops;

  const big = data.nodes.length > BIG_NETWORK;
  const companyOf = {};
  for (const n of data.nodes) companyOf[n.id] = n.company;
  const elements = [];
  for (const n of data.nodes) {
    elements.push({ group: "nodes", data: { ...n, id: String(n.id), label: n.name, ring: ringOf(n, maxHops) },
                    classes: `${n.hops === null ? "unreachable" : ""} ${big ? "big" : ""}` });
  }
  for (const e of data.edges) {
    elements.push({ group: "edges", data: { id: edgeId(e.source, e.target),
      source: String(e.source), target: String(e.target), strength: e.strength, cost: e.cost },
      // "inter": a connection between two companies, drawn lighter on the map
      classes: big ? `big ${companyOf[e.source] === companyOf[e.target] ? "intra" : "inter"}` : "" });
  }

  if (!cy) {
    cy = cytoscape({
      container: $("#graph"), elements, style: CY_STYLE,
      minZoom: 0.05, maxZoom: 2.5,
      pixelRatio: big ? 1 : "auto",   // the 500-person map: a quarter fewer pixels per frame
    });
    cy.on("tap", "node", (evt) => {
      if (!evt.target.hasClass("company")) showProfile(Number(evt.target.id()));
    });
    cy.on("viewport", scheduleScale);
    // Whole-network view of a large network: show a hovered name at a readable size.
    cy.on("mouseover", "node.big", (evt) => {
      const n = evt.target;
      if (n.hasClass("company")) return;
      n.addClass("hover").style({ "label": n.data("label"), "font-size": 14 / cy.zoom(),
        "text-opacity": 1, "text-background-opacity": 0.92, "z-index": 40 });
    });
    cy.on("mouseout", "node.big", (evt) => {
      evt.target.removeClass("hover").removeStyle("label font-size text-opacity text-background-opacity z-index");
    });
    cy.on("tap", (evt) => { if (evt.target === cy) hideProfile(); });
    // When the panel changes size (window resize, layout settling), redraw
    // the current view so it fits again.
    let fitTimer = null;
    new ResizeObserver(() => {
      clearTimeout(fitTimer);
      fitTimer = setTimeout(() => { cy.resize(); refreshView(); }, 60);
    }).observe($("#graph"));
  } else {
    cy.elements().remove();
    cy.add(elements);
  }
  cy.resize();                       // measure the container before laying out
  if (big) {
    const map = companyMap(data.nodes);
    basePos = map.positions;
    moved = [];
    cy.batch(() => {
      cy.nodes().forEach((n) => { n.position(map.positions[n.id()]); });
      map.labels.forEach((l, i) => cy.add({ group: "nodes", classes: "company",
        data: { id: `company-${i}`, name: l.name }, position: { x: l.x, y: l.y } }));
    });
    buildMapLabels(map.labels);
    detailShown = null;
    showOverview();
    markEndpoints();
    placeMapLabels();
    return data;
  }
  buildMapLabels([]);
  cy.layout({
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
  setCaption("overview");
  markEndpoints();
  return data;
}

function markEndpoints() {
  if (!cy) return;
  cy.nodes().removeClass("src dst");
  if (state.source) cy.getElementById(String(state.source.id)).addClass("src");
  if (state.target) cy.getElementById(String(state.target.id)).addClass("dst");
}

function resetLabels() {
  cy.nodes(":not(.company)").forEach((n) => { n.data("label", n.data("name")); });
}

/* Number a route's stops on the graph in the order of the introductions:
   "You (start)", "1. Ali Hassan", "Tim Park (target)". With two routes shown,
   a person on both keeps the number from the first one. */
function numberStops(ids) {
  const last = ids.length - 1;
  ids.forEach((id, j) => {
    const n = cy.getElementById(String(id));
    const name = n.data("name");
    if (j === 0) n.data("label", last === 0 ? name : `${name} (start)`);
    else if (j === last) n.data("label", `${name} (target)`);
    else if (n.data("label") === name) n.data("label", `${j}. ${name}`);
  });
}

/* Highlight a list of {route, cls}; everything else fades. Empty = clear. */
function highlight(items) {
  if (!cy) return;
  cy.batch(() => {
    cy.elements().removeStyle();
    cy.elements().removeClass("faded route bfs dij alt on-route match lab-up");
    resetLabels();
    if (!items.length) return;
    cy.elements().addClass("faded");
    for (const { route, cls } of items) {
      const ids = route.people.map((p) => p.id);
      numberStops(ids);
      for (const id of ids) cy.getElementById(String(id)).removeClass("faded").addClass("on-route");
      for (let i = 0; i + 1 < ids.length; i++) {
        cy.getElementById(edgeId(ids[i], ids[i + 1])).removeClass("faded").addClass(`route ${cls}`);
      }
    }
    cy.nodes(".src, .dst").removeClass("faded");
  });
  // On the large map: zoom to the route, with its people's names kept apart.
  if (isBig()) {
    if (!items.length) { showOverview(); return; }
    frame(cy.nodes(".on-route, .src, .dst"), "routes");
  }
}

/* Search mode: keep the matching people (and the start) bold, fade the rest. */
function highlightMatches(ids) {
  if (!cy) return;
  cy.batch(() => {
    cy.elements().removeStyle();
    cy.elements().removeClass("faded route bfs dij alt on-route match lab-up");
    resetLabels();
    if (!ids.length) return;
    cy.elements().addClass("faded");
    ids.forEach((id, i) => {                        // the API's ranking, shown on the graph
      const n = cy.getElementById(String(id));
      n.removeClass("faded").addClass("match").data("label", `${i + 1}. ${n.data("name")}`);
    });
    cy.nodes(".src").removeClass("faded");
  });
  if (isBig()) {
    if (ids.length) frame(cy.nodes(".match, .src"), "matches");
    else showOverview();
  }
}

function renderStats(stats) {
  $("#stats").innerHTML = `
    <li><b>${stats.people}</b> people</li>
    <li><b>${stats.connections}</b> connections</li>
    <li><b>${stats.companies}</b> companies</li>
    ${personalMode ? `<li><b>${stats.direct}</b> direct</li>
      <li><b>${stats.indirect}</b> reachable indirectly</li>
      <li><b>${stats.components}</b> components</li>` : ""}`;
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
  if (!r || !r.reachable) {
    highlight([]);
    if (r && isBig()) {
      cy.batch(() => {
        cy.elements().addClass("faded");
        cy.nodes(".src, .dst").removeClass("faded");
      });
      frame(cy.nodes(".src, .dst"), "nopath");
    }
    return;
  }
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
  state.searchResults = s.results;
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
    if (!cy) return;
    if (isBig()) { showOverview(); return; }       // the whole network, result still marked
    if (state.routes && !$("#panel-route").hidden) applyFocus("both");
    else highlight([]);
    cy.fit(undefined, 30);
  });
  document.querySelectorAll(".demo-btn").forEach((b) =>
    b.addEventListener("click", () => runDemoCase(Number(b.dataset.case))));

  try {
    const first = await api("/api/graph");
    const defaultId = first.stats.default_source_id ?? (personalMode ? null : first.nodes[0]?.id);
    const me = first.nodes.find((n) => n.id === defaultId);
    if (me) await setSource(me, { rerun: false });
    else if (personalMode) await loadGraph(null);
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
  $(".graph-caption").textContent = "Rings show BFS distance from the start profile. Lines show known relationships.";
}
const networkReady = init();
