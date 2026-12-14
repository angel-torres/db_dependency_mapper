import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { test } from "node:test";
import { buildGraph, parseSqlFile } from "../static/demo-parser.mjs";

test("sample SQL produces the expected lineage, reports, and clutter", async () => {
  const names = (await readdir(new URL("../sample_sql/", import.meta.url))).filter(name => name.endsWith(".sql"));
  const files = await Promise.all(names.map(async name => ({
    name,
    text: await readFile(new URL(`../sample_sql/${name}`, import.meta.url), "utf8"),
  })));
  const graph = buildGraph(files);
  const edges = graph.edges.map(edge => `${edge.source} -> ${edge.target}`);
  assert.ok(edges.includes("raw_orders -> stg_customer_orders"));
  assert.ok(edges.includes("stg_customer_orders -> rpt_quarterly_revenue"));
  assert.ok(edges.includes("dbo.raw_orders -> dbo.usp_load_daily_sales_summary"));
  assert.ok(edges.includes("dbo.usp_load_daily_sales_summary -> dbo.fact_daily_sales"));
  assert.ok(!graph.nodes.some(node => node.id.startsWith("cte_")));
  assert.equal(graph.nodes.find(node => node.id === "rpt_quarterly_revenue").type, "REPORT");
  assert.ok(graph.clutter_items.includes("v_deprecated_regional_check"));
  assert.ok(!graph.clutter_items.includes("rpt_quarterly_revenue"));
});

test("parses CTEs, quoted identifiers, temporary tables, and DML targets", () => {
  const objects = parseSqlFile("work.sql", `
    CREATE OR ALTER PROC [dbo].[load_data] AS
    WITH first_cte AS (SELECT * FROM [dbo].[source]),
         second_cte AS (SELECT * FROM first_cte JOIN #temp t ON 1=1)
    INSERT INTO "dbo"."target" SELECT * FROM second_cte;
    GO
  `);
  assert.deepEqual(objects.find(object => object.name === "dbo.load_data").sources, ["dbo.source"]);
  assert.deepEqual(objects.find(object => object.name === "dbo.target").sources, ["dbo.load_data", "dbo.source"]);
  assert.ok(!objects.some(object => object.name === "#temp"));
});

test("merges files and registers external sources", () => {
  const graph = buildGraph([
    { name: "b.sql", text: "INSERT INTO dest SELECT * FROM external_source;" },
    { name: "a.sql", text: "CREATE VIEW dest AS SELECT * FROM other_source;" },
  ]);
  assert.equal(graph.nodes.find(node => node.id === "dest").type, "VIEW");
  assert.equal(graph.nodes.find(node => node.id === "external_source").type, "EXTERNAL_TABLE");
  assert.deepEqual(graph.edges.map(edge => edge.source).sort(), ["external_source", "other_source"]);
});
