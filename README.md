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

## Installation

Clone the repository first:

```bash
git clone https://github.com/angel-torres/db_dependency_mapper.git
cd db_dependency_mapper
```

### Docker CLI

Build the image and start the container with a named volume for persistent SQLite data:

```bash
docker build -t db-dependency-mapper .
docker run -d \
  --name db-dependency-mapper \
  --restart unless-stopped \
  -p 8777:8777 \
  -v db_mapper_data:/data \
  db-dependency-mapper:latest
```

### Docker Compose

Build and start the service defined in `docker-compose.yml`:

```bash
docker compose up --build -d
```

Compose also persists SQLite data in the `db_mapper_data` volume. Stop the service with `docker compose down` (the volume and its data are retained).

### Run locally

```bash
pip install -r requirements.txt
python main.py
```

Open [http://localhost:8777](http://localhost:8777) in a browser.
