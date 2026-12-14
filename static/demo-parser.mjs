const IDENT_PART = String.raw`(?:\[[^\]]+\]|"[^"]+"|` + '`[^`]+`' + String.raw`|[a-zA-Z_#][a-zA-Z0-9_$#]*)`;
const FULL_IDENT = String.raw`${IDENT_PART}(?:\s*\.\s*${IDENT_PART}){0,2}`;
const pattern = (source, flags = "gi") => new RegExp(source, flags);
const DDL = String.raw`CREATE\s+(?:OR\s+(?:ALTER|REPLACE)\s+)?(?:MATERIALIZED\s+)?(?<type>TABLE|VIEW|PROC(?:EDURE)?|FUNCTION)\s+(?:IF\s+NOT\s+EXISTS\s+)?(?<name>${FULL_IDENT})`;
const SOURCE = String.raw`\b(?:FROM|JOIN)\s+(?<name>${FULL_IDENT})`;
const CTE = String.raw`\bWITH\s+(?:RECURSIVE\s+)?(?<name>${IDENT_PART})\s*(?:\([^)]*\))?\s+AS\s*\(`;
const NEXT_CTE = String.raw`^\s*,\s*(?<name>${IDENT_PART})\s*(?:\([^)]*\))?\s+AS\s*\(`;
const DML = [
  String.raw`\bINSERT\s+(?:INTO\s+)?(?<name>${FULL_IDENT})`,
  String.raw`\bMERGE\s+(?:INTO\s+)?(?<name>${FULL_IDENT})`,
  String.raw`\bSELECT\b[\s\S]*?\bINTO\s+(?<name>${FULL_IDENT})\s+FROM\b`,
];
const UPDATE = String.raw`\bUPDATE\s+${FULL_IDENT}\s+SET\b[\s\S]*?\bFROM\s+(?<name>${FULL_IDENT})`;
const IGNORED = new Set(["select", "values", "unnest", "openjson", "openxml", "freetexttable", "containstable"]);

function normalize(name) {
  return name.split(".").map(part => part.trim().replace(/^\[([^\]]+)\]$|^"([^"]+)"$|^`([^`]+)`$/g, (_, a, b, c) => a || b || c).trim().toLowerCase()).join(".");
}

function isTemporary(name) {
  return /^[#@]/.test(name.split(".").at(-1));
}

function cteNames(statement) {
  const names = new Set();
  let match = pattern(CTE, "i").exec(statement);
  if (!match) return names;
  names.add(normalize(match.groups.name));
  let pos = match.index + match[0].length - 1;
  while (statement[pos] === "(") {
    let depth = 0;
    do {
      if (statement[pos] === "(") depth++;
      if (statement[pos] === ")") depth--;
      pos++;
    } while (pos < statement.length && depth > 0);
    match = pattern(NEXT_CTE, "i").exec(statement.slice(pos));
    if (!match) break;
    names.add(normalize(match.groups.name));
    pos += match[0].length - 1;
  }
  return names;
}

function sources(sql, excluded) {
  const result = new Set();
  for (const match of sql.matchAll(pattern(SOURCE))) {
    const name = normalize(match.groups.name);
    if (!IGNORED.has(name) && !excluded.has(name) && !isTemporary(name)) result.add(name);
  }
  return result;
}

function classify(name, type, filename) {
  const leaf = name.split(".").at(-1);
  if (leaf.startsWith("rpt_") || leaf.startsWith("vw_rpt") || filename.split("/").at(-1).toLowerCase().includes("report") || leaf.includes("rpt")) return "REPORT";
  return type === "PROC" ? "PROCEDURE" : type;
}

export function parseSqlFile(filename, sql) {
  const aggregated = new Map();
  function register(name, type, upstream) {
    if (isTemporary(name)) return;
    type = classify(name, type, filename);
    if (!aggregated.has(name)) aggregated.set(name, { name, type, file: filename, sources: new Set() });
    const object = aggregated.get(name);
    if (type === "REPORT" || object.type === "TABLE") object.type = type;
    for (const source of upstream) if (source !== name) object.sources.add(source);
  }
  function registerDml(statement, upstream) {
    for (const expression of DML) {
      for (const match of statement.matchAll(pattern(expression))) register(normalize(match.groups.name), "TABLE", upstream);
    }
    const update = pattern(UPDATE, "i").exec(statement);
    if (update) register(normalize(update.groups.name), "TABLE", upstream);
  }

  const cleaned = sql.replace(/--[^\r\n]*|\/\*[\s\S]*?\*\//g, " ");
  for (const batch of cleaned.split(/^\s*GO\s*$/gim).filter(part => part.trim())) {
    const ddl = pattern(DDL, "i").exec(batch);
    const statements = batch.split(";").map(part => part.trim()).filter(Boolean);
    if (ddl && ["PROC", "PROCEDURE", "FUNCTION"].includes(ddl.groups.type.toUpperCase())) {
      const name = normalize(ddl.groups.name);
      const excluded = new Set([name]);
      for (const statement of statements) for (const cte of cteNames(statement)) excluded.add(cte);
      register(name, ddl.groups.type.toUpperCase(), sources(batch, excluded));
      for (const statement of statements) {
        const upstream = sources(statement, cteNames(statement));
        upstream.add(name);
        registerDml(statement, upstream);
      }
    } else {
      for (const statement of statements) {
        const excluded = cteNames(statement);
        const target = pattern(DDL, "i").exec(statement);
        if (target) {
          const name = normalize(target.groups.name);
          excluded.add(name);
          register(name, target.groups.type.toUpperCase(), sources(statement, excluded));
        } else {
          registerDml(statement, sources(statement, excluded));
        }
      }
    }
  }
  return [...aggregated.values()].map(object => ({ ...object, sources: [...object.sources].sort() }));
}

export function buildGraph(files) {
  const objects = new Map();
  for (const file of [...files].sort((a, b) => a.name < b.name ? -1 : a.name > b.name ? 1 : 0)) {
    for (const object of parseSqlFile(file.name, file.text)) {
      if (!objects.has(object.name)) {
        objects.set(object.name, { ...object, sources: new Set(object.sources) });
      } else {
        const existing = objects.get(object.name);
        if (["VIEW", "PROCEDURE", "FUNCTION", "REPORT"].includes(object.type)) {
          existing.type = object.type;
          existing.file = object.file;
        }
        for (const source of object.sources) existing.sources.add(source);
      }
    }
  }
  const nodes = new Map([...objects].map(([name, object]) => [name, { id: name, type: object.type, file: object.file }]));
  const edges = [];
  for (const object of objects.values()) {
    for (const source of object.sources) {
      if (!nodes.has(source)) nodes.set(source, { id: source, type: "EXTERNAL_TABLE", file: "untracked" });
      edges.push({ source, target: object.name });
    }
  }
  const hasConsumers = new Set(edges.map(edge => edge.source));
  for (const node of nodes.values()) node.is_clutter = !hasConsumers.has(node.id) && node.type !== "REPORT";
  return { nodes: [...nodes.values()], edges, clutter_items: [...nodes.values()].filter(node => node.is_clutter).map(node => node.id).sort() };
}
