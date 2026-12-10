import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List
import networkx as nx

DB_PATH = Path(os.getenv("DB_PATH", "lineage_metadata.db"))


class DependencyEngine:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_conn() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS db_objects (
                    name TEXT PRIMARY KEY,
                    obj_type TEXT NOT NULL,
                    source_file TEXT
                );

                CREATE TABLE IF NOT EXISTS dependencies (
                    upstream_obj TEXT NOT NULL,
                    downstream_obj TEXT NOT NULL,
                    PRIMARY KEY (upstream_obj, downstream_obj)
                );
                """
            )

    def ingest_parsed_objects(self, objects: List[Dict[str, Any]]) -> Dict[str, int]:
        with self._get_conn() as conn:
            conn.execute("DELETE FROM dependencies")
            conn.execute("DELETE FROM db_objects")

            known_objects: Dict[str, Dict[str, str]] = {}

            # Register explicitly defined objects
            for obj in objects:
                known_objects[obj["name"]] = {
                    "type": obj["type"],
                    "file": obj["file"],
                }

            # Register implicit upstream tables (referenced in FROM/JOIN but not in DDL)
            for obj in objects:
                for src in obj["sources"]:
                    if src not in known_objects:
                        known_objects[src] = {
                            "type": "EXTERNAL_TABLE",
                            "file": "untracked",
                        }

            for name, meta in known_objects.items():
                conn.execute(
                    "INSERT INTO db_objects (name, obj_type, source_file) VALUES (?, ?, ?)",
                    (name, meta["type"], meta["file"]),
                )

            edge_count = 0
            for obj in objects:
                for src in obj["sources"]:
                    conn.execute(
                        "INSERT OR IGNORE INTO dependencies (upstream_obj, downstream_obj) VALUES (?, ?)",
                        (src, obj["name"]),
                    )
                    edge_count += 1

        return {"nodes": len(known_objects), "edges": edge_count}

    def build_graph(self) -> nx.DiGraph:
        G = nx.DiGraph()
        with self._get_conn() as conn:
            nodes = conn.execute("SELECT name, obj_type, source_file FROM db_objects").fetchall()
            edges = conn.execute("SELECT upstream_obj, downstream_obj FROM dependencies").fetchall()

        for n in nodes:
            G.add_node(
                n["name"],
                type=n["obj_type"],
                file=n["source_file"],
            )

        for e in edges:
            G.add_edge(e["upstream_obj"], e["downstream_obj"])

        return G

    def get_full_analysis(self) -> Dict[str, Any]:
        G = self.build_graph()

        # Identify unused clutter: objects that are NOT reports, yet have 0 downstream consumers
        unused_clutter = [
            node
            for node, data in G.nodes(data=True)
            if G.out_degree(node) == 0 and data.get("type") != "REPORT"
        ]

        nodes_payload = []
        for node, data in G.nodes(data=True):
            nodes_payload.append(
                {
                    "id": node,
                    "type": data.get("type", "UNKNOWN"),
                    "file": data.get("file", ""),
                    "in_degree": G.in_degree(node),
                    "out_degree": G.out_degree(node),
                    "is_clutter": node in unused_clutter,
                }
            )

        edges_payload = [
            {"source": u, "target": v} for u, v in G.edges()
        ]

        return {
            "nodes": nodes_payload,
            "edges": edges_payload,
            "clutter_count": len(unused_clutter),
            "clutter_items": sorted(unused_clutter),
        }

    def get_impact_radius(self, target_node: str) -> Dict[str, Any]:
        G = self.build_graph()
        target_node = target_node.lower()

        if target_node not in G:
            return {"error": f"Object '{target_node}' not found in graph."}

        # Everything downstream that relies on target_node
        downstream = list(nx.descendants(G, target_node))
        # Everything upstream that feeds target_node
        upstream = list(nx.ancestors(G, target_node))

        broken_reports = [
            n for n in downstream if G.nodes[n].get("type") == "REPORT"
        ]

        return {
            "target": target_node,
            "target_type": G.nodes[target_node].get("type"),
            "upstream_dependencies": sorted(upstream),
            "downstream_impacted": sorted(downstream),
            "broken_reports": sorted(broken_reports),
            "total_blast_radius": len(downstream),
        }