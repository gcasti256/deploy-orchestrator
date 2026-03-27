"""YAML manifest parser with Pydantic v2 models for deployment definitions."""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

_DURATION_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(s|m|h)$")


def parse_duration(s: str) -> float:
    """Convert a human duration string like '10s', '5m', '1h' to seconds.

    Raises:
        ValueError: If the string does not match a recognised duration format.
    """
    match = _DURATION_RE.match(s.strip())
    if not match:
        raise ValueError(
            f"Invalid duration string: {s!r}. Expected format like '10s', '5m', or '1h'."
        )
    value = float(match.group(1))
    unit = match.group(2)
    multipliers = {"s": 1.0, "m": 60.0, "h": 3600.0}
    return value * multipliers[unit]


class HealthCheckConfig(BaseModel):
    """Health-check configuration for a service."""

    type: str = Field(description="Check type: 'http', 'tcp', or 'command'.")
    path: str | None = Field(default=None, description="HTTP path (required when type='http').")
    port: int | None = Field(
        default=None, ge=1, le=65535, description="Port to probe (required for http/tcp)."
    )
    command: str | None = Field(
        default=None, description="Shell command (required when type='command')."
    )
    interval: str = Field(default="10s", description="Time between probes, e.g. '10s'.")
    timeout: str = Field(default="5s", description="Probe timeout, e.g. '5s'.")
    retries: int = Field(
        default=3, ge=1, description="Consecutive failures before marking unhealthy."
    )

    @model_validator(mode="after")
    def _validate_type_fields(self) -> HealthCheckConfig:
        if self.type == "http":
            if self.path is None:
                raise ValueError("HealthCheck type 'http' requires 'path'.")
            if self.port is None:
                raise ValueError("HealthCheck type 'http' requires 'port'.")
        elif self.type == "tcp":
            if self.port is None:
                raise ValueError("HealthCheck type 'tcp' requires 'port'.")
        elif self.type == "command":
            if self.command is None:
                raise ValueError("HealthCheck type 'command' requires 'command'.")
        else:
            raise ValueError(
                f"Unsupported health-check type: {self.type!r}."
                " Must be 'http', 'tcp', or 'command'."
            )
        return self


class ResourceLimits(BaseModel):
    """Resource constraints for a service container."""

    memory: str = Field(description="Memory limit, e.g. '512m', '2g'.")
    cpus: float = Field(gt=0, description="CPU core limit, e.g. 0.5, 2.0.")


class HookConfig(BaseModel):
    """Configuration for a lifecycle hook (pre/post deploy)."""

    run: str = Field(description="Shell command to execute.")
    service: str | None = Field(default=None, description="Restrict hook to a specific service.")


class ServiceDefinition(BaseModel):
    """Definition of a single deployable service."""

    image: str | None = Field(default=None, description="Container image reference.")
    template: str | None = Field(default=None, description="Template name to expand.")
    ports: list[str] = Field(default_factory=list, description="Port mappings, e.g. ['8080:80'].")
    volumes: list[str] = Field(default_factory=list, description="Volume mounts.")
    env: dict[str, str] = Field(default_factory=dict, description="Environment variables.")
    depends_on: list[str] = Field(default_factory=list, description="Services this one depends on.")
    health_check: HealthCheckConfig | None = Field(
        default=None, description="Health-check configuration."
    )
    resources: ResourceLimits | None = Field(default=None, description="Resource limits.")
    replicas: int = Field(default=1, ge=1, description="Number of replicas to run.")

    @model_validator(mode="after")
    def _require_image_or_template(self) -> ServiceDefinition:
        if not self.image and not self.template:
            raise ValueError("ServiceDefinition requires either 'image' or 'template'.")
        return self


class DeploymentManifest(BaseModel):
    """Top-level deployment manifest parsed from YAML."""

    name: str = Field(description="Deployment name.")
    version: str = Field(description="Manifest / release version.")
    services: dict[str, ServiceDefinition] = Field(description="Named service definitions.")
    hooks: dict[str, list[HookConfig]] | None = Field(
        default=None,
        description="Lifecycle hooks. Keys: 'pre_deploy', 'post_deploy'.",
    )
    environments: dict[str, dict[str, object]] | None = Field(
        default=None,
        description="Per-environment overrides.",
    )


def parse_manifest(source: str | Path) -> DeploymentManifest:
    """Parse a YAML deployment manifest from a file path.

    Raises:
        FileNotFoundError: If the file does not exist.
        yaml.YAMLError: If the YAML is malformed.
        pydantic.ValidationError: If the manifest fails schema validation.
    """
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"Manifest not found: {path}")

    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError("Manifest YAML must be a mapping at the top level.")

    return DeploymentManifest.model_validate(data)


def parse_manifest_string(yaml_text: str) -> DeploymentManifest:
    """Parse a YAML deployment manifest from a raw string.

    Raises:
        yaml.YAMLError: If the YAML is malformed.
        pydantic.ValidationError: If the manifest fails schema validation.
    """
    data = yaml.safe_load(yaml_text)
    if not isinstance(data, dict):
        raise ValueError("Manifest YAML must be a mapping at the top level.")

    return DeploymentManifest.model_validate(data)
