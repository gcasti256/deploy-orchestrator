"""Tests for compose/generator.py — ComposeGenerator."""

from __future__ import annotations

from pathlib import Path

import yaml

from deploy_orchestrator.compose.generator import ComposeGenerator
from deploy_orchestrator.core.manifest import (
    DeploymentManifest,
    HealthCheckConfig,
    ResourceLimits,
    ServiceDefinition,
)


def _manifest(**service_kwargs: dict) -> DeploymentManifest:
    """Shortcut to build a single-service manifest named 'myapp'."""
    return DeploymentManifest(
        name="test-app",
        version="1.0.0",
        services={"myapp": ServiceDefinition(**service_kwargs)},
    )


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------


class TestComposeGeneratorGenerate:
    def test_generate_basic(self):
        """A basic service with image and ports produces expected dict."""
        manifest = _manifest(image="myapp:latest", ports=["8080:80"])
        result = ComposeGenerator(manifest).generate()

        assert "services" in result
        svc = result["services"]["myapp"]
        assert svc["image"] == "myapp:latest"
        assert svc["ports"] == ["8080:80"]

    def test_generate_with_template(self):
        """Using template='postgres' expands to the postgres template defaults."""
        manifest = DeploymentManifest(
            name="test-app",
            version="1.0.0",
            services={"db": ServiceDefinition(template="postgres")},
        )
        result = ComposeGenerator(manifest).generate()

        svc = result["services"]["db"]
        assert svc["image"] == "postgres:16-alpine"
        assert "pgdata:/var/lib/postgresql/data" in svc["volumes"]
        assert "POSTGRES_DB" in svc["environment"]
        assert "POSTGRES_USER" in svc["environment"]

    def test_generate_with_health_check(self):
        """An HTTP health check produces a healthcheck dict with curl test."""
        manifest = _manifest(
            image="myapp:latest",
            health_check=HealthCheckConfig(type="http", path="/health", port=8080),
        )
        result = ComposeGenerator(manifest).generate()

        hc = result["services"]["myapp"]["healthcheck"]
        assert hc["test"][0] == "CMD-SHELL"
        assert "curl" in hc["test"][1]
        assert "/health" in hc["test"][1]
        assert "8080" in hc["test"][1]

    def test_generate_with_resources(self):
        """Resource limits appear under deploy.resources.limits."""
        manifest = _manifest(
            image="myapp:latest",
            resources=ResourceLimits(memory="512m", cpus=0.5),
        )
        result = ComposeGenerator(manifest).generate()

        limits = result["services"]["myapp"]["deploy"]["resources"]["limits"]
        assert limits["memory"] == "512m"
        assert limits["cpus"] == "0.5"

    def test_generate_with_depends_on(self):
        """depends_on references appear in the generated service."""
        manifest = DeploymentManifest(
            name="test-app",
            version="1.0.0",
            services={
                "db": ServiceDefinition(image="postgres:16"),
                "web": ServiceDefinition(image="myapp:latest", depends_on=["db"]),
            },
        )
        result = ComposeGenerator(manifest).generate()

        assert result["services"]["web"]["depends_on"] == ["db"]

    def test_generate_named_volumes(self):
        """Named volumes are collected into the top-level 'volumes' key."""
        manifest = _manifest(
            image="myapp:latest",
            volumes=["pgdata:/var/lib/postgresql/data"],
        )
        result = ComposeGenerator(manifest).generate()

        assert "volumes" in result
        assert "pgdata" in result["volumes"]

    def test_generate_env_overrides(self):
        """env_overrides passed to the generator are merged into every service."""
        manifest = DeploymentManifest(
            name="test-app",
            version="1.0.0",
            services={
                "web": ServiceDefinition(image="web:latest"),
                "worker": ServiceDefinition(image="worker:latest"),
            },
        )
        gen = ComposeGenerator(manifest, env_overrides={"FOO": "bar"})
        result = gen.generate()

        for svc_name in ("web", "worker"):
            env = result["services"][svc_name]["environment"]
            assert env["FOO"] == "bar"


class TestComposeGeneratorOutput:
    def test_to_yaml(self):
        """to_yaml() returns a YAML string containing 'services:' and the service name."""
        manifest = _manifest(image="myapp:latest", ports=["8080:80"])
        yaml_str = ComposeGenerator(manifest).to_yaml()

        assert isinstance(yaml_str, str)
        assert "services:" in yaml_str
        assert "myapp" in yaml_str

    def test_write_file(self, tmp_path: Path):
        """write() creates a file on disk with valid YAML content."""
        manifest = _manifest(image="myapp:latest", ports=["8080:80"])
        out_path = tmp_path / "out.yml"

        ComposeGenerator(manifest).write(out_path)

        assert out_path.exists()
        data = yaml.safe_load(out_path.read_text(encoding="utf-8"))
        assert "services" in data
        assert "myapp" in data["services"]
