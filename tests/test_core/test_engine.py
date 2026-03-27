"""Tests for deploy_orchestrator.core.engine."""

from __future__ import annotations

import pytest

from deploy_orchestrator.core.engine import DeploymentEngine
from deploy_orchestrator.core.manifest import (
    DeploymentManifest,
    ServiceDefinition,
)
from deploy_orchestrator.core.state import DeploymentStatus
from deploy_orchestrator.db import DeploymentDB


def _make_manifest(
    services: dict[str, ServiceDefinition],
    name: str = "test-app",
    version: str = "0.1.0",
) -> DeploymentManifest:
    """Helper to build a DeploymentManifest with minimal boilerplate."""
    return DeploymentManifest(name=name, version=version, services=services)


# -- resolve_order ------------------------------------------------------------


class TestResolveOrder:
    def test_resolve_order_simple(self):
        """Three services with linear deps: C -> B -> A. Order is A, B, C."""
        services = {
            "a": ServiceDefinition(image="a:latest"),
            "b": ServiceDefinition(image="b:latest", depends_on=["a"]),
            "c": ServiceDefinition(image="c:latest", depends_on=["b"]),
        }
        engine = DeploymentEngine(_make_manifest(services), environment="test")
        order = engine.resolve_order()
        assert order == ["a", "b", "c"]

    def test_resolve_order_diamond(self):
        """Diamond: A depends on B and C; B and C depend on D. D comes first."""
        services = {
            "a": ServiceDefinition(image="a:latest", depends_on=["b", "c"]),
            "b": ServiceDefinition(image="b:latest", depends_on=["d"]),
            "c": ServiceDefinition(image="c:latest", depends_on=["d"]),
            "d": ServiceDefinition(image="d:latest"),
        }
        engine = DeploymentEngine(_make_manifest(services), environment="test")
        order = engine.resolve_order()

        assert order[0] == "d"
        assert order[-1] == "a"
        # B and C must both appear before A, after D
        assert order.index("b") < order.index("a")
        assert order.index("c") < order.index("a")

    def test_resolve_order_circular(self):
        """Circular dependency raises ValueError."""
        services = {
            "a": ServiceDefinition(image="a:latest", depends_on=["b"]),
            "b": ServiceDefinition(image="b:latest", depends_on=["a"]),
        }
        engine = DeploymentEngine(_make_manifest(services), environment="test")
        with pytest.raises(ValueError, match="[Cc]ircular"):
            engine.resolve_order()

    def test_resolve_order_missing_dep(self):
        """depends_on references an unknown service, raises ValueError."""
        services = {
            "a": ServiceDefinition(image="a:latest", depends_on=["ghost"]),
        }
        engine = DeploymentEngine(_make_manifest(services), environment="test")
        with pytest.raises(ValueError, match="ghost"):
            engine.resolve_order()


# -- deploy -------------------------------------------------------------------


class TestDeploy:
    @pytest.mark.asyncio
    async def test_deploy_success(self):
        """Deploying a simple manifest with no hooks reaches HEALTHY state."""
        services = {
            "web": ServiceDefinition(image="web:latest"),
            "worker": ServiceDefinition(image="worker:latest", depends_on=["web"]),
        }
        engine = DeploymentEngine(
            _make_manifest(services, name="simple-deploy"),
            environment="test",
        )
        state = await engine.deploy()

        assert state.status == DeploymentStatus.HEALTHY
        assert state.all_healthy
        assert state.is_complete

    @pytest.mark.asyncio
    async def test_deploy_with_db(self):
        """Deploying with a DeploymentDB persists a record that can be retrieved."""
        db = DeploymentDB(":memory:")
        services = {
            "api": ServiceDefinition(image="api:latest"),
        }
        engine = DeploymentEngine(
            _make_manifest(services, name="db-deploy", version="2.0.0"),
            environment="staging",
            db=db,
        )
        state = await engine.deploy()

        assert state.status == DeploymentStatus.HEALTHY

        record = db.get_deployment(state.deployment_id)
        assert record["name"] == "db-deploy"
        assert record["version"] == "2.0.0"
        assert record["environment"] == "staging"
        assert record["status"] == "healthy"
        assert "api" in record["services"]

        db.close()
