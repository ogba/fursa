"""The web server. Start reading here.

It does three things:

    1. prepares the data when it starts (setup.py)
    2. answers the screens under /api (the api folder)
    3. serves the screens themselves (the built frontend)

Docker starts it with:   uvicorn app.main:app
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import setup
from .api import company, runs, system, tenders
from .config import settings
from .database import evaluation_store
from .mcp.client import McpServerDown

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def prepare_app(_: FastAPI):
    """FastAPI runs the part before "yield" when the server starts."""
    setup.main()
    evaluation_store.mark_interrupted_evaluations_as_stopped()
    yield


app = FastAPI(title="Fursa", lifespan=prepare_app)
app.include_router(tenders.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(company.router, prefix="/api")
app.include_router(system.router, prefix="/api")


@app.exception_handler(McpServerDown)
def answer_when_tools_are_down(_: Request, error: McpServerDown) -> JSONResponse:
    """If any address needs the MCP server and it is off, the screen gets a clear message."""
    return JSONResponse({"detail": str(error)}, 503)


# This must come last: it answers every address that is not under /api
if settings().frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings().frontend_dir, html=True), name="screens")
