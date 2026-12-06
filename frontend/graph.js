/* Cytoscape presentation. Hop levels and route results come from the existing API. */
const categories = [
  ["AI and Machine Learning", "#8762be", /\b(ai|ml|llm|machine learning|artificial intelligence|deep learning|data scien)/i],
  ["Cybersecurity", "#b25170", /cyber|infosec|information security|security engineer/i],
  ["Hardware and Electronics", "#b76736", /hardware|electronic|embedded|semiconductor|firmware|electrical/i],
  ["Design", "#b25b9d", /design|ux\b|ui\b/i],
  ["Software Engineering", "#326fa9", /software|developer|programmer|frontend|backend|full.stack|devops|platform engineer|data engineer/i],
  ["Education and Research", "#268173", /teacher|education|professor|lecturer|research|student/i],
  ["Business and Management", "#90701c", /manager|director|business|sales|marketing|consultant|founder|recruit|executive/i],
  ["Other", "#657c95"],
  ["Unknown", "#8390a0"],
];

const graphStyle = [
  { selector: "node", style: {
    width: 12, height: 12, "background-color": "data(color)", "border-color": "#fff",
    "border-width": 1.5, "overlay-opacity": 0, label: "", color: "#1e293b",
    "font-size": 12, "text-valign": "bottom", "text-margin-y": 4,
    "text-background-color": "#f8fafc", "text-background-opacity": .95, "text-background-padding": 2,
  } },
  { selector: "node[hops = 1]", style: { width: 18, height: 18 } },
  { selector: "node[hops = 2]", style: { width: 15, height: 15, "border-color": "#cbd5e1" } },
  { selector: "node[hops = 3]", style: { width: 13, height: 13, "border-color": "#94a3b8" } },
  { selector: "node.owner", style: { width: 24, height: 24, "border-width": 2, "border-color": "#334155" } },
  { selector: "node.src", style: { width: 30, height: 30, "border-width": 3, "border-color": "#0f172a", "font-weight": 700 } },
  { selector: "node.dst", style: { "border-width": 3, "border-color": "#b45309" } },
  { selector: "node.inspected", style: { "border-width": 3, "border-color": "#2563eb" } },
  { selector: "node.labelled", style: { label: "data(displayLabel)", "text-wrap": "wrap", "z-index": 5 } },
  { selector: "edge", style: {
    width: .85, "line-color": "#a4b4c8", opacity: .55, "curve-style": "unbundled-bezier",
    "control-point-distances": 10, "control-point-weights": .5, "overlay-opacity": 0,
  } },
  { selector: "edge.incident", style: { width: 2.2, "line-color": "#64748b", opacity: .9 } },
  { selector: "edge.route", style: { width: 3.5, opacity: 1 } },
  { selector: "edge.bfs", style: { "line-color": "#1d4ed8", "line-style": "dashed" } },
  { selector: "edge.dij", style: { "line-color": "#c2410c" } },
  { selector: "edge.bfs.dij", style: { "line-color": "#c2410c", "line-style": "dashed" } },
  { selector: "edge.alt", style: { "line-color": "#7e22ce" } },
  { selector: ".faded", style: { opacity: .13 } },
  { selector: ".filtered", style: { display: "none" } },
  { selector: ".overview-hidden", style: { display: "none" } },
  { selector: "node.hub", style: { width: "data(hubSize)", height: "data(hubSize)", "border-width": 2 } },
  { selector: "node.peripheral", style: { width: 9, height: 9 } },
];

let graphData, graphRequest = 0, labelFrame = 0, hovered = null, selected = null;
let profilesById = new Map(), datesById = new Map();
let hubMap = null, expandedNeighborhood = false;

const hubColors = ["#63a8f5", "#38cdbd", "#b883f3", "#f57992", "#f1be3b", "#7ed495", "#ee984e"];
const expandedGroups = new Set();
let clusterHalos = [];

function connectionOwners(evidence, byOrigin, eligible = null) {
  if (evidence.contributor_ids?.length) return evidence.contributor_ids;
  const candidates = byOrigin.get(evidence.origin);
  if (candidates?.size === 1) return [...candidates];
  const endpoints = eligible ? [evidence.source, evidence.target].filter((id) => eligible.has(id)) : [];
  return endpoints.length === 1 ? endpoints : [];
}

