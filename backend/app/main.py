"""The web server. Start reading here.

It does three things:

    1. prepares the data when it starts (setup.py)
    2. answers the screens under /api (the api folder)
    3. serves the screens themselves (the built frontend)

Docker starts it with:   uvicorn app.main:app

The journey of one evaluation, and the file for each part:

    API request          api/runs.py
    -> agent state       agent/evaluation_manager.py and agent/state.py
    -> ask OpenAI        agent/graph.py and agent/openai_model.py
    -> run the tool      mcp/client.py -> mcp/server.py -> mcp/tools.py
    -> save evidence     agent/tool_evidence.py
    -> check the answer  agent/guardrails.py
    -> manager decides   agent/graph.py (it waits) and api/runs.py (the decision arrives)
    -> save the result   database/evaluation_store.py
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
    """FastAPI runs the part before "yield" when the server starts, and the part after it when it stops."""
    setup.main()
    # A thread does not survive a restart. So an evaluation that is still "running" was cut off
    evaluation_store.mark_interrupted_evaluations_as_stopped()
    yield


# Step 1: Create the server
app = FastAPI(title="Fursa", lifespan=prepare_app)

# Step 2: Add the addresses. A router is a group of addresses from one file
app.include_router(tenders.router, prefix="/api")
app.include_router(runs.router, prefix="/api")
app.include_router(company.router, prefix="/api")
app.include_router(system.router, prefix="/api")


@app.exception_handler(McpServerDown)
def answer_when_tools_are_down(_: Request, error: McpServerDown) -> JSONResponse:
    """If any address needs the MCP server and it is off, the screen gets a clear message."""
    return JSONResponse({"detail": str(error)}, 503)


# Step 3: Serve the screens. This must come last: it answers every address that is not under /api
if settings().frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings().frontend_dir, html=True), name="screens")
