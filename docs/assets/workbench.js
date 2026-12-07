"use strict";

const byId = id => document.getElementById(id);
const format = new Intl.NumberFormat();
const show = value => value == null || value === "" ? "—" :
  typeof value === "number" ? format.format(value) : String(value);
const label = key => key.replaceAll("_", " ");
const local = location.protocol === "http:" && location.hostname === "127.0.0.1";
let meta, activeNode, activeOverlay, activeTab = "graph";
let browseFilters = {}, registerFilters = {};
const requestCounts = {};

function element(tag, ...children) {
  const node = document.createElement(tag);
  node.append(...children);
  return node;
}

function button(title, click, style = "") {
  const node = element("button", title);
  node.type = "button";
  if (style) node.className = style;
  node.addEventListener("click", () => run(click));
  return node;
}

function nodeLink(id) {
  return button(id, () => selectNode(id, true), "link");
}

function evidenceId(id) {
  return /^n[0-9a-f]{32}$/.test(id ?? "") ? nodeLink(id) : show(id);
}

function external(raw) {
  if (typeof raw === "string" && raw.startsWith("https://")) {
    const link = element("a", raw);
    link.href = raw;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    return link;
  }
  return show(raw);
}

function facts(items) {
  return element("dl", ...items.flatMap(([key, value]) => [
    element("dt", key), element("dd", value instanceof Node ? value : show(value))
  ]));
}

function table(target, columns, rows, empty) {
  if (!rows.length) {
    target.replaceChildren(element("p", empty));
    return;
  }
  const headings = columns.map(([name]) => {
    const cell = element("th", name);
    cell.scope = "col";
    return cell;
  });
  const body = rows.map(row => element("tr", ...columns.map(([, field]) => {
    const value = typeof field === "function" ? field(row) : row[field];
    return element("td", value instanceof Node ? value : show(value));
  })));
  const frame = element("div", element("table", element("thead", element("tr", ...headings)),
    element("tbody", ...body)));
  frame.className = "table-frame";
  frame.tabIndex = 0;
  frame.setAttribute("role", "region");
  frame.setAttribute("aria-label", target.dataset.label || target.id || "Record table");
  target.replaceChildren(frame);
}

function details(title, content) {
  return element("details", element("summary", title), content);
}

function choiceList(id, options, placeholder) {
  const menu = byId(id);
  menu.replaceChildren();
  if (placeholder) menu.append(new Option(placeholder, ""));
  menu.append(...options.map(([id, label]) => new Option(label, id)));
}

function more(target, cursor, next) {
  if (cursor != null) target.append(button("Next page", () => next(cursor)));
}

async function api(name, args = {}) {
  const query = new URLSearchParams(args);
  const response = await fetch("/api/" + name + "?" + query);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed");
  return result;
}

function run(action) {
  const error = byId("error");
  error.hidden = true;
  return Promise.resolve().then(action).catch(err => {
    error.textContent = err.message;
    error.hidden = false;
  });
}

async function latest(key, name, args, render) {
  const token = requestCounts[key] = (requestCounts[key] || 0) + 1;
  const data = await api(name, args);
  if (requestCounts[key] === token) return render(data);
}

function tab(name) {
  activeTab = name;
  for (const control of document.querySelectorAll("[data-tab]")) {
    const selected = control.dataset.tab === name;
    byId(control.dataset.tab).hidden = !selected;
    control.setAttribute("aria-pressed", String(selected));
  }
}

function setLocation(key, value) {
  const hash = new URLSearchParams({[key]: value});
  history.replaceState(null, "", "#" + hash);
}

