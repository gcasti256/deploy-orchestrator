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
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # -- Routes -------------------------------------------------------------
    router = create_router(db)
    app.include_router(router)

    return app
