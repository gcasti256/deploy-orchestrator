"""Tests for deploy_orchestrator.deployment.rolling."""

import pytest

from deploy_orchestrator.core.manifest import DeploymentManifest, ServiceDefinition
from deploy_orchestrator.deployment.rolling import RollingDeployment


@pytest.mark.asyncio
async def test_rolling_success():
    """A rolling deploy of a service with 3 replicas updates all instances."""
    manifest = DeploymentManifest(
        name="test",
        version="1.0.0",
        services={
            "api": ServiceDefinition(image="api:latest", replicas=3),
        },
    )
    rd = RollingDeployment(
        manifest=manifest, environment="production", max_unavailable=1, health_timeout=5.0
    )

    result = await rd.deploy()

    assert result.success is True
    assert result.services_updated == {"api": 3}
    assert result.duration > 0
    assert result.error is None


@pytest.mark.asyncio
async def test_rolling_health_failure():
    """When an instance health check fails the rollout stops with partial progress."""
    manifest = DeploymentManifest(
        name="test",
        version="1.0.0",
        services={
            "api": ServiceDefinition(image="api:latest", replicas=3),
        },
    )
    rd = RollingDeployment(
        manifest=manifest, environment="production", max_unavailable=1, health_timeout=5.0
    )

    # Fail health check on instance 1 (the second instance, after instance 0 succeeds)
    original_health_check = rd._health_check_instance

    async def _failing_health_check(service: str, instance: int) -> bool:
        if instance == 1:
            return False
        return await original_health_check(service, instance)

    rd._health_check_instance = _failing_health_check  # type: ignore[assignment]

    result = await rd.deploy()

    assert result.success is False
    # Instance 0 succeeded, instance 1 failed before being counted
    assert result.services_updated["api"] == 1
    assert result.error is not None
    assert "instance 1" in result.error.lower() or "1" in result.error
