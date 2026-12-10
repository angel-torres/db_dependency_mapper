import re
from pathlib import Path
from typing import Any, Dict, List, Set

# Matches a single SQL identifier part: [bracketed], "quoted", `backticked`, or unquoted word
IDENT_PART = r"(?:\[[^\]]+\]|\"[^\"]+\"|`[^`]+`|[a-zA-Z_#][a-zA-Z0-9_$#]*)"
# Matches 1-to-3 part object names: table, schema.table, or db.schema.table
FULL_IDENT = rf"{IDENT_PART}(?:\s*\.\s*{IDENT_PART}){{0,2}}"

# DDL Object Creation: CREATE [OR ALTER / OR REPLACE] [MATERIALIZED] TABLE/VIEW/PROC/FUNCTION
DDL_TARGET_PATTERN = re.compile(
    rf"CREATE\s+(?:OR\s+(?:ALTER|REPLACE)\s+)?(?:MATERIALIZED\s+)?"
    rf"(?P<obj_type>TABLE|VIEW|PROC(?:EDURE)?|FUNCTION)\s+"
    rf"(?:IF\s+NOT\s+EXISTS\s+)?(?P<name>{FULL_IDENT})",
    re.IGNORECASE,
)

# DML Write Targets: INSERT [INTO], MERGE [INTO], UPDATE <target> ... FROM
DML_INSERT_PATTERN = re.compile(
    rf"\bINSERT\s+(?:INTO\s+)?(?P<name>{FULL_IDENT})",
    re.IGNORECASE,
)
DML_MERGE_PATTERN = re.compile(
    rf"\bMERGE\s+(?:INTO\s+)?(?P<name>{FULL_IDENT})",
    re.IGNORECASE,
)
DML_UPDATE_FROM_PATTERN = re.compile(
    rf"\bUPDATE\s+(?P<alias_or_table>{FULL_IDENT})\s+SET\b[\s\S]*?\bFROM\s+(?P<from_table>{FULL_IDENT})",
    re.IGNORECASE,
)
# SELECT ... INTO <new_table> FROM ...
SELECT_INTO_PATTERN = re.compile(
    rf"\bSELECT\b[\s\S]*?\bINTO\s+(?P<name>{FULL_IDENT})\s+FROM\b",
    re.IGNORECASE,
)

# Upstream Reads: FROM <obj> or JOIN <obj>
SOURCE_PATTERN = re.compile(
    rf"\b(?:FROM|JOIN)\s+(?P<name>{FULL_IDENT})",
    re.IGNORECASE,
)

# CTE Definitions: WITH [RECURSIVE] cte1 AS (...), cte2 AS (...)
CTE_HEADER_PATTERN = re.compile(
    rf"\bWITH\s+(?:RECURSIVE\s+)?(?P<first_cte>{IDENT_PART})\s*(?:\([^)]*\))?\s+AS\s*\(",
    re.IGNORECASE,
)
NEXT_CTE_PATTERN = re.compile(
    rf"^\s*,\s*(?P<next_cte>{IDENT_PART})\s*(?:\([^)]*\))?\s+AS\s*\(",
    re.IGNORECASE,
)

# Strip SQL comments and T-SQL batch separators
COMMENT_PATTERN = re.compile(r"(--[^\r\n]*|/\*[\s\S]*?\*/)")
GO_BATCH_PATTERN = re.compile(r"^\s*GO\s*(?:--.*)?$", re.IGNORECASE | re.MULTILINE)

# SQL keywords that can appear right after FROM/JOIN in edge cases (e.g., subqueries, lateral)
IGNORED_KEYWORDS = {
    "select",
    "values",
    "unnest",
    "openjson",
    "openxml",
    "freetexttable",
    "containstable",
}


def clean_sql(raw_sql: str) -> str:
    return re.sub(COMMENT_PATTERN, " ", raw_sql)


def normalize_identifier(raw_name: str) -> str:
    """Normalize [dbo].[My_Table] -> dbo.my_table."""
    parts = [p.strip() for p in raw_name.split(".")]
    cleaned_parts = []
    for part in parts:
        if (
            (part.startswith("[") and part.endswith("]"))
            or (part.startswith('"') and part.endswith('"'))
            or (part.startswith("`") and part.endswith("`"))
        ):
            part = part[1:-1]
        cleaned_parts.append(part.strip().lower())
    return ".".join(cleaned_parts)


def is_temp_or_table_var(norm_name: str) -> bool:
    """Ignore T-SQL local table variables (@tbl) and local/global temp tables (#tbl, ##tbl)."""
    leaf = norm_name.split(".")[-1]
    return leaf.startswith("@") or leaf.startswith("#")


def extract_cte_names(stmt: str) -> Set[str]:
    """Walk balanced parentheses starting at WITH ... AS ( to collect all CTE names."""
    ctes: Set[str] = set()
    match = CTE_HEADER_PATTERN.search(stmt)
    if not match:
        return ctes

    ctes.add(normalize_identifier(match.group("first_cte")))
    pos = match.end() - 1  # Position at opening '(' of first CTE

    while pos < len(stmt):
        if stmt[pos] != "(":
            break
        depth = 0
        while pos < len(stmt):
            ch = stmt[pos]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    pos += 1
                    break
            pos += 1

        # Check if another CTE follows after closing ')' via ", next_cte AS ("
        next_match = NEXT_CTE_PATTERN.match(stmt[pos:])
        if not next_match:
            break
        ctes.add(normalize_identifier(next_match.group("next_cte")))
        pos += next_match.end() - 1  # Position at opening '(' of next CTE

    return ctes


