"use strict";

const atlas = JSON.parse(document.getElementById("atlas-data").textContent);
const mapById = list => new Map(list.map(entry => [entry.id, entry]));
const nodes = mapById(atlas.nodes);
const evidence = mapById(atlas.evidence);
const sources = mapById(atlas.sources);
const releases = mapById(atlas.release_catalog.releases);
const cases = mapById(atlas.cases);
const format = new Intl.NumberFormat("en");
const family = { corpus: "Corpus release", scoped: "Scoped continuation", pilot: "Expanded pilot", snapshot: "Unsealed snapshot" };
const labels = { claim: "Claim", decision: "Decision", evidence: "Evidence", source: "Publication", dataset: "Dataset" };
const pathLabel = text => text.replaceAll("_", " ");
const named = id => document.getElementById(id);
let activeCase = atlas.cases[0];
let activeRelease = atlas.release_catalog.current;
let selectedNode = activeCase.claim;

function element(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
}

function anchor(text, url) {
  const a = element("a", text);
  a.href = url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  return a;
}

function fullGraphLink(key, id, title) {
  const link = element("a", title);
  link.href = "workbench.html#" + new URLSearchParams({[key]: id});
  const row = element("p");
  row.append(link);
  return row;
}

function pairs(entries) {
  const list = element("dl");
  for (const [label, value] of entries) {
    if (value === undefined || value === null || value === "") continue;
    list.append(element("dt", label), element("dd", value));
  }
  return list;
}

function metrics(items) {
  const area = element("div", undefined, "metrics");
  for (const entry of items) {
    const el = element("div", undefined, "metric");
    el.append(element("strong", entry.value), element("small", entry.label));
    area.append(el);
  }
  return area;
}

function sourceDetails(id) {
  const source = sources.get(id);
  const fragment = document.createDocumentFragment();
  fragment.append(element("p", source.citation));
  const list = element("ul");
  for (const link of atlas.links.filter(row => row.source_id === id)) {
    const item = element("li");
    item.append(anchor(pathLabel(link.kind), link.url));
    list.append(item);
  }
  fragment.append(list);
  return fragment;
}

function detail(id) {
  selectedNode = id;
  const node = nodes.get(id);
  const box = named("inspector");
  box.replaceChildren(element("span", labels[node.type] || node.type, "inspector-type"), element("h3", node.label));
  if (node.description) box.append(element("p", node.description));
  if (node.status) box.append(pairs([["Review status", pathLabel(node.status)]]));
  if (node.type === "evidence") {
    const record = evidence.get(id);
    const { reference, physical_pages, printed_pages } = record.locator;
    box.append(element("p", record.observation), pairs([
      ["Evidence role", pathLabel(record.role)],
      ["Exact source locator", reference],
      ["Physical PDF pages in the reviewed copy", physical_pages.join(", ")],
      ["Printed pages", printed_pages.join(", ")],
      ["Measured unit", record.measured_unit],
      ["Inference unit", record.inference_unit],
      ["Data lineage", record.independence_group && nodes.get(record.independence_group).label],
      ["Documented release", record.release_id],
    ]));
    const scope = element("div", undefined, "scope");
    scope.append(element("strong", "Limits"));
    const items = element("ul");
    for (const text of record.limits) items.append(element("li", text));
    scope.append(items);
    box.append(scope, sourceDetails(record.source_id));
    box.append(fullGraphLink("ref", id, "Trace in the full graph"));
  }
  if (sources.has(id)) box.append(sourceDetails(id));
  box.append(element("code", id));
  for (const button of named("layers").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.node === id));
  }
  paint();
}

function graphEdges() {
  const visible = new Set(activeCase.layers.flat());
  return atlas.edges.filter(edge => visible.has(edge.from) && visible.has(edge.to));
}

