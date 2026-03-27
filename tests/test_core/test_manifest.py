"""Tests for deploy_orchestrator.core.manifest."""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from pydantic import ValidationError

from deploy_orchestrator.core.manifest import (
    HealthCheckConfig,
    ServiceDefinition,
    parse_duration,
    parse_manifest,
    parse_manifest_string,
)

# -- parse_duration -----------------------------------------------------------


class TestParseDuration:
    def test_parse_duration_seconds(self):
        assert parse_duration("10s") == 10.0

    def test_parse_duration_minutes(self):
        assert parse_duration("5m") == 300.0

    def test_parse_duration_hours(self):
        assert parse_duration("1h") == 3600.0

    def test_parse_duration_invalid(self):
        with pytest.raises(ValueError, match="Invalid duration"):
            parse_duration("abc")


# -- HealthCheckConfig --------------------------------------------------------


class TestHealthCheckConfig:
    def test_health_check_http_valid(self):
        hc = HealthCheckConfig(type="http", path="/healthz", port=8080)
        assert hc.type == "http"
        assert hc.path == "/healthz"
        assert hc.port == 8080

    def test_health_check_http_missing_path(self):
        with pytest.raises(ValidationError, match="path"):
            HealthCheckConfig(type="http", port=8080)

    def test_health_check_command_valid(self):
        hc = HealthCheckConfig(type="command", command="pg_isready")
        assert hc.type == "command"
        assert hc.command == "pg_isready"

    def test_health_check_invalid_type(self):
        with pytest.raises(ValidationError, match="Unsupported health-check type"):
            HealthCheckConfig(type="grpc", port=50051)


# -- ServiceDefinition -------------------------------------------------------


class TestServiceDefinition:
    def test_service_requires_image_or_template(self):
        with pytest.raises(ValidationError, match="image.*template|template.*image"):
            ServiceDefinition()

    def test_service_with_image(self):
        svc = ServiceDefinition(image="nginx:latest")
        assert svc.image == "nginx:latest"
        assert svc.template is None

    def test_service_with_template(self):
        svc = ServiceDefinition(template="node-app")
        assert svc.template == "node-app"
        assert svc.image is None


# -- parse_manifest -----------------------------------------------------------


SAMPLE_YAML = textwrap.dedent("""\
    name: myapp
    version: "1.0"
    services:
      web:
        image: myapp-web:latest
        ports:
          - "8080:80"
        depends_on:
          - api
        health_check:
          type: http
          path: /health
          port: 80
      api:
        image: myapp-api:latest
        ports:
          - "3000:3000"
        depends_on:
          - db
        health_check:
          type: http
          path: /ping
          port: 3000
      db:
        image: postgres:16
        health_check:
          type: command
          command: pg_isready
""")


class TestParseManifest:
    def test_parse_manifest_string(self):
        manifest = parse_manifest_string(SAMPLE_YAML)
        assert manifest.name == "myapp"
        assert manifest.version == "1.0"
        assert len(manifest.services) == 3
        assert set(manifest.services.keys()) == {"web", "api", "db"}

        assert manifest.services["web"].depends_on == ["api"]
        assert manifest.services["api"].depends_on == ["db"]
        assert manifest.services["db"].depends_on == []

        assert manifest.services["web"].health_check is not None
        assert manifest.services["web"].health_check.type == "http"
        assert manifest.services["db"].health_check.command == "pg_isready"

    def test_parse_manifest_file(self, tmp_path: Path):
        yaml_file = tmp_path / "deploy.yaml"
        yaml_file.write_text(SAMPLE_YAML, encoding="utf-8")

        manifest = parse_manifest(yaml_file)
        assert manifest.name == "myapp"
        assert len(manifest.services) == 3

    def test_parse_manifest_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            parse_manifest("/nonexistent/deploy.yaml")

    def test_parse_manifest_string_invalid(self):
        with pytest.raises(ValueError, match="mapping"):
            parse_manifest_string("- this\n- is\n- a list\n")

    def test_health_check_port_out_of_range(self):
        with pytest.raises(ValidationError):
            HealthCheckConfig(type="tcp", port=99999)