def extract_sources(sql_block: str, excluded_names: Set[str]) -> Set[str]:
    """Extract all upstream FROM/JOIN table/view names, filtering CTEs and temp objects."""
    sources: Set[str] = set()
    for match in SOURCE_PATTERN.finditer(sql_block):
        src_name = normalize_identifier(match.group("name"))
        if (
            not src_name
            or src_name in IGNORED_KEYWORDS
            or src_name in excluded_names
            or is_temp_or_table_var(src_name)
        ):
            continue
        sources.add(src_name)
    return sources


def classify_object_type(name: str, default_type: str, file_path: Path) -> str:
    leaf = name.split(".")[-1]
    if (
        leaf.startswith("rpt_")
        or leaf.startswith("vw_rpt")
        or "report" in file_path.name.lower()
        or "rpt" in leaf
    ):
        return "REPORT"
    if default_type == "PROC":
        return "PROCEDURE"
    return default_type


def parse_sql_file(file_path: Path) -> List[Dict[str, Any]]:
    raw_content = file_path.read_text(encoding="utf-8", errors="ignore")
    cleaned = clean_sql(raw_content)

    # Split T-SQL batches on standalone GO statements first
    batches = [b.strip() for b in GO_BATCH_PATTERN.split(cleaned) if b.strip()]
    aggregated: Dict[str, Dict[str, Any]] = {}

    def register_node(name: str, obj_type: str, sources: Set[str]) -> None:
        if is_temp_or_table_var(name):
            return
        resolved_type = classify_object_type(name, obj_type, file_path)
        if name not in aggregated:
            aggregated[name] = {
                "name": name,
                "type": resolved_type,
                "file": str(file_path),
                "sources": set(),
            }
        else:
            # Promote EXTERNAL/TABLE inference if explicit DDL/REPORT classification is seen
            if resolved_type == "REPORT" or aggregated[name]["type"] == "TABLE":
                aggregated[name]["type"] = resolved_type
        aggregated[name]["sources"].update(sources - {name})

    for batch in batches:
        # Check if the batch is a CREATE PROCEDURE / FUNCTION block
        ddl_match = DDL_TARGET_PATTERN.search(batch)
        if ddl_match and ddl_match.group("obj_type").upper() in {"PROC", "PROCEDURE", "FUNCTION"}:
            proc_name = normalize_identifier(ddl_match.group("name"))
            proc_type = ddl_match.group("obj_type").upper()

            # Collect all CTEs across statements inside the procedure
            batch_ctes: Set[str] = set()
            for stmt in batch.split(";"):
                batch_ctes.update(extract_cte_names(stmt))

            # All tables read inside the procedure are upstream sources of the procedure
            proc_sources = extract_sources(batch, batch_ctes | {proc_name})
            register_node(proc_name, proc_type, proc_sources)

            # Also trace any DML targets populated by the procedure (INSERT / MERGE / SELECT INTO)
            for stmt in [s.strip() for s in batch.split(";") if s.strip()]:
                stmt_ctes = extract_cte_names(stmt)
                stmt_sources = extract_sources(stmt, stmt_ctes) | {proc_name}
                _extract_dml_targets(stmt, stmt_sources, register_node)
            continue

        # Standard DDL/DML statements separated by semicolons
        statements = [s.strip() for s in batch.split(";") if s.strip()]
        for stmt in statements:
            ctes = extract_cte_names(stmt)
            stmt_ddl = DDL_TARGET_PATTERN.search(stmt)

            if stmt_ddl:
                obj_type = stmt_ddl.group("obj_type").upper()
                target_name = normalize_identifier(stmt_ddl.group("name"))
                sources = extract_sources(stmt, ctes | {target_name})
                register_node(target_name, obj_type, sources)
            else:
                sources = extract_sources(stmt, ctes)
                _extract_dml_targets(stmt, sources, register_node)

    return [
        {
            "name": item["name"],
            "type": item["type"],
            "file": item["file"],
            "sources": sorted(item["sources"]),
        }
        for item in aggregated.values()
    ]


def _extract_dml_targets(stmt: str, sources: Set[str], register_fn) -> None:
    """Detect INSERT INTO, MERGE INTO, SELECT INTO, and UPDATE ... FROM targets."""
    for pattern in (DML_INSERT_PATTERN, DML_MERGE_PATTERN, SELECT_INTO_PATTERN):
        for match in pattern.finditer(stmt):
            target = normalize_identifier(match.group("name"))
            register_fn(target, "TABLE", sources)

    # Handle T-SQL UPDATE alias SET ... FROM dbo.TargetTable alias
    upd_match = DML_UPDATE_FROM_PATTERN.search(stmt)
    if upd_match:
        target = normalize_identifier(upd_match.group("from_table"))
        register_fn(target, "TABLE", sources)


def scan_directory(directory_path: str) -> List[Dict[str, Any]]:
    root = Path(directory_path)
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Invalid directory path: {directory_path}")

    merged: Dict[str, Dict[str, Any]] = {}
    for sql_file in sorted(root.rglob("*.sql")):
        for obj in parse_sql_file(sql_file):
            name = obj["name"]
            if name not in merged:
                merged[name] = {
                    "name": name,
                    "type": obj["type"],
                    "file": obj["file"],
                    "sources": set(obj["sources"]),
                }
            else:
                # Preserve DDL definition file over downstream DML script file
                if obj["type"] in {"VIEW", "PROCEDURE", "FUNCTION", "REPORT"}:
                    merged[name]["type"] = obj["type"]
                    merged[name]["file"] = obj["file"]
                merged[name]["sources"].update(obj["sources"])

    return [
        {
            "name": v["name"],
            "type": v["type"],
            "file": v["file"],
            "sources": sorted(v["sources"]),
        }
        for v in merged.values()
    ]