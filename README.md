# Database Impact & Dependency Mapper

A lightweight static-analysis and lineage-mapping tool that scans folders of legacy SQL scripts, builds a directed dependency graph, flags dead/unused objects, and visually maps the downstream blast radius of schema changes before deployment.

## Features

* **Automated SQL Lineage Extraction:** Recursively parses `.sql` files to map `CREATE TABLE/VIEW/PROCEDURE/FUNCTION` targets against upstream `FROM` and `JOIN` dependencies.
* **Blast Radius Simulation:** Select any table or view in the interactive graph to trace upstream feeders and highlight every downstream view and terminal report (`rpt_*`) that will break if modified or dropped.
* **Dead Clutter Detection:** Isolates zero-out-degree non-report objects that have no downstream consumers and can be safely archived or deleted.
* **Local-First Persistence:** Stores object metadata and dependency edges in a local SQLite database (`lineage_metadata.db`) for fast querying via FastAPI and NetworkX.

## Tech Stack

* **Backend:** Python, FastAPI, Uvicorn, NetworkX
* **Storage:** SQLite
* **Frontend:** Vanilla HTML/JS, Cytoscape.js (with Dagre hierarchical layout)

## Quick Start

1. **Clone the repository, install dependencies, and run main.py:**
   ```bash
   git clone [https://github.com/angel-torres/db-dependency-mapper.git](https://github.com/angel-torres/db-dependency-mapper.git)
   cd db-dependency-mapper
   pip install -r requirements.txt
   python main.py
2. **Open the URL [http://localhost:8777](http://localhost:8777) in a browser.**