function paint() {
  const area = named("graph");
  const canvas = named("wires");
  const rect = area.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const dpi = Math.min(2, window.devicePixelRatio || 1);
  canvas.width = Math.round(rect.width * dpi);
  canvas.height = Math.round(rect.height * dpi);
  canvas.style.width = rect.width + "px";
  canvas.style.height = rect.height + "px";
  const context = canvas.getContext("2d");
  context.scale(dpi, dpi);
  const positions = new Map(Array.from(area.querySelectorAll("[data-node]"), el => [el.dataset.node, el.getBoundingClientRect()]));
  const colors = { comparison: "#976a36", decision: "#7659a0", lineage: "#197d87", scientific: "#2c7765", provenance: "#7c9087" };
  for (const relation of graphEdges()) {
    const from = positions.get(relation.from);
    const to = positions.get(relation.to);
    if (!from || !to) continue;
    const vertical = Math.abs(from.x - to.x) < 40 || window.innerWidth < 541;
    const forward = vertical ? from.y < to.y : from.x < to.x;
    const x1 = (vertical ? from.x + from.width / 2 : forward ? from.right : from.left) - rect.x;
    const y1 = (vertical ? forward ? from.bottom : from.top : from.y + from.height / 2) - rect.y;
    const x2 = (vertical ? to.x + to.width / 2 : forward ? to.left : to.right) - rect.x;
    const y2 = (vertical ? forward ? to.top : to.bottom : to.y + to.height / 2) - rect.y;
    const mx = (x1 + x2) / 2;
    const my = (y1 + y2) / 2;
    const emphasized = relation.from === selectedNode || relation.to === selectedNode;
    context.beginPath();
    context.lineWidth = emphasized ? 2.2 : 1.2;
    context.strokeStyle = colors[relation.kind] || "#64776c";
    context.globalAlpha = emphasized ? 1 : .62;
    context.setLineDash(relation.kind === "comparison" || relation.kind === "provenance" ? [4, 4] : []);
    context.moveTo(x1, y1);
    if (vertical) context.bezierCurveTo(x1, my, x2, my, x2, y2);
    else context.bezierCurveTo(mx, y1, mx, y2, x2, y2);
    context.stroke();
    const angle = vertical ? (forward ? Math.PI / 2 : -Math.PI / 2) : (forward ? 0 : Math.PI);
    context.setLineDash([]);
    context.beginPath();
    context.moveTo(x2 - 6 * Math.cos(angle - .55), y2 - 6 * Math.sin(angle - .55));
    context.lineTo(x2, y2);
    context.lineTo(x2 - 6 * Math.cos(angle + .55), y2 - 6 * Math.sin(angle + .55));
    context.stroke();
  }
}

function openCase(id) {
  activeCase = cases.get(id);
  const header = named("case-header");
  const title = element("div");
  title.append(element("h2", activeCase.question), element("p", activeCase.finding));
  header.replaceChildren(title, metrics(activeCase.metrics));
  for (const button of named("case-list").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.case === id));
  }
  const layers = named("layers");
  layers.replaceChildren();
  for (const layer of activeCase.layers) {
    const column = element("div", undefined, "layer");
    for (const nodeId of layer) {
      const n = nodes.get(nodeId);
      const button = element("button", undefined, "graph-node");
      button.type = "button";
      button.dataset.node = nodeId;
      button.dataset.type = n.type;
      button.append(element("span", labels[n.type], "node-type"), element("span", n.label, "node-label"));
      button.addEventListener("click", () => detail(nodeId));
      column.append(button);
    }
    layers.append(column);
  }
  const relations = graphEdges();
  named("graph-count").textContent = format.format(activeCase.layers.flat().length) + " nodes · " + relations.length + " directed edges";
  named("relation-list").replaceChildren(...relations.map(e => {
    return element("li", nodes.get(e.from).label + " → " + pathLabel(e.relation) + " → " + nodes.get(e.to).label +
      (e.explanation ? ". " + e.explanation : ""));
  }));
  detail(activeCase.claim);
}

function releaseDetail(id) {
  activeRelease = id;
  const release = releases.get(id);
  const box = named("release-details");
  box.replaceChildren(element("span", family[release.family], "inspector-type"), element("h3", release.label));
  box.append(pairs([
    ["Marker status", release.sealed ? "Recorded release" : "Unsealed graph snapshot"],
    ["Recorded date", release.date ? release.date.slice(0, 10) : "Date unavailable"],
    ...Object.entries(release.counts).map(([label, val]) => [pathLabel(label), format.format(val)]),
  ]));
  if (release.parent) {
    const button = element("button", "Open parent release", "release-jump");
    button.type = "button";
    button.addEventListener("click", () => releaseDetail(release.parent));
    box.append(element("p", "Parent " + releases.get(release.parent).label), button,
      pairs([["Lineage basis", release.parent_basis]]));
  }
  if (atlas.history.snapshots.some(snapshot => snapshot.id === id)) {
    box.append(anchor("Download and restore this SQLite snapshot", "history.md"));
  }
  box.append(fullGraphLink("release", id, "Explore provenance in the full graph"), element("code", release.id));
  for (const button of named("release-list").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", String(button.dataset.release === id));
  }
}

