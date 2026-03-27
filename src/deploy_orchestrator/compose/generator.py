"""Docker Compose YAML generator from deployment manifests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from deploy_orchestrator.compose.templates import get_template
from deploy_orchestrator.core.manifest import DeploymentManifest, HealthCheckConfig


class ComposeGenerator:
    """Generates a Docker Compose file from a :class:`DeploymentManifest`.

    Args:
        manifest: The parsed deployment manifest.
        environment: Optional environment name whose overrides will be applied.
        env_overrides: Optional extra environment variables merged into every service.
    """

    def __init__(
        self,
        manifest: DeploymentManifest,
        environment: str | None = None,
        env_overrides: dict[str, str] | None = None,
    ) -> None:
        self._manifest = manifest
        self._environment = environment
        self._env_overrides = env_overrides or {}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self) -> dict[str, Any]:
        """Build and return the full docker-compose dict structure."""
        services: dict[str, Any] = {}
        volumes: dict[str, Any] = {}

        for svc_name, svc_def in self._manifest.services.items():
            svc_dict: dict[str, Any] = {}

            # Start from template defaults when a template is specified.
            if svc_def.template:
                template = get_template(svc_def.template)
                svc_dict["image"] = template.image
                if template.ports:
                    svc_dict["ports"] = list(template.ports)
                if template.volumes:
                    svc_dict["volumes"] = list(template.volumes)
                    self._collect_named_volumes(template.volumes, volumes)
                if template.environment:
                    svc_dict["environment"] = dict(template.environment)
                if template.health_check:
                    svc_dict["healthcheck"] = dict(template.health_check)

            # Layer service-level overrides on top of template defaults.
            if svc_def.image:
                svc_dict["image"] = svc_def.image

            if svc_def.ports:
                svc_dict["ports"] = list(svc_def.ports)

            if svc_def.volumes:
                svc_dict["volumes"] = list(svc_def.volumes)
                self._collect_named_volumes(svc_def.volumes, volumes)

            if svc_def.env:
                existing_env: dict[str, str] = svc_dict.get("environment", {})
                existing_env.update(svc_def.env)
                svc_dict["environment"] = existing_env

            if svc_def.depends_on:
                svc_dict["depends_on"] = list(svc_def.depends_on)

            if svc_def.health_check:
                svc_dict["healthcheck"] = self._build_healthcheck(svc_def.health_check)

            if svc_def.resources:
                svc_dict["deploy"] = {
                    "resources": {
                        "limits": {
                            "memory": svc_def.resources.memory,
                            "cpus": str(svc_def.resources.cpus),
                        },
                    },
                }

            if svc_def.replicas > 1:
                svc_dict.setdefault("deploy", {})["replicas"] = svc_def.replicas

            # Merge global env overrides.
            if self._env_overrides:
                existing_env = svc_dict.get("environment", {})
                existing_env.update(self._env_overrides)
                svc_dict["environment"] = existing_env

            # Apply per-environment overrides from the manifest.
            if self._environment and self._manifest.environments:
                env_cfg = self._manifest.environments.get(self._environment, {})
                svc_env_overrides = env_cfg.get(svc_name, {})
                if isinstance(svc_env_overrides, dict):
                    if "env" in svc_env_overrides and isinstance(svc_env_overrides["env"], dict):
                        existing_env = svc_dict.get("environment", {})
                        existing_env.update(svc_env_overrides["env"])
                        svc_dict["environment"] = existing_env
                    if "image" in svc_env_overrides:
                        svc_dict["image"] = svc_env_overrides["image"]
                    if "replicas" in svc_env_overrides:
                        svc_dict.setdefault("deploy", {})["replicas"] = svc_env_overrides[
                            "replicas"
                        ]

            services[svc_name] = svc_dict

        compose: dict[str, Any] = {"services": services}
        if volumes:
            compose["volumes"] = volumes

        return compose

    def to_yaml(self) -> str:
        """Generate the Compose structure and serialise it to a YAML string."""
        return yaml.dump(
            self.generate(),
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
        )

    def write(self, path: Path) -> None:
        """Write the generated Compose YAML to *path*.

        Parent directories are created automatically.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_yaml(), encoding="utf-8")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_healthcheck(hc: HealthCheckConfig) -> dict[str, Any]:
        """Convert a manifest :class:`HealthCheckConfig` to a Compose healthcheck dict."""
        if hc.type == "http":
            test_cmd = f"curl -f http://localhost:{hc.port}{hc.path} || exit 1"
            test = ["CMD-SHELL", test_cmd]
        elif hc.type == "tcp":
            test_cmd = f"nc -z localhost {hc.port} || exit 1"
            test = ["CMD-SHELL", test_cmd]
        elif hc.type == "command":
            test = ["CMD-SHELL", hc.command or ""]
        else:
            test = ["CMD-SHELL", "exit 1"]

        return {
            "test": test,
            "interval": hc.interval,
            "timeout": hc.timeout,
            "retries": hc.retries,
        }

    @staticmethod
    def _collect_named_volumes(volume_list: list[str], volumes: dict[str, Any]) -> None:
        """Extract named volumes (non-path mounts) and register them in *volumes*."""
        for vol in volume_list:
            source = vol.split(":")[0]
            # Named volumes do not start with '/' or '.'.
            if source and not source.startswith(("/", ".")):
                volumes[source] = None
