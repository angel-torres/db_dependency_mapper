# Database Impact & Dependency Mapper

A browser-only demo is available on this branch. Configure **Settings > Pages > Build and deployment** to deploy from the `demo` branch and `/ (root)`. The demo loads the bundled `sample_sql` files and can analyze selected `.sql` files locally in the browser; it does not upload them or save results between visits. An internet connection is required to load the graph libraries. The parser is heuristic and may not recognize every SQL dialect or construct, so review the results before acting on them.

To preview the demo locally, run `python -m http.server 8000` from the repository root and visit `http://localhost:8000/`. Opening the HTML file directly may not work because browsers restrict local file requests.

The original backend application remains available as described below.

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

### Docker CLI

Pull the published image (no repository clone required):

```bash
docker pull ghcr.io/angel-torres/db_dependency_mapper:latest
```

Alternatively, clone the repository and build the image locally with the same tag:

```bash
git clone https://github.com/angel-torres/db_dependency_mapper.git
cd db_dependency_mapper
docker build -t ghcr.io/angel-torres/db_dependency_mapper:latest .
```

Start the container with a named volume for persistent SQLite data:

```bash
docker run -d \
  --name db-dependency-mapper \
  --restart unless-stopped \
  -p 8777:8777 \
  -v db_mapper_data:/data \
  -v /path/to/your/sql_scripts:/sql_scripts:ro \
  ghcr.io/angel-torres/db_dependency_mapper:latest
```

### Docker Compose

To build from source, clone the repository and start the service defined in `docker-compose.yml`:

```bash
git clone https://github.com/angel-torres/db_dependency_mapper.git
cd db_dependency_mapper
docker compose up --build -d
```

Alternatively, to use the published image without cloning, save the following as `compose.db_dependency_mapper.yaml`:

```yaml
services:
  db-dependency-mapper:
    image: ghcr.io/angel-torres/db_dependency_mapper:latest
    restart: unless-stopped
    ports:
      - "8777:8777"
    volumes:
      - db_mapper_data:/data
      # Optional: mount a local folder of SQL scripts to scan inside the container
      # - /path/to/your/sql_scripts:/sql_scripts:ro

volumes:
  db_mapper_data:
```

Then pull and start it:

```bash
docker compose -f compose.db_dependency_mapper.yaml pull
docker compose -f compose.db_dependency_mapper.yaml up -d
```

Both Compose options persist SQLite data in a named volume. Stop the service with `docker compose down`, adding `-f compose.db_dependency_mapper.yaml` before `down` if using the published image; the volume and its data are retained.

### Run locally

Clone the repository if you have not already, then run:

```bash
pip install -r requirements.txt
python main.py
```

## Usage

1. **Export or Download Your DDL Scripts:**
   - Export your database definitions (tables, views, stored procedures, and functions) as `.sql` files into a local directory (for example, `./my_sql_repo` or `/path/to/your/sql_scripts`).
   - If running via Docker or Docker Compose, ensure that directory is mounted read-only into the container (e.g., `-v /path/to/your/sql_scripts:/sql_scripts:ro`).

2. **Open the Interface:**
   - Navigate to [http://localhost:8777](http://localhost:8777). On initial load, the app automatically scans `./sample_sql` and renders a sample dependency graph.

3. **Scan Your SQL Directory:**
   - Enter the folder path in the top-left input box and click **Scan SQL Scripts**.
   - *Local Python:* Use your local folder path (e.g., `./my_sql_repo` or `C:\sql_scripts`).
   - *Docker / Compose:* Use the container mount path (e.g., `/sql_scripts`).

4. **Simulate Schema Changes (Blast Radius):**
   - Click any node in the graph to highlight its upstream feeders (blue) and every downstream view, procedure, and broken report (red).
   - Inspect the **Impact Analysis** panel in the sidebar for a full list of affected objects.
   - Click anywhere on the empty background canvas to clear focus and reset the view.

5. **Review Unused Clutter:**
   - Check the **Unused Clutter (Safe to Delete)** card in the sidebar—or look for dashed grey nodes in the graph—to identify tables and views with zero downstream consumers.

Open [http://localhost:8777](http://localhost:8777) in a browser.