function buildHubMap(data, evidence, legacyOwner = null, forkHubs = []) {
  const center = data.source_id;
  const people = new Map(data.nodes.map((node) => [node.id, node]));
  const neighbors = new Map(data.nodes.map((n) => [n.id, new Set()]));
  for (const { source, target } of data.edges) {
    neighbors.get(source).add(target);
    neighbors.get(target).add(source);
  }
  const byOrigin = new Map();
  const linkedin = evidence.filter((row) => (row.origin.startsWith("linkedin:") || row.origin.startsWith("fork:")) &&
    neighbors.get(row.source)?.has(row.target));
  // Historical imports only reveal an owner when every edge shares one endpoint.
  for (const row of linkedin) {
    const previous = byOrigin.get(row.origin) ?? new Set([row.source, row.target]);
    byOrigin.set(row.origin, new Set([row.source, row.target].filter((id) => previous.has(id))));
  }
  const contacts = new Map(forkHubs.map((id) => [id, new Set()]));
  const direct = neighbors.get(center) ?? new Set();
  const eligible = legacyOwner == null ? null : new Set([legacyOwner, ...(neighbors.get(legacyOwner) ?? [])]);
  for (const row of linkedin) {
    for (const owner of connectionOwners(row, byOrigin, eligible)) {
      if (!contacts.has(owner)) contacts.set(owner, new Set());
      contacts.get(owner).add(owner === row.source ? row.target : row.source);
    }
  }
  const hubIds = [...contacts.keys()].filter((id) => id !== center).sort((a, b) => a - b);
  const hubs = hubIds.map((id, i) => ({ id,
    color: hubColors[i] ?? `hsl(${Math.round(i * 137.508) % 360}, 65%, 66%)` }));
  const connectorNodes = new Set(), connectorEdges = new Set();
  for (const id of hubIds) {
    let current = id;
    // Only follow known edges that reduce the server's BFS distance.
    while (people.get(current)?.hops > 0) {
      const previous = [...neighbors.get(current)]
        .find((neighbor) => people.get(neighbor)?.hops === people.get(current).hops - 1);
      if (previous === undefined) break;
      connectorNodes.add(previous);
      connectorEdges.add(edgeId(current, previous));
      current = previous;
    }
  }
  const hubSet = new Set(hubIds);
  const group = new Map(hubIds.map((id) => [id, id]));
  for (const id of direct) if (!hubSet.has(id)) group.set(id, center);
  const available = (id) => people.has(id) && id !== center && !group.has(id);
  // Shared contacts are placed at the first matching owner, with every edge retained.
  for (const id of hubIds) {
    for (const member of contacts.get(id) ?? []) if (available(member)) group.set(member, id);
  }
  for (const node of data.nodes) if (available(node.id)) group.set(node.id, direct.has(node.id) ? center : null);
  const groups = new Map();
  for (const [id, anchor] of group) {
    if (id === anchor) continue;
    if (!groups.has(anchor)) groups.set(anchor, []);
    groups.get(anchor).push(id);
  }
  return { center, direct, hubs, hubSet, group, groups, contacts, byOrigin, connectorNodes, connectorEdges };
}

const clusterPreview = 20;

function positionHubs(spacing) {
  const { center, hubs, groups } = hubMap;
  const positions = new Map();
  clusterHalos = [];
  if (center != null) positions.set(center, { x: 0, y: 0 });
  const clusters = [...hubs];
  const centerMembers = groups.get(center) ?? [];
  function ringSize(ring, central) {
    const radius = (central ? 1.07 : 1.54) + ring * .67;
    return { radius: radius * spacing, capacity: central ? Math.floor(2 * Math.PI * radius / .64) : 20 + 5 * ring };
  }
  function groupRadius(key) {
    let remaining = groups.get(key)?.length ?? 0;
    if (key !== center) return spacing * Math.min(12, Math.max(1.9, 1.1 + .30 * Math.sqrt(remaining)));
    let ring = 0;
    let slot = ringSize(ring, key === center);
    while (remaining > slot.capacity) {
      remaining -= slot.capacity;
      slot = ringSize(++ring, key === center);
    }
    return slot.radius + spacing * .42;
  }
  function placeMembers(key, x, y, central = false) {
    const members = groups.get(key) ?? [];
    if (!central && members.length) {
      const preview = Math.min(clusterPreview, members.length);
      const samples = Array.from({ length: preview }, (_, i) => Math.floor((i + .5) * members.length / preview));
      const sampled = new Set(samples);
      const slots = [...samples, ...members.map((_, i) => i).filter((i) => !sampled.has(i))];
      const outer = groupRadius(key) - spacing * .28;
      const inner = Math.min(outer * .55, spacing * .66);
      members.forEach((id, i) => {
        const slot = slots[i];
        const angle = slot * 2.39996323;
        const radius = Math.sqrt(inner ** 2 + (outer ** 2 - inner ** 2) * (slot + .5) / members.length);
        positions.set(id, { x: x + radius * Math.cos(angle), y: y + radius * Math.sin(angle) });
      });
      return;
    }
    let offset = 0;
    for (let ring = 0; offset < members.length; ring++) {
      const { radius, capacity } = ringSize(ring, central);
      const size = Math.min(capacity, members.length - offset);
      for (let i = 0; i < size; i++) {
        const phase = i * Math.PI * 2 / size + ring * 2.39996;
        positions.set(members[offset + i], { x: x + radius * Math.cos(phase), y: y + radius * Math.sin(phase) });
      }
      offset += size;
    }
  }
  if (centerMembers.length || center == null) placeMembers(center, 0, 0, true);
  const localRadius = centerMembers.length ? groupRadius(center) : spacing;
  const maxRadius = Math.max(spacing, ...clusters.map(({ id }) => groupRadius(id)));
  const orbit = Math.max(localRadius + maxRadius + spacing * .95,
    (maxRadius * 2 + spacing * .66) / (2 * Math.sin(Math.PI / Math.max(2, clusters.length))));
  clusters.forEach(({ id, color }, i) => {
    const angle = i * Math.PI * 2 / clusters.length - Math.PI / 2 - Math.PI / clusters.length;
    const x = Math.cos(angle) * orbit, y = Math.sin(angle) * orbit;
    if (id != null) positions.set(id, { x, y });
    placeMembers(id, x, y);
    if (id != null && groups.get(id)?.length) clusterHalos.push({ x, y, radius: groupRadius(id), color, id });
  });
  if (center != null && groups.has(null)) {
    const other = groups.get(null);
    const columns = Math.ceil(Math.sqrt(other.length));
    const top = clusters.length ? orbit + maxRadius + spacing : localRadius + spacing;
    other.forEach((id, i) => positions.set(id, {
      x: (i % columns - (columns - 1) / 2) * spacing * .56,
      y: top + Math.floor(i / columns) * spacing * .56,
    }));
  }
  cy.nodes().positions((node) => positions.get(Number(node.id())));
}

