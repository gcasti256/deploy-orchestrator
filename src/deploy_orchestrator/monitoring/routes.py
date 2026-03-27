"""FastAPI route definitions for the monitoring dashboard."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from deploy_orchestrator.core.engine import DeploymentEngine
from deploy_orchestrator.core.manifest import parse_manifest
from deploy_orchestrator.db import DeploymentDB
from deploy_orchestrator.monitoring.history import DeploymentHistory

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class DeploymentEventResponse(BaseModel):
    """A single deployment event."""

    id: int
    deployment_id: str
    event_type: str
    service: str | None = None
    message: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class DeploymentResponse(BaseModel):
    """Summary of a deployment record."""

    id: str
    name: str
    version: str
    environment: str
    strategy: str
    status: str
    services: list[str] = Field(default_factory=list)
    started_at: str | None = None
    completed_at: str | None = None
    error: str | None = None
    created_at: str


class DeploymentDetailResponse(DeploymentResponse):
    """Full deployment record including events."""

    events: list[DeploymentEventResponse] = Field(default_factory=list)


class ServiceStatusResponse(BaseModel):
    """Current status of a single service."""

    deployment_id: str
    version: str
    status: str
    deployed_at: str | None = None


class DeployRequest(BaseModel):
    """Request body for triggering a new deployment."""

    manifest_path: str
    environment: str
    strategy: str = "rolling"


class DeployTriggerResponse(BaseModel):
    """Response after triggering a deployment."""

    deployment_id: str
    status: str
    message: str


class HealthResponse(BaseModel):
    """Health check response."""

    status: str


# ---------------------------------------------------------------------------
# Background deploy task
# ---------------------------------------------------------------------------


async def _run_deploy(engine: DeploymentEngine) -> None:
    """Execute a deployment in the background."""
    try:
        await engine.deploy()
    except Exception:
        logger.exception("Background deployment failed")


# ---------------------------------------------------------------------------
# Router factory
# ---------------------------------------------------------------------------


def create_router(db: DeploymentDB) -> APIRouter:
    """Build an :class:`APIRouter` with all monitoring endpoints.

    Args:
        db: The deployment database instance shared across routes.

    Returns:
        A configured FastAPI router.
    """
    router = APIRouter()
    history = DeploymentHistory(db)

    @router.get("/health", response_model=HealthResponse)
    async def health_check() -> HealthResponse:
        """Return a simple health status."""
        return HealthResponse(status="ok")

    @router.get("/deployments", response_model=list[DeploymentResponse])
    async def list_deployments(
        environment: str | None = Query(default=None, description="Filter by environment"),
        limit: int = Query(default=20, ge=1, le=200, description="Maximum results"),
    ) -> list[dict[str, Any]]:
        """List recent deployments, optionally filtered by environment."""
        return history.get_recent(limit=limit, environment=environment)

    @router.get("/deployments/{deployment_id}", response_model=DeploymentDetailResponse)
    async def get_deployment(deployment_id: str) -> dict[str, Any]:
        """Get full deployment detail including all events."""
        try:
            return history.get_detail(deployment_id)
        except ValueError:
            raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")

    @router.get("/services", response_model=dict[str, ServiceStatusResponse])
    async def list_services(
        environment: str = Query(description="Environment to query"),
    ) -> dict[str, dict[str, Any]]:
        """List services with their current deployment status."""
        return history.get_service_status(environment)

    @router.post("/deploy", response_model=DeployTriggerResponse, status_code=202)
    async def trigger_deploy(
        body: DeployRequest,
        background_tasks: BackgroundTasks,
    ) -> DeployTriggerResponse:
        """Parse a manifest and trigger a deployment in the background."""
        try:
            manifest = parse_manifest(body.manifest_path)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid manifest: {exc}")

        engine = DeploymentEngine(
            manifest=manifest,
            environment=body.environment,
            strategy=body.strategy,
            db=db,
        )

        # Peek at the deployment ID that will be generated.  Since deploy()
        # creates the ID internally, we pre-create the record here so we can
        # return the ID immediately.  The background task will proceed with the
        # full lifecycle.
        #
        # Actually, to avoid duplicating ID generation logic, we run deploy()
        # as a background task and return a preliminary response.  The client
        # can poll GET /deployments for status.

        background_tasks.add_task(_run_deploy, engine)

        # We cannot know the ID until deploy() runs.  Return the manifest info
        # so the caller knows the deploy was accepted and can query by env.
        return DeployTriggerResponse(
            deployment_id="pending",
            status="accepted",
            message=f"Deployment of {manifest.name} v{manifest.version}"
            f" to {body.environment} queued",
        )

    return router
