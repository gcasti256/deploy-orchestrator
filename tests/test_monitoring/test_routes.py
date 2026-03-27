"""Tests for the monitoring API routes."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from deploy_orchestrator.db import DeploymentDB
from deploy_orchestrator.monitoring.app import create_app
from deploy_orchestrator.monitoring.routes import create_router

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_client_with_db() -> tuple[TestClient, DeploymentDB]:
    """Create a TestClient backed by an in-memory DB we can also access directly."""
    db = DeploymentDB(":memory:")
    app = FastAPI()
    app.include_router(create_router(db))
    return TestClient(app), db


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_health_endpoint():
    """GET /health returns 200 with {"status": "ok"}."""
    app = create_app(db_path=":memory:")
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_deployments_empty():
    """GET /deployments returns 200 with an empty list when no deployments exist."""
    client, _ = _make_client_with_db()
    response = client.get("/deployments")
    assert response.status_code == 200
    assert response.json() == []


def test_get_deployment_not_found():
    """GET /deployments/<nonexistent> returns 404."""
    client, _ = _make_client_with_db()
    response = client.get("/deployments/nonexistent-id")
    assert response.status_code == 404


def test_list_deployments_with_data():
    """GET /deployments returns deployment records that exist in the DB."""
    client, db = _make_client_with_db()

    db.create_deployment(
        deployment_id="test-id-001",
        name="my-app",
        version="1.0.0",
        environment="staging",
        strategy="rolling",
        services=["api", "worker"],
    )

    response = client.get("/deployments")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "my-app"
    assert data[0]["version"] == "1.0.0"
    assert data[0]["environment"] == "staging"
    assert data[0]["strategy"] == "rolling"
    assert "api" in data[0]["services"]