function drawClusterHalos() {
  const layer = $("#cluster-halos");
  if (!cy || !hubMap || $("#graph-layout").value !== "hub") {
    layer.replaceChildren();
    return;
  }
  const zoom = cy.zoom(), pan = cy.pan();
  while (layer.children.length < clusterHalos.length) layer.append(document.createElement("span"));
  while (layer.children.length > clusterHalos.length) layer.lastElementChild.remove();
  clusterHalos.forEach(({ x, y, radius, color, id }, i) => {
    const anchor = id == null ? null : cy.getElementById(String(id));
    const point = anchor?.length ? anchor.position() : { x, y };
    const disk = layer.children[i];
    disk.hidden = !!anchor?.hasClass("filtered");
    disk.style.setProperty("--halo-color", color);
    disk.style.width = disk.style.height = 2 * radius * zoom + "px";
    disk.style.transform = "translate(" + (point.x * zoom + pan.x - radius * zoom) + "px," +
      (point.y * zoom + pan.y - radius * zoom) + "px)";
  });
}

function toggleCluster(id) {
  if (expandedGroups.has(id)) expandedGroups.delete(id);
  else expandedGroups.add(id);
  applyOverview();
  renderHubControls();
  fitGraph();
}

function renderHubControls() {
  const toolbar = $("#hub-clusters");
  toolbar.replaceChildren();
  toolbar.hidden = !hubMap || $("#graph-layout").value !== "hub";
  if (toolbar.hidden) return;
  const controls = [...hubMap.hubs];
  if (hubMap.center !== null && hubMap.groups.has(null)) controls.push({ id: null, color: "#8b9eb6" });
  for (const { id, color } of controls) {
    const count = hubMap.groups.get(id)?.length ?? 0;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ghost";
    button.style.setProperty("--hub-color", color);
    button.setAttribute("aria-pressed", String(expandedGroups.has(id)));
    button.textContent = id === null ? "Other contacts" : profilesById.get(id)?.name ?? "Network hub";
    const preview = id === null ? 0 : clusterPreview;
    const hidden = $("#full-graph").checked || expandedGroups.has(id) ? 0 : Math.max(0, count - preview);
    button.textContent += hidden ? " · " + hidden + " hidden +" : " · " + count + (expandedGroups.has(id) ? " −" : "");
    button.disabled = $("#full-graph").checked || count <= preview;
    button.onclick = () => toggleCluster(id);
    toolbar.append(button);
  }
}

