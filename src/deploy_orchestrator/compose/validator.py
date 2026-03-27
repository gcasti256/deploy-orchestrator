"""Docker Compose file validation with structural and semantic checks."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml


class ValidationError(Exception):
    """Raised when a Compose file fails validation.

    Attributes:
        errors: List of human-readable error descriptions.
    """

    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__(
            f"Compose validation failed with {len(errors)} error(s): {'; '.join(errors)}"
        )


_PORT_RE = re.compile(
    r"^(?:(?:\d{1,3}(?:\.\d{1,3}){3}):)?"  # optional bind address
    r"(\d{1,5})"  # host port
    r":(\d{1,5})"  # container port
    r"(?:/(tcp|udp))?$"  # optional protocol
)


class ComposeValidator:
    """Validates a Docker Compose dict structure for common errors."""

    def validate(self, compose_dict: dict[str, Any]) -> list[str]:
        """Validate a Compose dict and return a list of error strings (empty means valid).

        Args:
            compose_dict: The parsed docker-compose structure.

        Returns:
            A list of error descriptions. An empty list indicates the file is valid.
        """
        errors: list[str] = []

        if not isinstance(compose_dict, dict):
            return ["Compose file must be a YAML mapping."]

        # Must have a services key (version is optional in modern compose).
        if "services" not in compose_dict and "version" not in compose_dict:
            errors.append("Compose file must contain a 'services' key.")

        services = compose_dict.get("services")
        if services is None:
            errors.append("Compose file has no 'services' section.")
            return errors

        if not isinstance(services, dict):
            errors.append("'services' must be a mapping.")
            return errors

        service_names = set(services.keys())

        for svc_name, svc_def in services.items():
            if not isinstance(svc_def, dict):
                errors.append(f"Service '{svc_name}' must be a mapping.")
                continue

            # Image check — either image or build must be present.
            if "image" not in svc_def and "build" not in svc_def:
                errors.append(f"Service '{svc_name}' must have an 'image' or 'build' key.")

            # Port format validation.
            for port in svc_def.get("ports", []):
                if not self._is_valid_port(str(port)):
                    errors.append(
                        f"Service '{svc_name}' has invalid port mapping: {port!r}. "
                        "Expected format 'host:container' (e.g. '8080:80')."
                    )

            # Volume format validation.
            for vol in svc_def.get("volumes", []):
                if not self._is_valid_volume(str(vol)):
                    errors.append(
                        f"Service '{svc_name}' has invalid volume: {vol!r}. "
                        "Expected format 'source:target' or 'source:target:mode'."
                    )

            # depends_on reference validation.
            depends_on = svc_def.get("depends_on", [])
            if isinstance(depends_on, dict):
                dep_names = list(depends_on.keys())
            elif isinstance(depends_on, list):
                dep_names = depends_on
            else:
                dep_names = []

            for dep in dep_names:
                if dep not in service_names:
                    errors.append(
                        f"Service '{svc_name}' depends on '{dep}' which is not defined in services."
                    )

        # Circular dependency check.
        cycle = self._detect_cycle(services)
        if cycle:
            errors.append(f"Circular dependency detected: {' -> '.join(cycle)}.")

        return errors

    @classmethod
    def validate_file(cls, path: Path) -> list[str]:
        """Load a Compose YAML file and validate it.

        Args:
            path: Path to the docker-compose YAML file.

        Returns:
            A list of error descriptions. An empty list indicates the file is valid.

        Raises:
            FileNotFoundError: If the file does not exist.
            yaml.YAMLError: If the file contains invalid YAML.
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Compose file not found: {path}")

        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return ["Compose file must be a YAML mapping."]

        return cls().validate(data)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_valid_port(port_str: str) -> bool:
        """Check whether a port mapping string is in a valid format."""
        if _PORT_RE.match(port_str):
            return True
        # Also allow bare port numbers (e.g. "8080").
        return port_str.isdigit() and 1 <= int(port_str) <= 65535

    @staticmethod
    def _is_valid_volume(vol_str: str) -> bool:
        """Check whether a volume string has a valid source:target format."""
        parts = vol_str.split(":")
        if len(parts) < 2 or len(parts) > 3:
            return False
        source, target = parts[0], parts[1]
        if not source or not target:
            return False
        if len(parts) == 3:
            mode = parts[2]
            if mode not in ("ro", "rw", "z", "Z", "consistent", "cached", "delegated"):
                return False
        return True

    @staticmethod
    def _detect_cycle(services: dict[str, Any]) -> list[str] | None:
        """Detect a circular dependency among services using iterative DFS.

        Returns:
            A list of service names forming the cycle, or ``None`` if no cycle exists.
        """
        white, gray, black = 0, 1, 2
        color: dict[str, int] = {name: white for name in services}
        parent: dict[str, str | None] = {name: None for name in services}

        def _get_deps(svc_name: str) -> list[str]:
            svc_def = services.get(svc_name, {})
            if not isinstance(svc_def, dict):
                return []
            deps = svc_def.get("depends_on", [])
            if isinstance(deps, dict):
                return list(deps.keys())
            if isinstance(deps, list):
                return deps
            return []

        for start in services:
            if color[start] != white:
                continue

            stack: list[tuple[str, int]] = [(start, 0)]
            color[start] = gray

            while stack:
                node, idx = stack[-1]
                deps = _get_deps(node)

                if idx < len(deps):
                    stack[-1] = (node, idx + 1)
                    neighbour = deps[idx]
                    if neighbour not in color:
                        continue
                    if color[neighbour] == gray:
                        # Reconstruct cycle path.
                        cycle = [neighbour]
                        for frame_node, _ in reversed(stack):
                            cycle.append(frame_node)
                            if frame_node == neighbour:
                                break
                        cycle.reverse()
                        return cycle
                    if color[neighbour] == white:
                        color[neighbour] = gray
                        parent[neighbour] = node
                        stack.append((neighbour, 0))
                else:
                    color[node] = black
                    stack.pop()

        return None
