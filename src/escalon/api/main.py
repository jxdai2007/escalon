"""FastAPI app entry. Run: uv run uvicorn escalon.api.main:app --reload."""

from __future__ import annotations

from dotenv import load_dotenv
from fastapi import FastAPI

from .export import router as export_router
from .intake import router as intake_router
from .loops import router as loops_router
from .openrouter import router as openrouter_router
from .reference_agents import router as reference_agents_router
from .routes import router
from escalon.bakeoff.api import router as bakeoff_router

load_dotenv()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    _app = FastAPI(title="escalon", version="0.0.1")
    _app.include_router(router)
    _app.include_router(intake_router)
    _app.include_router(loops_router)
    _app.include_router(openrouter_router)
    _app.include_router(reference_agents_router)
    _app.include_router(bakeoff_router)
    _app.include_router(export_router)
    return _app


app = create_app()