function applyOverview() {
  if (!cy || !hubMap) return;
  const full = $("#full-graph").checked || $("#graph-layout").value !== "hub";
  const { center, direct, hubs, groups, group, connectorNodes, connectorEdges } = hubMap;
  const anchors = new Set(hubs.map(({ id }) => id));
  const defaultVisible = new Set([center, ...direct, ...anchors, ...connectorNodes]);
  for (const [anchor, members] of groups) {
    const limit = expandedGroups.has(anchor) ? members.length : anchor === null ? 0 : clusterPreview;
    for (const id of members.slice(0, limit)) defaultVisible.add(id);
  }
  let neighborhood = cy.collection();
  if (selected !== null) {
    neighborhood = cy.getElementById(String(selected)).closedNeighborhood();
    if (expandedNeighborhood) neighborhood = neighborhood.union(neighborhood.nodes().closedNeighborhood());
  }
  const nodes = cy.nodes();
  cy.batch(() => {
    nodes.forEach((n) => {
      const id = Number(n.id());
      n.toggleClass("overview-hidden", !full && !defaultVisible.has(id) &&
        !n.is(".dst, .on-route, .match") && !neighborhood.contains(n));
    });
    cy.edges().forEach((e) => {
      const a = Number(e.source().id()), b = Number(e.target().id());
      const anchorLink = (a === center && (anchors.has(b) || group.get(b) === center)) ||
        (b === center && (anchors.has(a) || group.get(a) === center));
      const memberLink = (anchors.has(a) && group.get(b) === a) || (anchors.has(b) && group.get(a) === b);
      const hiddenEndpoint = e.source().hasClass("overview-hidden") || e.target().hasClass("overview-hidden");
      const focused = neighborhood.contains(e) || e.hasClass("route") || connectorEdges.has(e.id()) ||
        (expandedGroups.has(null) && (group.get(a) === null || group.get(b) === null));
      e.toggleClass("overview-hidden", !full && (hiddenEndpoint || !(anchorLink || memberLink || focused)));
    });
  });
  updateVisibilityCounter();
  scheduleLabels();
}

function updateVisibilityCounter() {
  if (!cy || !hubMap) return;
  const nodes = cy.nodes();
  const filtered = nodes.filter(".filtered").length;
  const collapsed = nodes.filter(".overview-hidden").not(".filtered").length;
  const visible = nodes.length - filtered - collapsed;
  const hiddenEdges = cy.edges(".overview-hidden").not(".filtered").length;
  $("#overview-status").textContent = `${visible} of ${nodes.length} profiles rendered · ${collapsed} collapsed · ${filtered} filtered` +
    (hiddenEdges ? ` · ${hiddenEdges} relationships hidden by overview` : "");
}

function categoryOf(title) {
  if (!title?.trim()) return categories.length - 1;
  const index = categories.findIndex(([, , pattern]) => pattern?.test(title));
  return index < 0 ? categories.length - 2 : index;
}

function edgeId(a, b) { return a < b ? "e" + a + "-" + b : "e" + b + "-" + a; }
function shortName(name) { return name.length > 24 ? name.slice(0, 23) + "…" : name; }

function professionalGroupCenters(groups, spacing, aspect) {
  const columns = Math.min(groups.length, Math.max(1, Math.round(Math.sqrt(groups.length * aspect))));
  const centers = new Map();
  let top = 0;
  for (let i = 0; i < groups.length; i += columns) {
    const row = groups.slice(i, i + columns);
    const height = 2 * Math.max(...row.map(({ radius }) => radius));
    const width = row.reduce((sum, { radius }) => sum + 2 * radius, 0) + spacing * (row.length - 1);
    let left = -width / 2;
    for (const { category, radius } of row) {
      centers.set(category, { x: left + radius, y: top + height / 2 });
      left += 2 * radius + spacing;
    }
    top += height + spacing;
  }
  return centers;
}

function positionGraph() {
  if (!cy || !graphData.nodes.length) return;
  const mode = $("#graph-layout").value;
  renderHubControls();
  cy.elements().toggleClass("radial", mode === "hub");
  cy.nodes().toggleClass("professional-group", mode === "groups");
  cy.edges().toggleClass("group-bridge", false);
  if (mode === "groups") cy.edges().forEach((edge) => {
    edge.toggleClass("group-bridge", edge.source().data("category") !== edge.target().data("category"));
  });
  const spacing = Math.min(64, 36 + Math.sqrt(graphData.nodes.length) * .9);
  if (hubMap && mode === "hub") {
    positionHubs(spacing);
    applyOverview();
    fitGraph();
    return;
  }
  applyOverview();
  const center = graphData.source_id;
  const positions = new Map();
  if (center != null) positions.set(center, { x: 0, y: 0 });
  const buckets = new Map();
  for (const node of graphData.nodes) {
    if (node.id === center && mode !== "groups") continue;
    const group = mode === "groups" ? categoryOf(node.title) : node.hops ?? Infinity;
    if (!buckets.has(group)) buckets.set(group, []);
    buckets.get(group).push(node);
  }
  // Pack each ring by circumference and offset consecutive rings to avoid radial alignment.
  function rings(nodes, radius, x, y, phase, step, organic = false) {
    let offset = 0;
    while (offset < nodes.length) {
      const count = Math.min(nodes.length - offset, Math.floor(2 * Math.PI * radius / spacing));
      for (let i = 0; i < count; i++) {
        const angle = phase + 2 * Math.PI * i / count;
        const r = radius + (organic ? Math.sin(i * 2.4) * spacing * .18 : 0);
        positions.set(nodes[offset + i].id, { x: x + r * Math.cos(angle), y: y + r * Math.sin(angle) });
      }
      offset += count;
      radius += step;
      phase += 2.39996;
    }
    return radius;
  }
  if (mode === "groups") {
    const groups = [];
    for (const [category, members] of buckets) {
      const anchor = members.find((node) => node.id === center) ?? members[0];
      positions.set(anchor.id, { x: 0, y: 0 });
      const radius = rings(members.filter((node) => node !== anchor), spacing * .7, 0, 0, category * .6, spacing);
      groups.push({ category, members, radius });
    }
    const aspect = Math.min(2.4, Math.max(.6, cy.width() / (cy.height() || 1)));
    const centers = professionalGroupCenters(groups, spacing * 1.6, aspect);
    for (const { category, members } of groups) {
      const offset = centers.get(category);
      for (const { id } of members) {
        const point = positions.get(id);
        positions.set(id, { x: point.x + offset.x, y: point.y + offset.y });
      }
    }
  } else {
    let radius = spacing * 1.5;
    const hops = [...buckets.keys()].sort((a, b) => a === b ? 0 : a < b ? -1 : 1);
    for (const hop of hops) {
      const nodes = buckets.get(hop);
      const organic = mode === "organic";
      radius = rings(nodes, radius, 0, 0, Number.isFinite(hop) ? hop * 2.39996 : .62,
                     spacing * (organic ? 1.35 : 1.1), organic);
    }
  }
  cy.nodes().positions((node) => positions.get(Number(node.id())));
  fitGraph();
}

