const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const vm = require("node:vm");

const cytoscape = require("../frontend/vendor/cytoscape.min.js");
const code = fs.readFileSync(path.join(__dirname, "../frontend/graph.js"), "utf8");

test("Hub expansion shows every contributed contact and edge across visual groups", () => {
  const contacts = Array.from({ length: 208 }, (_, i) => i + 4);
  const nodes = Array.from({ length: 1200 }, (_, i) => ({ id: i + 1, hops: i === 0 ? 0 : 2 }));
  const edges = [
    { source: 1, target: 2 }, { source: 1, target: 3 }, { source: 1, target: 4 },
    { source: 2, target: 5 },
    ...contacts.map((id) => ({ source: 3, target: id })),
  ];
  const evidence = [
    { source: 2, target: 5, origin: "linkedin:manual", contributor_ids: [2] },
    ...contacts.map((id) => ({ source: 3, target: id, origin: "fork:2", contributor_ids: [3] })),
  ];
  const cy = cytoscape({
    headless: true,
    elements: [
      ...nodes.map((n) => ({ data: { id: String(n.id), name: `Test profile ${n.id}` } })),
      ...edges.map(({ source, target }) => ({
        data: { id: `e${source}-${target}`, source: String(source), target: String(target) },
      })),
    ],
  });
  const toolbar = {
    children: [],
    replaceChildren() { this.children.length = 0; },
    append(child) { this.children.push(child); },
  };
  const elements = {
    "#hub-clusters": toolbar,
    "#full-graph": { checked: false },
    "#overview-status": {},
  };
  const sandbox = {
    cy, nodes, edges, evidence, personalMode: true,
    $: (selector) => elements[selector] ?? null,
    document: { createElement: () => ({ style: { setProperty() {} }, setAttribute() {} }) },
    requestAnimationFrame: () => 1,
  };
  const controls = vm.runInNewContext(code + `
    hubMap = buildHubMap({ nodes, edges, source_id: 1 }, evidence, null, [3]);
    positionHubs(50);
    renderHubControls();
    applyOverview();
    ({ expand: (value) => { selected = 3; hubExpansion.set(3, value); positionHubs(50); inspectNode(3); },
       assigned: (id) => hubMap.group.get(id),
       radius: (id) => clusterHalos.find((halo) => halo.id === id)?.radius })
  `, sandbox);
  const button = toolbar.children.find((item) => String(item.value) === "3");
  assert.equal(controls.assigned(4), 1, "direct contacts stay near the owner");
  assert.equal(controls.assigned(5), 2, "shared contacts keep their original visual group");
  assert.match(button.textContent, /22 of 208 contacts visible/);

  const previewRadius = controls.radius(3);
  const ownerPosition = { ...cy.getElementById("1").position() };
  const otherHubPosition = { ...cy.getElementById("2").position() };
  controls.expand(true);
  assert.ok(controls.radius(3) > previewRadius);
  assert.deepEqual(cy.getElementById("1").position(), ownerPosition);
  assert.deepEqual(cy.getElementById("2").position(), otherHubPosition);
  assert.match(button.textContent, /208 of 208 contacts visible/);
  assert.ok(contacts.every((id) => !cy.getElementById(String(id)).hasClass("overview-hidden")));
  assert.ok(contacts.every((id) => {
    const node = cy.getElementById(String(id));
    return node.hasClass("nearby") && !node.hasClass("faded");
  }));
  assert.ok(contacts.every((id) => {
    const edge = cy.getElementById(`e3-${id}`);
    return edge.hasClass("incident") && !edge.is(".overview-hidden, .faded");
  }));

  cy.getElementById("6").addClass("filtered");
  cy.getElementById("e3-6").addClass("filtered");
  controls.expand(true);
  assert.match(button.textContent, /207 of 208 contacts visible/);
  assert.ok(cy.getElementById("e3-6").is(".incident.filtered"));

  controls.expand(false);
  assert.equal(controls.radius(3), previewRadius);
  assert.match(button.textContent, /21 of 208 contacts visible/);
  assert.ok(cy.getElementById("211").hasClass("overview-hidden"));
  cy.destroy();
});