function downloadReceipt(data) {
  const payload = {release: meta.tag, checkpoint: meta.checkpoint, ...data};
  const url = URL.createObjectURL(new Blob([JSON.stringify(payload, null, 2)],
    {type: "application/json"}));
  const link = element("a");
  link.href = url;
  link.download = "atlas-trace-" + data.node.id + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function recordGroup(title, rows) {
  if (!rows.length) return null;
  return details(title + " (" + show(rows.length) + ")", element("div", ...rows.map(row =>
    facts(Object.entries(row).map(([key, value]) => [label(key), evidenceId(value)])))));
}

function witnessGroup(rows) {
  if (!rows.length) return null;
  return details("Source witnesses (" + show(rows.length) + ")", element("div", ...rows.map(row =>
    facts([["Record", evidenceId(row.record_id)], ["Coordinates", row.coordinates],
      ["Public citation", external(row.public_url)]]))));
}

function caseGroup(record) {
  const located = record.locator;
  const summary = element("div", element("h3", record.label), element("p", record.observation),
    facts([["Case ID", record.id], ["Case evidence role", label(record.role)], ["Locator", located.reference],
      ["Physical PDF pages", located.physical_pages.join(", ")], ["Printed pages", located.printed_pages.join(", ")],
      ["Measured unit", record.measured_unit], ["Inference unit", record.inference_unit]]));
  if (record.limits.length) summary.append(details("Scope limits", element("ul",
    ...record.limits.map(limit => element("li", limit)))));
  return summary;
}

function pathGroup(steps) {
  const byCategory = new Map();
  for (const step of steps) {
    if (!byCategory.has(step.category)) byCategory.set(step.category, []);
    byCategory.get(step.category).push(step);
  }
  return element("div", ...Array.from(byCategory, ([category, path]) => element("section",
    element("h4", category), Object.assign(element("ol", ...path.map(step => element("li",
      evidenceId(step.source_node), " ", element("strong", step.relation), " → ",
      evidenceId(step.target_node)))), {className: "path"}))));
}

function selectNode(id, focus = false, caseContext = null) {
  return latest("node", "node", {id}, async data => {
    activeNode = id;
    requestCounts.comparison = (requestCounts.comparison || 0) + 1;
    tab("graph");
    setLocation(caseContext ? "ref" : "node", caseContext ? caseContext.id : id);
    const {node, source, witness, assertion_route: routes, path_steps: steps} = data;
    const heading = element("h2", node.type);
    heading.tabIndex = -1;
    const panel = byId("node");
    const route = routes[0];
    panel.replaceChildren(heading, facts([["Node ID", node.id], ["Collection", node.collection],
      ["Source ID", node.source_id ? button(node.source_id, () => resolve(node.source_id), "link") : ""]]));
    for (const item of source) {
      panel.append(facts([["DOI", item.doi], ["Source URL", external(item.url)],
        ["Expanded PDF pages", item.expanded_pdf_pages]]));
    }
    if (caseContext) panel.append(caseGroup(caseContext));
    if (route) {
      panel.append(element("h3", "Recorded evidence route"), facts([["Role", route.role],
        ["State", route.state], ["Direct endpoints", route.direct_endpoints],
        ["Reachable endpoints", route.reachable_endpoints],
        ["Assessed coordinate endpoints", route.assessed_coordinate_endpoints]]));
      if (steps.length) panel.append(pathGroup(steps));
    }
    for (const group of [
      witnessGroup(witness), recordGroup("Baseline evidence links", data.baseline_evidence),
      recordGroup("Continuation links", data.continuation_link),
      recordGroup("Artifact records", data.artifact_records)
    ]) {
      if (group) panel.append(group);
    }
    panel.append(button("Download node receipt", () => downloadReceipt(
      caseContext ? {...data, case_context: caseContext} : data)));
    byId("compare").hidden = !route;
    byId("comparison").replaceChildren();
    byId("neighbors").hidden = false;
    if (focus) heading.focus();
    await edges();
  });
}

async function resolve(ref) {
  const output = byId("matches");
  output.replaceChildren();
  return latest("resolve", "resolve", {ref: ref.trim()}, data => {
    if (data.id) return selectNode(data.id, true, data.case_context);
    output.append(element("p", "Multiple source records share this identifier. Choose a collection."),
      element("ul", ...data.matches.map(row => element("li", row.collection + " ", nodeLink(row.id)))));
  });
}

function browse(after = 0) {
  return latest("browse", "browse", {...browseFilters, after}, data => {
    const target = byId("nodes");
    target.replaceChildren(data.rows.length ? element("ul", ...data.rows.map(row =>
      element("li", nodeLink(row.id), element("div", row.type + (row.collection ? " · " + row.collection : ""))))) :
      element("p", "No nodes match these filters."));
    more(target, data.next, browse);
  });
}

function edges(after = 0) {
  if (!activeNode) return;
  const id = activeNode;
  const direction = byId("direction").value;
  const kind = byId("edge-kind").value;
  return latest("edges", "edges", {id, direction, kind, after}, data => {
    const target = byId("edges");
    table(target, [[direction === "out" ? "Target" : "Source", row => nodeLink(row.neighbor)],
      ["Relation", "relation"], ["Kind", "kind"],
      ["Edge ID", "id"], ["Evidence references", row => row.evidence.length ?
        element("ul", ...row.evidence.map(item => element("li",
          evidenceId(item.evidence_id), details("Link record", facts([["Occurrence", item.ordinal],
            ["Link ID", evidenceId(item.evidence_link_id)]]))))) : "—"]],
    data.rows, "No edges in this direction match the filter.");
    more(target, data.next, edges);
  });
}

function coverage(after = 0) {
  return latest("coverage", "coverage", {state: byId("state").value, after}, data => {
    const state = byId("state").value;
    choiceList("state", data.states.map(row => [row.state, row.state + " (" + show(row.records) + ")"]), "All route states");
    byId("state").value = state;
    const target = byId("routes");
    table(target, [["Assertion", row => nodeLink(row.node_id)], ["Role", "role"], ["State", "state"],
      ["Direct", "direct_endpoints"], ["Reachable", "reachable_endpoints"],
      ["Assessed coordinates", "assessed_coordinate_endpoints"]], data.rows, "No routes match this state.");
    more(target, data.next, coverage);
  });
}

function registry(after = 0) {
  return latest("registry", "registry", {...registerFilters, after}, data => {
    const target = byId("registry-results");
    byId("registry-note").textContent = show(data.total) + " records in this register. Exact match fields are " +
      data.match_fields.map(label).join(", ") + ".";
    const columns = Object.keys(data.rows[0] || {}).filter(key => key !== "number")
      .map(key => [label(key), row => evidenceId(row[key])]);
    table(target, columns, data.rows, "No records match.");
    more(target, data.next, registry);
  });
}

function searchRegistry() {
  registerFilters = {table: byId("registry").value, ref: byId("registry-ref").value.trim()};
  return registry();
}

function release(id, after = 0) {
  if (!after) {
    byId("version").value = id;
    byId("overlay").replaceChildren();
    requestCounts.provenance = (requestCounts.provenance || 0) + 1;
  }
  return latest("release", "release", {id, after}, data => {
    tab("release");
    setLocation("release", id);
    const record = data.release;
    const versionLink = (id, title) => button(title, () => release(id), "link");
    const target = byId("release-details");
    if (!after) {
      target.replaceChildren(element("h3", record.label),
        facts([["Release ID", id], ["Family", record.family], ["Status", record.sealed ? "Sealed" : "Unsealed"],
          ["Recorded date", record.date], ["Parent", data.parent ? versionLink(data.parent.id, data.parent.label) : ""],
          ["Parent basis", record.parent_basis]]));
      if (data.lineage.length) target.append(details("Recorded ancestors", element("ol", ...data.lineage.map(row =>
        element("li", versionLink(row.id, row.label))))));
      const counts = Object.entries(record.counts);
      if (counts.length) target.append(details("Recorded inventory", facts(counts.map(([key, value]) => [label(key), value]))));
      const deltas = Object.entries(data.same_family_count_deltas);
      if (deltas.length) target.append(details("Inventory change from the parent in the same family",
        facts(deltas.map(([key, value]) => [label(key), value > 0 ? "+" + show(value) : show(value)]))));
      if (data.overlay_id) target.append(button("Browse provenance edges", () => provenance(data.overlay_id)));
      if (data.historical_database) {
        const link = element("a", "Restore this SQLite snapshot");
        link.href = "history.md";
        target.append(element("p", link), facts([["Database SHA-256", data.historical_database.sha256]]));
      }
    }
    const artifacts = byId("artifacts");
    const list = element("div");
    list.dataset.label = "Release artifact bindings";
    artifacts.replaceChildren(element("h3", "Artifact bindings"));
    if (data.availability.length) artifacts.append(facts(data.availability.map(row => [row.availability, row.records])));
    artifacts.append(list);
    table(list, [["Artifact record", row => evidenceId(row.workspace_record_id)], ["SHA-256", "digest"],
      ["Recorded bytes", "recorded_bytes"], ["Observed bytes", "observed_bytes"], ["Availability", "availability"]],
    data.rows, "No artifact bindings are recorded on this page.");
    more(artifacts, data.next, cursor => release(id, cursor));
  });
}

function provenance(id, after = 0) {
  activeOverlay = id;
  return latest("provenance", "provenance", {id, after}, data => {
    const target = byId("overlay");
    const jump = id => button(id, () => provenance(id), "link");
    const list = element("div");
    list.dataset.label = "Provenance edges";
    target.replaceChildren(element("h3", "Provenance edges"), facts([["Node ID", data.node.id], ["Type", data.node.type],
      ["Release ID", data.node.release_id && meta.releases.some(row => row.id === data.node.release_id) ?
        button(data.node.release_id, () => release(data.node.release_id), "link") : data.node.release_id],
      ["Artifact record", evidenceId(data.node.workspace_record_id)]]), list);
    table(list, [["Source", row => row.source === id ? row.source_type : jump(row.source)], ["Relation", "relation"],
      ["Target", row => row.target === id ? row.target_type : jump(row.target)]], data.rows,
    "No provenance edges are recorded on this page.");
    more(target, data.next, cursor => provenance(activeOverlay, cursor));
  });
}

function compare(right) {
  const left = activeNode;
  return latest("comparison", "compare", {left, right: right.trim()}, data => {
    const target = byId("comparison");
    target.replaceChildren(facts([["Current route", data.left.state],
      ["Second route", data.right.state], ["Shared recorded targets", data.shared_path_nodes.length]]));
    if (data.shared_path_nodes.length) target.append(element("ul", ...data.shared_path_nodes.map(row =>
      element("li", nodeLink(row.id)))));
  });
}

function submit(id, action) {
  byId(id).addEventListener("submit", event => {
    event.preventDefault();
    run(action);
  });
}

function change(id, action) {
  byId(id).addEventListener("change", () => run(action));
}

async function start() {
  meta = await api("meta");
  const counts = meta.counts;
  byId("metrics").replaceChildren(...[
    ["nodes", counts.nodes], ["directed edges", counts.edges], ["assertion routes", counts.assertion_routes],
    ["release records", meta.releases.length]
  ].map(([word, value]) => element("li", element("strong", show(value)), " " + word)));
  choiceList("node-type", meta.node_types.map(type => [type, type]), "All node types");
  choiceList("collection", meta.collections.map(name => [name, name]), "All collections");
  choiceList("edge-kind", meta.edge_kinds.map(kind => [kind, kind]), "All edge kinds");
  choiceList("case", meta.cases.map(row => [row.id, row.label]), "Choose an evidence record");
  choiceList("registry", Object.entries(meta.registers));
  choiceList("version", meta.releases.map(row => [row.id, row.label]));
  byId("version").value = meta.current;
  byId("offline").hidden = true;
  byId("workspace").hidden = false;
  byId("node").append(element("h2", "Trace a record"), element("p",
    "Choose a case, look up an identifier or browse the full node inventory."));
  for (const control of document.querySelectorAll("[data-tab]")) {
    control.addEventListener("click", () => run(() => {
      const destination = control.dataset.tab;
      if (destination === activeTab) return;
      tab(destination);
      if (destination === "coverage") return coverage();
      if (destination === "registers") return searchRegistry();
      if (destination === "release") return release(byId("version").value);
      if (activeNode) setLocation("node", activeNode);
    }));
  }
  change("case", () => byId("case").value && resolve(byId("case").value));
  change("direction", () => edges());
  change("edge-kind", () => edges());
  change("state", () => coverage());
  change("version", () => release(byId("version").value));
  change("registry", () => {
    byId("registry-ref").value = "";
    return searchRegistry();
  });
  submit("registry-form", searchRegistry);
  submit("resolve", () => resolve(byId("ref").value));
  submit("compare-form", () => compare(byId("other").value));
  submit("browse", () => {
    browseFilters = {type: byId("node-type").value, collection: byId("collection").value,
      source: byId("source").value.trim()};
    return browse();
  });
  const destination = new URLSearchParams(location.hash.slice(1));
  if (destination.has("node")) return selectNode(destination.get("node"));
  if (destination.has("ref")) return resolve(destination.get("ref"));
  if (destination.has("release")) return release(destination.get("release"));
}

if (local) {
  run(start);
} else if (location.hash) {
  const launch = byId("local-launch");
  launch.querySelector("a").hash = location.hash;
  launch.hidden = false;
}