function fitGraph() {
  if (!cy) return;
  const nodes = cy.nodes().not(".filtered, .overview-hidden");
  if (nodes.length) cy.fit(nodes, 38);
  if (cy.zoom() > 1.65) cy.zoom({ level: 1.65, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  scheduleLabels();
}

function scheduleLabels() {
  if (labelFrame) return;
  labelFrame = requestAnimationFrame(() => {
    labelFrame = 0;
    drawClusterHalos();
    if (!cy) return;
    const occupied = [];
    const visible = new Set();
    const candidates = cy.nodes().not(".filtered, .overview-hidden");
    function place(n, priority) {
      const p = n.renderedPosition();
      if (p.x < 0 || p.x > cy.width() || p.y < 0 || p.y > cy.height()) return;
      const count = n.is(".radial.hub") ? `${n.data("degree")} connections` : "";
      const half = Math.max(n.data("label").length, count.length) * 3.8;
      const y = p.y + n.renderedHeight() / 2;
      const rect = [p.x - half - 3, y, p.x + half + 3, y + (count ? 34 : 19)];
      if (!priority && occupied.some(([a, b, c, d]) =>
        rect[0] < c && rect[2] > a && rect[1] < d && rect[3] > b)) return;
      occupied.push(rect);
      visible.add(n.id());
    }
    const labels = $("#show-labels").checked;
    candidates.filter(".src").forEach((n) => place(n, true));
    if (labels) {
      candidates.filter(".inspected, .on-route, .dst, .hovered").not(".src").forEach((n) => place(n, true));
      candidates.filter(".radial.hub").forEach((n) => { if (!visible.has(n.id())) place(n, true); });
      if (cy.zoom() >= 1) candidates.filter(".nearby").forEach((n) => { if (!visible.has(n.id())) place(n, false); });
      candidates.filter(".match").forEach((n) => { if (!visible.has(n.id())) place(n, false); });
      if (cy.zoom() >= (hubMap && $("#graph-layout").value === "hub" ? 1.42 : candidates.length > 150 ? 1.05 : .85)) {
        candidates.forEach((n) => {
          if (!n.hasClass("faded") && !visible.has(n.id()) && visible.size < 100) place(n, false);
        });
      }
    }
    cy.batch(() => cy.nodes().forEach((n) => {
      const show = visible.has(n.id());
      n.toggleClass("labelled", show);
      if (n.is(".radial.hub, .radial.src")) {
        const center = n.hasClass("src");
        const size = Math.max(center ? 52 : n.data("hubSize"), (center ? 26 : 15) / cy.zoom());
        n.style({ width: size, height: size });
      } else {
        n.removeStyle("width height");
      }
      if (show) {
        const inCenter = n.is(".radial.src.center-name");
        const label = n.data("label");
        const degree = n.data("degree");
        const displayLabel = n.is(".radial.hub") ? `${label}\n${degree} connection${degree === 1 ? "" : "s"}` : label;
        if (n.data("displayLabel") !== displayLabel) n.data("displayLabel", displayLabel);
        n.style({ "font-size": (inCenter ? 15 : 13) / cy.zoom(), "text-margin-y": inCenter ? 0 : 4 / cy.zoom() });
      }
      else n.removeStyle("font-size text-margin-y");
    }));
  });
}

function normalizeNetworkSearch(value) {
  return (value ?? "").normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, " ").trim();
}

function networkMatchRank(value, query) {
  if (!query) return -1;
  const key = normalizeNetworkSearch(value);
  return key === query ? 0 : key.startsWith(query) ? 1 : key.includes(query) ? 2 : -1;
}

function renderGraphSearch(field, query, matchesFilters) {
  const results = $("#graph-search-results");
  results.replaceChildren();
  results.hidden = !query;
  if (!query) return;
  const matches = cy.nodes().filter(matchesFilters).map((node) => ({
    node, rank: networkMatchRank(node.data(field), query),
  })).filter(({ rank }) => rank >= 0).sort((a, b) => a.rank - b.rank ||
    a.node.data(field).localeCompare(b.node.data(field)) ||
    a.node.data("name").localeCompare(b.node.data("name")));
  const groups = new Map();
  for (const { node } of matches) {
    const key = field === "company" ? node.data("company") : "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(node);
  }
  const summary = document.createElement("p");
  summary.className = "graph-search-summary";
  summary.textContent = `${matches.length} matching professional${matches.length === 1 ? "" : "s"}` +
    (field === "company" ? ` across ${groups.size} distinct company name${groups.size === 1 ? "" : "s"}` : "");
  results.append(summary);
  for (const [company, nodes] of groups) {
    const group = document.createElement("section");
    group.className = "graph-search-group";
    if (company) {
      const title = document.createElement("h3");
      title.textContent = `${company} (${nodes.length})`;
      group.append(title);
    }
    for (const node of nodes) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "ghost";
      const context = field === "position" ? node.data("title") : field === "name" ? node.data("company") : "";
      button.textContent = node.data("name") + (context ? " · " + context : "");
      button.onclick = () => { showProfile(Number(node.id())); focusNode(node); };
      group.append(button);
    }
    results.append(group);
  }
}

