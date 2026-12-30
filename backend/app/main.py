"""The web server. It starts the app, connects the API, and serves the screens."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import setup
from .agent.runs import mark_stopped
from .api import company, runs, system, tenders
from .config import settings
from .mcp.client import ServerDown

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup.main()
    mark_stopped()
    yield


app = FastAPI(title="Fursa", lifespan=lifespan)
for part in (tenders, runs, company, system):
    app.include_router(part.router, prefix="/api")


@app.exception_handler(ServerDown)
def tools_are_down(_: Request, error: ServerDown) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 503)


if settings().frontend_dir.exists():
    app.mount("/", StaticFiles(directory=settings().frontend_dir, html=True), name="screens")
