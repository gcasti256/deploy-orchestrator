"""Tests for deploy_orchestrator.deployment.blue_green."""

import pytest

from deploy_orchestrator.core.manifest import DeploymentManifest, ServiceDefinition
from deploy_orchestrator.deployment.blue_green import BlueGreenDeployment


def _make_manifest() -> DeploymentManifest:
    return DeploymentManifest(
        name="test",
        version="1.0.0",
        services={
            "api": ServiceDefinition(image="api:latest"),
            "worker": ServiceDefinition(image="worker:latest"),
        },
    )


@pytest.mark.asyncio
async def test_blue_green_success():
    """With a passing health checker the deploy succeeds and switches to green."""
    manifest = _make_manifest()
    bg = BlueGreenDeployment(manifest=manifest, environment="production")
    bg.health_checker = lambda svc: True

    result = await bg.deploy()

    assert result.success is True
    assert result.active_slot == "green"
    assert sorted(result.services_deployed) == ["api", "worker"]
    assert result.duration > 0
    assert result.error is None


@pytest.mark.asyncio
async def test_blue_green_health_failure():
    """When health checks fail the deploy fails and active_slot stays blue."""
    manifest = _make_manifest()
    bg = BlueGreenDeployment(manifest=manifest, environment="production")
    bg.health_checker = lambda svc: False

    result = await bg.deploy()

    assert result.success is False
    assert result.active_slot == "blue"
    assert result.error is not None
    assert "health" in result.error.lower() or "Health" in result.error


@pytest.mark.asyncio
async def test_blue_green_partial_services():
    """Deploying a subset of services only deploys those services."""
    manifest = _make_manifest()
    bg = BlueGreenDeployment(manifest=manifest, environment="production")
    bg.health_checker = lambda svc: True

    result = await bg.deploy(services=["api"])

    assert result.success is True
    assert result.services_deployed == ["api"]
