"""FastAPI entrypoint. Templates are resolved from the app package."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routes import actions, database_api, pages
from app.state import workspace

_STATIC = Path(__file__).resolve().parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    workspace.startup()
    yield


app = FastAPI(title="AI Conference", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")
app.include_router(database_api.router)
app.include_router(pages.router)
app.include_router(actions.router)
