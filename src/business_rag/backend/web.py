"""One-container setup (Hugging Face Spaces): FastAPI serves both the React app and the API.

Does the same job as nginx in compose.yaml:
    /api/...   -> the API in server.py, with /api removed (so /api/chat reaches /chat)
    /assets/.. -> the built React files
    anything else -> index.html, so React pages like /chat survive a refresh

Run: uvicorn business_rag.backend.web:web --port 7860
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from business_rag.backend.server import app as api

DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[1] / "frontend" / "dist")).resolve()


# A mounted app's startup code doesn't run on its own, so run the API's lifespan
# (load models, connect to Postgres, open the vector store) from here.
@asynccontextmanager
async def lifespan(_):
    async with api.router.lifespan_context(api):
        yield


web = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
web.mount("/api", api)
web.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@web.get("/{path:path}", include_in_schema=False)
def react_app(path: str):
    file = (DIST / path).resolve()
    if path and file.is_file() and DIST in file.parents:   # real file, e.g. favicon; never outside dist/
        return FileResponse(file)
    return FileResponse(DIST / "index.html")