function applyGraphFilters() {
  if (!cy) return;
  const category = $("#category-filter").value;
  const degree = $("#degree-filter").value;
  const field = $("#graph-search-field").value;
  const query = normalizeNetworkSearch($("#graph-query").value);
  const matchesFilters = (node) => {
    const { hops, category: nodeCategory } = node.data();
    const matchingDegree = degree === "" || (degree === "4+" ? hops >= 4 :
      degree === "none" ? hops == null : hops === Number(degree));
    return matchingDegree && (category === "" || Number(category) === nodeCategory);
  };
  cy.batch(() => {
    cy.nodes().forEach((n) => {
      n.toggleClass("filtered", !n.hasClass("src") && !matchesFilters(n));
    });
    cy.edges().forEach((e) => e.toggleClass("filtered",
      e.source().hasClass("filtered") || e.target().hasClass("filtered")));
  });
  if (selected !== null && cy.getElementById(String(selected)).hasClass("filtered")) hideProfile();
  updateVisibilityCounter();
  renderGraphSearch(field, query, matchesFilters);
  scheduleLabels();
}

function focusNode(node) {
  if (!node.length || node.is(".filtered, .overview-hidden")) return;
  cy.stop().animate({ center: { eles: node }, zoom: Math.max(cy.zoom(), 1.15) }, { duration: 220 });
}

function resetGraphFilters() {
  for (const selector of ["#category-filter", "#degree-filter", "#graph-query"]) $(selector).value = "";
  applyGraphFilters();
}

function renderGraphSummary(data, forks) {
  renderStats(data.stats, forks);
  const counts = Array(categories.length).fill(0);
  const degrees = [0, 0, 0, 0];
  for (const n of data.nodes) {
    counts[categoryOf(n.title)]++;
    if (n.hops >= 1 && n.hops <= 3) degrees[n.hops]++;
  }
  $("#degree-summary").textContent = data.source_id == null ? "Choose a starting person to see connection degrees." :
    [1, 2, 3].map((n) => ["", "1st", "2nd", "3rd"][n] + " degree " + degrees[n]).join(" · ");
  $("#category-legend").innerHTML = categories.map(([name, color], i) => counts[i] ?
    '<li><span style="background:' + color + '"></span>' + name + ' <b>' + counts[i] + '</b></li>' : "").join("");
}

