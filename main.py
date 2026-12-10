from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from graph_engine import DependencyEngine
from sql_parser import scan_directory

app = FastAPI(title="Database Impact & Dependency Mapper")
engine = DependencyEngine()

static_dir = Path("static")
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")


class ScanRequest(BaseModel):
    directory: str = "./sample_sql"


@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")


@app.post("/api/scan")
def scan_folder(req: ScanRequest):
    try:
        parsed = scan_directory(req.directory)
        stats = engine.ingest_parsed_objects(parsed)
        return {"status": "scanned", "directory": req.directory, "stats": stats}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/graph")
def get_graph():
    return engine.get_full_analysis()


@app.get("/api/impact/{object_name:path}")
def get_impact(object_name: str):
    result = engine.get_impact_radius(object_name)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8777, reload=True)