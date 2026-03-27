"""FastAPI application factory for the monitoring dashboard."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from deploy_orchestrator import __version__
from deploy_orchestrator.config import get_config
from deploy_orchestrator.db import DeploymentDB
from deploy_orchestrator.monitoring.routes import create_router


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Create and configure the monitoring FastAPI application.

    Args:
        db_path: Path to the SQLite deployment database.  When *None*, the
            path is read from the global :func:`get_config` singleton.

    Returns:
        A fully configured :class:`FastAPI` instance with CORS middleware
        and all monitoring routes mounted.
    """
    if db_path is None:
        db_path = get_config().db_path

    db = DeploymentDB(db_path)

    app = FastAPI(
        title="Deploy Orchestrator",
        version=__version__,
    )

    # -- CORS ---------------------------------------------------------------
    # Default to localhost only; override via DEPLOY_CORS_ORIGINS env var
    # (comma-separated list of allowed origins).
    import os

    raw_origins = os.getenv("DEPLOY_CORS_ORIGINS", "http://localhost:3000")
    origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    # -- Routes -------------------------------------------------------------
    router = create_router(db)
    app.include_router(router)

    return app