async function loadGraph(sourceId, initial) {
  const request = ++graphRequest;
  const [data, details] = await Promise.all([
    initial ?? api(sourceId == null ? "/api/graph" : "/api/graph?source=" + sourceId),
    personalMode ? api("/api/manage") : null,
  ]);
  if (request !== graphRequest) return;
  graphData = data;
  hubMap = personalMode ? buildHubMap(data, details?.evidence ?? [],
    $("#recover-legacy").checked ? details?.owner_id : null, details?.fork_hubs) : null;
  const groupColors = new Map(hubMap?.hubs.map(({ id, color }) => [id, color]));
  const hubs = new Set(hubMap?.hubs.map((hub) => hub.id));
  profilesById = new Map((details?.profiles || []).map((p) => [p.id, p]));
  datesById = new Map();
  for (const evidence of details?.evidence || []) {
    if (!evidence.connected_on || !evidence.origin.startsWith("linkedin:")) continue;
    for (const owner of connectionOwners(evidence, hubMap.byOrigin)) {
      const contact = evidence.source === owner ? evidence.target : evidence.source;
      if (!datesById.has(contact)) datesById.set(contact, new Set());
      datesById.get(contact).add(evidence.connected_on);
    }
  }
  renderGraphSummary(data, details?.fork_hubs.length ?? 0);
  $("#graph-empty").hidden = data.nodes.length > 0;
  hideProfile();
  if (typeof cytoscape === "undefined") {
    $("#graph-fallback").hidden = false;
    return;
  }
  const elements = data.nodes.map((n) => {
    const category = categoryOf(n.title);
    return { group: "nodes", data: { ...n, id: String(n.id), category,
      label: shortName(n.name), color: categories[category][1],
      groupColor: groupColors.get(hubMap?.group.get(n.id)) ?? "#a1afc2",
      hubSize: 2 * Math.min(21, Math.max(13, 11 + 1.15 * Math.sqrt(n.degree))) },
      classes: [n.id === data.stats.default_source_id ? "owner" : "", n.name.length <= 5 ? "center-name" : "",
        hubs.has(n.id) ? "hub" : hubMap && n.id !== data.source_id ? "peripheral" : ""].join(" ") };
  });
  for (const edge of data.edges) {
    const a = edge.source, b = edge.target;
    const center = hubMap?.center;
    const aHub = hubs.has(a), bHub = hubs.has(b);
    const trunkHub = a === center && bHub ? b : b === center && aHub ? a : null;
    const spokeHub = aHub && (hubMap.group.get(b) === a || hubMap.contacts.get(a)?.has(b)) ? a :
      bHub && (hubMap.group.get(a) === b || hubMap.contacts.get(b)?.has(a)) ? b : null;
    elements.push({ group: "edges", classes: trunkHub != null ? "trunk" : spokeHub != null ? "spoke" : "",
      data: { id: edgeId(a, b), source: String(a), target: String(b),
        groupColor: groupColors.get(trunkHub ?? spokeHub) ?? "#8193ac" } });
  }
  if (!cy) {
    const style = personalMode ? [...graphStyle,
      { selector: "node", style: { color: "#e6edf7", "text-background-color": "#121c2c", "border-color": "#6c829d" } },
      { selector: "node.radial", style: { "background-color": "data(groupColor)", "border-width": 0 } },
      { selector: "node.radial.hub", style: {
        "background-color": "data(groupColor)", "border-width": 5, "border-color": "#0d1422",
        "border-opacity": 1, "outline-color": "data(groupColor)", "outline-width": 3, "outline-opacity": 1,
      } },
      { selector: "node.radial.src", style: {
        width: 52, height: 52, "background-color": "#eaf0f8", "border-color": "#63a8f5", "border-width": 4,
      } },
      { selector: "node.radial.src.center-name", style: {
        "text-valign": "center", color: "#0e1524", "text-background-opacity": 0,
      } },
      { selector: "node.src", style: { "font-weight": 700 } },
      { selector: "node.professional-group.hub", style: { width: 14, height: 14 } },
      { selector: "node.professional-group.src", style: { width: 26, height: 26 } },
      { selector: "node.inspected", style: { "border-color": "#93c5fd" } },
      { selector: "node.dst", style: { "border-color": "#fbbf24" } },
      { selector: "edge", style: { "line-color": "#617c9d", opacity: .44 } },
      { selector: "edge.group-bridge", style: { opacity: .09 } },
      { selector: "edge.radial.spoke", style: { "line-color": "data(groupColor)", "control-point-distances": 16, opacity: .37 } },
      { selector: "edge.radial.trunk", style: { "line-color": "data(groupColor)", width: 3, opacity: .85, "control-point-distances": 30 } },
      { selector: "edge.incident", style: { "line-color": "#a9c2df", opacity: .9 } },
      { selector: "edge.bfs", style: { "line-color": "#76baff", opacity: 1 } },
      { selector: "edge.alt", style: { "line-color": "#d1a7ff", opacity: 1 } },
      { selector: ".faded", style: { opacity: .13 } },
    ] : graphStyle;
    cy = cytoscape({ container: $("#graph"), style, layout: { name: "preset" },
      minZoom: .025, maxZoom: 3, pixelRatio: data.nodes.length >= 400 ? 1 : "auto",
      hideEdgesOnViewport: data.edges.length > 1000 });
    cy.on("viewport position", scheduleLabels);
    cy.on("tap", "node", (e) => showProfile(Number(e.target.id())));
    cy.on("tap", (e) => { if (e.target === cy) { hideProfile(); highlight([]); } });
    cy.on("mouseover", "node", (e) => {
      hovered?.removeClass("hovered");
      hovered = e.target.addClass("hovered");
      const p = hovered.data();
      const tooltip = $("#graph-tooltip");
      tooltip.textContent = [p.name, p.title, p.company, categories[p.category][0],
        p.hops == null ? "No degree from start" : p.hops === 0 ? "Starting person" : "Degree " + p.hops,
        p.degree + " known connections", profilesById.get(Number(p.id))?.profile_url,
        ...datesById.get(Number(p.id)) || []].filter(Boolean).join("\n");
      tooltip.hidden = false;
      scheduleLabels();
    });
    cy.on("mouseout", "node", () => {
      hovered?.removeClass("hovered");
      hovered = null;
      $("#graph-tooltip").hidden = true;
      scheduleLabels();
    });
    new ResizeObserver(() => cy.resize()).observe($("#graph"));
  }
  cy.batch(() => { cy.elements().remove(); cy.add(elements); markEndpoints(); });
  cy.getElementById(String(data.source_id)).addClass("src");
  applyGraphFilters();
  positionGraph();
  return data;
}

