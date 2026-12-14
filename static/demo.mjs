import { buildGraph } from "./demo-parser.mjs";

const sampleFiles = [
  "01_raw_tables.sql",
  "02_staging_views.sql",
  "03_exec_reports.sql",
  "04_legacy_clutter.sql",
  "05_tsql_etl_proc.sql",
];
const status = document.getElementById("status");
const input = document.getElementById("sqlFiles");
let cy;
let requestId = 0;

function listItems(list, values, emptyMessage) {
  list.replaceChildren();
  for (const value of values) {
    const item = document.createElement("li");
    const code = document.createElement("code");
    code.textContent = value;
    item.append(code);
    list.append(item);
  }
  if (!values.length) {
    const item = document.createElement("li");
    item.textContent = emptyMessage;
    list.append(item);
  }
}

function clearSelection() {
  if (cy) cy.elements().removeClass("selected-target downstream-impact upstream-source impacted-edge faded");
  const panel = document.getElementById("impactPanel");
  const heading = document.createElement("h2");
  heading.textContent = "Impact Analysis";
  const message = document.createElement("p");
  message.textContent = "Click any node in the graph to simulate editing or dropping it.";
  panel.replaceChildren(heading, message);
}

function inspectImpact(target) {
  const downstream = target.successors().nodes().not(target);
  const upstream = target.predecessors().nodes().not(target);
  const downstreamIds = downstream.map(node => node.id()).sort();
  const brokenReports = downstream.filter(node => node.data("type") === "REPORT").map(node => node.id()).sort();
  cy.elements().removeClass("selected-target downstream-impact upstream-source impacted-edge faded").addClass("faded");
  target.successors().edges().removeClass("faded").addClass("impacted-edge");
  target.predecessors().edges().removeClass("faded");
  upstream.removeClass("faded").addClass("upstream-source");
  downstream.removeClass("faded").addClass("downstream-impact");
  target.removeClass("faded").addClass("selected-target");

  const panel = document.getElementById("impactPanel");
  const heading = document.createElement("h2");
  heading.textContent = `Blast Radius: ${target.id()}`;
  const count = document.createElement("p");
  count.textContent = `Total Downstream Objects: ${downstreamIds.length}`;
  const reportHeading = document.createElement("p");
  reportHeading.textContent = `Reports Broken (${brokenReports.length}):`;
  const reportList = document.createElement("ul");
  listItems(reportList, brokenReports, "None");
  const downstreamHeading = document.createElement("p");
  downstreamHeading.textContent = "All Downstream Dependents:";
  const downstreamList = document.createElement("ul");
  listItems(downstreamList, downstreamIds, "None");
  panel.replaceChildren(heading, count, reportHeading, reportList, downstreamHeading, downstreamList);
}

function render(files) {
  if (typeof cytoscape !== "function" || typeof dagre === "undefined" || typeof cytoscapeDagre === "undefined") {
    throw new Error("Graph libraries could not be loaded. Check your connection and reload.");
  }
  const data = buildGraph(files);
  const elements = [
    ...data.nodes.map(node => ({ data: { ...node, label: `${node.id}\n[${node.type}]` } })),
    ...data.edges.map(edge => ({ data: edge })),
  ];
  if (cy) cy.destroy();
  cy = cytoscape({
    container: document.getElementById("cy"),
    elements,
    layout: { name: "dagre", rankDir: "LR", nodeSep: 50, rankSep: 120 },
    style: [
      { selector: "node", style: { label: "data(label)", "text-wrap": "wrap", "text-valign": "center", "text-halign": "center", color: "#f8fafc", "font-size": "11px", width: "150px", height: "46px", shape: "round-rectangle", "background-color": "#38bdf8", "border-width": 2, "border-color": "#0f172a" } },
      { selector: 'node[type="VIEW"]', style: { "background-color": "#7c3aed" } },
      { selector: 'node[type="REPORT"]', style: { "background-color": "#059669" } },
      { selector: "node[?is_clutter]", style: { "background-color": "#475569", "border-style": "dashed", "border-color": "#94a3b8" } },
      { selector: "edge", style: { width: 2, "line-color": "#475569", "target-arrow-color": "#475569", "target-arrow-shape": "triangle", "curve-style": "bezier" } },
      { selector: ".selected-target", style: { "border-width": 4, "border-color": "#facc15" } },
      { selector: ".downstream-impact", style: { "background-color": "#dc2626", "border-color": "#fca5a5" } },
      { selector: ".upstream-source", style: { "background-color": "#0284c7", "border-color": "#bae6fd" } },
      { selector: ".impacted-edge", style: { "line-color": "#ef4444", "target-arrow-color": "#ef4444", width: 3 } },
      { selector: ".faded", style: { opacity: 0.2 } },
    ],
  });
  cy.on("tap", "node", event => inspectImpact(event.target));
  cy.on("tap", event => { if (event.target === cy) clearSelection(); });
  listItems(document.getElementById("clutterList"), data.clutter_items, "No unused objects found.");
  clearSelection();
  return data.nodes.length;
}

async function loadFiles(loader, label) {
  const current = ++requestId;
  status.textContent = `Loading ${label}...`;
  try {
    const files = await loader();
    if (current !== requestId) return;
    const count = render(files);
    status.textContent = `Analyzed ${files.length} SQL file(s): ${count} objects.`;
  } catch (error) {
    if (current !== requestId) return;
    console.error(error);
    status.textContent = `Unable to load ${label}: ${error.message}`;
  }
}

function loadSamples() {
  input.value = "";
  loadFiles(() => Promise.all(sampleFiles.map(async name => {
    const response = await fetch(`sample_sql/${name}`);
    if (!response.ok) throw new Error(`${name}: HTTP ${response.status}`);
    return { name, text: await response.text() };
  })), "sample SQL");
}

input.addEventListener("change", () => {
  const files = [...input.files];
  if (!files.length) return;
  loadFiles(() => Promise.all(files.map(async file => ({ name: file.name, text: await file.text() }))), "selected SQL files");
});
document.getElementById("loadSamples").addEventListener("click", loadSamples);
loadSamples();