function filterReleases() {
  const search = named("release-search").value.trim().toLowerCase();
  const kind = named("release-family").value;
  const showing = atlas.release_catalog.releases.filter(x => (!kind || x.family === kind) &&
    (x.id + " " + x.label + " " + (x.date || "")).toLowerCase().includes(search));
  named("release-count").textContent = showing.length + " of " + releases.size + " versions";
  const rows = showing.map(release => {
    const row = element("tr");
    const cell = element("td");
    const button = element("button", release.label);
    button.type = "button";
    button.dataset.release = release.id;
    button.setAttribute("aria-pressed", String(activeRelease === release.id));
    button.addEventListener("click", () => releaseDetail(release.id));
    cell.append(button);
    row.append(cell, element("td", family[release.family]), element("td", release.date ? release.date.slice(0, 10) : "—"));
    return row;
  });
  named("release-list").replaceChildren(...rows);
}

function releaseBase() {
  const repo = "evolution-evidence-atlas";
  const owner = location.hostname.match(/^([a-z0-9][a-z0-9-]{0,38})\.github\.io$/i);
  return location.protocol === "https:" && owner && location.pathname.split("/")[1] === repo
    ? "https://github.com/" + owner[1] + "/" + repo + "/releases"
    : "";
}

function renderFullGraph() {
  const full = atlas.full_graph;
  const {nodes, edges} = full.counts;
  named("full-graph-counts").textContent =
    format.format(nodes) + " nodes and " + format.format(edges) +
    " directed edges, with the link and evidence tables in a companion database.";
  const release = releaseBase();
  const assets = new Map(full.assets.map(asset => [asset.name, asset]));
  for (const item of document.querySelectorAll("[data-full-asset]")) {
    const name = item.dataset.fullAsset;
    if (release) {
      item.replaceChildren(anchor(item.textContent.trim(), release + "/download/" + full.tag + "/" + encodeURIComponent(name)));
    }
    const asset = assets.get(name);
    if (asset) item.append(document.createTextNode(" (" + format.format(asset.bytes / 1048576) + " MiB)"));
  }
  if (release) {
    named("full-graph-note").replaceChildren("Assets for ", anchor("release " + full.tag, release + "/tag/" + full.tag), ".");
  }
}

function renderHistory() {
  const history = atlas.history;
  const release = releaseBase();
  named("history-summary").textContent = format.format(history.snapshots.length) + " restorable SQLite snapshots and " +
    format.format(history.evidence.registered_and_named_files) + " evidence files and graph companions.";
  const files = [{name: "atlas-history-manifest.json"}, ...history.assets, ...history.parts];
  for (const {name, bytes} of files) {
    const item = element("li");
    item.append(release ? anchor(name, release + "/download/" + history.tag + "/" + encodeURIComponent(name)) :
      element("code", name));
    if (bytes) item.append(" (" + new Intl.NumberFormat(undefined, {maximumFractionDigits: 1}).format(bytes / 1048576) + " MiB)");
    named("history-assets").append(item);
  }
  function filter() {
    const term = named("snapshot-search").value.trim().toLowerCase();
    const rows = history.snapshots.filter(row => (row.id + " " + row.family).toLowerCase().includes(term));
    named("snapshot-rows").replaceChildren(...rows.map(row => {
      const link = element("tr");
      link.append(element("td", row.id), element("td", format.format(row.nodes)),
        element("td", format.format(row.edges)));
      return link;
    }));
  }
  named("snapshot-search").addEventListener("input", filter);
  filter();
}

for (const c of atlas.cases) {
  const button = element("button", c.label);
  button.type = "button";
  button.dataset.case = c.id;
  button.addEventListener("click", () => openCase(c.id));
  named("case-list").append(button);
}
for (const button of document.querySelectorAll("[data-panel]")) {
  button.addEventListener("click", () => {
    for (const other of document.querySelectorAll("[data-panel]")) {
      other.setAttribute("aria-pressed", String(other === button));
      named(other.dataset.panel).hidden = other !== button;
    }
    requestAnimationFrame(paint);
  });
}
named("release-search").addEventListener("input", filterReleases);
named("release-family").addEventListener("change", filterReleases);
for (const [value, label] of [[releases.size, "version records"], [atlas.cases.length, "evidence cases"], [evidence.size, "source-located records"]]) {
  const item = element("span");
  item.append(element("strong", format.format(value)), document.createTextNode(label));
  named("summary").append(item);
}
named("coverage-note").textContent = atlas.scope.display_note;
renderFullGraph();
renderHistory();
openCase(activeCase.id);
filterReleases();
releaseDetail(activeRelease);
new ResizeObserver(paint).observe(named("graph"));