function clearGraphEmphasis() {
  if (!cy) return;
  cy.elements().removeClass("faded route bfs dij alt on-route match inspected incident nearby");
  cy.nodes().forEach((n) => n.data("label", shortName(n.data("name"))));
}

function highlight(items) {
  if (!cy) return;
  hideProfile();
  cy.batch(() => {
    clearGraphEmphasis();
    if (!items.length) return;
    cy.elements().addClass("faded");
    for (const { route, cls } of items) {
      const ids = route.people.map((p) => p.id);
      ids.forEach((id, i) => {
        const node = cy.getElementById(String(id));
        if (!node.length) return;
        if (!node.hasClass("on-route")) {
          node.data("label", i + ". " + shortName(node.data("name")));
        }
        node.removeClass("faded").addClass("on-route");
        if (i) cy.getElementById(edgeId(ids[i - 1], id)).removeClass("faded").addClass("route " + cls);
      });
    }
    cy.nodes(".src, .dst").removeClass("faded");
  });
  if (items.length) {
    resetGraphFilters();
    applyOverview();
    const stops = cy.nodes(".on-route");
    if (stops.length > 1) {
      const viewport = cy.getFitViewport(stops, 48);
      if (viewport && viewport.zoom <= 1.65) cy.stop().animate(viewport, { duration: 220 });
      else if (stops.length) focusNode(stops);
    }
  }
  else applyOverview();
  scheduleLabels();
}

function highlightMatches(ids) {
  if (!cy) return;
  hideProfile();
  cy.batch(() => {
    clearGraphEmphasis();
    if (!ids.length) return;
    cy.elements().addClass("faded");
    for (const id of ids) cy.getElementById(String(id)).removeClass("faded").addClass("match");
    cy.nodes(".src").removeClass("faded");
  });
  applyOverview();
  scheduleLabels();
}

function inspectNode(id) {
  if (!cy) return;
  const node = cy.getElementById(String(id));
  clearGraphEmphasis();
  applyOverview();
  cy.batch(() => {
    cy.elements().addClass("faded");
    const neighborhood = node.closedNeighborhood();
    const incident = (expandedNeighborhood ? neighborhood.nodes().connectedEdges() :
      node.connectedEdges()).not(".filtered, .overview-hidden");
    incident.removeClass("faded").addClass("incident");
    incident.connectedNodes().removeClass("faded").addClass("nearby");
    node.removeClass("faded").addClass("inspected");
    cy.nodes(".src").removeClass("faded");
  });
  scheduleLabels();
}

function setupGraphControls() {
  if (personalMode) {
    const recovery = $("#recover-legacy");
    recovery.checked = localStorage.getItem("connectpath.recoverDirectImports") !== "0";
    recovery.onchange = () => {
      localStorage.setItem("connectpath.recoverDirectImports", recovery.checked ? "1" : "0");
      loadGraph(state.source?.id).catch((err) => toast(err.message));
    };
  }
  const category = $("#category-filter");
  categories.forEach(([name], i) => category.add(new Option(name, i)));
  $("#graph-layout").onchange = positionGraph;
  $("#fit-graph").onclick = fitGraph;
  $("#reset-view").onclick = () => {
    $("#full-graph").checked = false;
    expandedGroups.clear();
    hideProfile(); highlight([]); resetGraphFilters(); renderHubControls(); fitGraph();
  };
  $("#full-graph").onchange = () => {
    if ($("#full-graph").checked) resetGraphFilters();
    applyOverview();
    renderHubControls();
    fitGraph();
  };
  $("#show-labels").onchange = scheduleLabels;
  for (const selector of ["#category-filter", "#degree-filter", "#graph-search-field", "#graph-query"]) {
    $(selector).addEventListener("input", applyGraphFilters);
  }
}
