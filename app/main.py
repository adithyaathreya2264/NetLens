from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.routers import compare, health

app = FastAPI(title="NetLens")

app.include_router(health.router)
app.include_router(compare.router)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC_DIR / "index.html")
