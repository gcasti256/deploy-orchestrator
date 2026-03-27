"""Tests for deploy_orchestrator.deployment.rollback."""

import uuid

import pytest

from deploy_orchestrator.db import DeploymentDB
from deploy_orchestrator.deployment.rollback import RollbackManager


def _seed_deployments(db: DeploymentDB) -> list[str]:
    """Create 3 deployments: 2 healthy, 1 failed. Returns their IDs."""
    ids = []
    for i, (version, status) in enumerate(
        [("1.0.0", "healthy"), ("1.1.0", "healthy"), ("1.2.0", "failed")]
    ):
        dep_id = str(uuid.uuid4())
        db.create_deployment(
            deployment_id=dep_id,
            name="test-app",
            version=version,
            environment="production",
            strategy="blue-green",
            services=["api", "worker"],
        )
        db.update_deployment_status(dep_id, status)
        ids.append(dep_id)
    return ids


def test_get_rollback_targets():
    """Only healthy deployments are returned as rollback targets."""
    db = DeploymentDB(":memory:")
    _seed_deployments(db)

    manager = RollbackManager(db)
    targets = manager.get_rollback_targets("production")

    assert len(targets) == 2
    for t in targets:
        assert t["status"] == "healthy"

    db.close()


@pytest.mark.asyncio
async def test_rollback_success():
    """A successful rollback marks the deployment as rolled_back and records events."""
    db = DeploymentDB(":memory:")
    ids = _seed_deployments(db)
    # Roll back the second healthy deployment (version 1.1.0)
    target_id = ids[1]

    manager = RollbackManager(db)
    result = await manager.rollback(deployment_id=target_id, target_version="1.0.0")

    assert result.success is True
    assert result.from_version == "1.1.0"
    assert result.to_version == "1.0.0"
    assert result.duration > 0

    # Verify DB state
    dep = db.get_deployment(target_id)
    assert dep["status"] == "rolled_back"

    # Verify events were recorded
    events = db.get_events(target_id)
    event_types = [e["event_type"] for e in events]
    assert "rollback_started" in event_types
    assert "rollback_completed" in event_types

    db.close()


@pytest.mark.asyncio
async def test_rollback_not_found():
    """Rolling back a nonexistent deployment ID returns success=False with an error."""
    db = DeploymentDB(":memory:")
    manager = RollbackManager(db)

    result = await manager.rollback(deployment_id="nonexistent-id", target_version="1.0.0")

    assert result.success is False
    assert result.error is not None
    assert "not found" in result.error.lower()

    db.close()
