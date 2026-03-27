"""Environment management — load, list, get/set config values."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from deploy_orchestrator.environments.inheritance import build_inheritance_chain


class EnvironmentManager:
    """Manages environment configurations stored as YAML files with inheritance."""

    def __init__(self, config_dir: Path) -> None:
        self.config_dir = config_dir

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @staticmethod
    def _validate_env_name(environment: str) -> None:
        """Reject environment names that could escape the config directory."""
        if not environment or "/" in environment or "\\" in environment or ".." in environment:
            raise ValueError(
                f"Invalid environment name: {environment!r}. "
                "Must not contain path separators or '..'."
            )

    def load(self, environment: str) -> dict:
        """Load an environment config with full inheritance applied.

        Reads YAML files from config_dir (base.yaml, {environment}.yaml),
        builds the inheritance chain, and returns the merged config.
        """
        self._validate_env_name(environment)
        configs: dict[str, dict] = {}

        base_path = self.config_dir / "base.yaml"
        if base_path.exists():
            configs["base"] = self._read_yaml(base_path)

        env_path = self.config_dir / f"{environment}.yaml"
        if env_path.exists():
            configs[environment] = self._read_yaml(env_path)

        # Also load any intermediate environments in the chain that have files.
        from deploy_orchestrator.environments.inheritance import _ENVIRONMENT_ORDER

        if environment in _ENVIRONMENT_ORDER:
            idx = _ENVIRONMENT_ORDER.index(environment)
            for env in _ENVIRONMENT_ORDER[1:idx]:
                p = self.config_dir / f"{env}.yaml"
                if p.exists():
                    configs[env] = self._read_yaml(p)

        return build_inheritance_chain(configs, environment)

    def list_environments(self) -> list[str]:
        """List available environments by scanning YAML files in config_dir.

        The special "base" file is excluded from the result.
        """
        envs: list[str] = []
        if not self.config_dir.exists():
            return envs
        for path in sorted(self.config_dir.glob("*.yaml")):
            name = path.stem
            if name != "base":
                envs.append(name)
        return envs

    def get_value(self, environment: str, key: str, default: Any = None) -> Any:
        """Get a config value using dot-notation (e.g. "database.host").

        Loads the fully-merged environment config and traverses nested dicts.
        """
        config = self.load(environment)
        return self._traverse(config, key, default)

    def set_value(self, environment: str, key: str, value: Any) -> None:
        """Set a value in the environment-specific YAML file.

        This writes to the environment's own file (not the merged result).
        Creates the file if it does not exist.
        """
        self._validate_env_name(environment)
        env_path = self.config_dir / f"{environment}.yaml"

        if env_path.exists():
            data = self._read_yaml(env_path)
        else:
            self.config_dir.mkdir(parents=True, exist_ok=True)
            data = {}

        parts = key.split(".")
        current = data
        for part in parts[:-1]:
            if part not in current or not isinstance(current[part], dict):
                current[part] = {}
            current = current[part]
        current[parts[-1]] = value

        with open(env_path, "w") as f:
            yaml.dump(data, f, default_flow_style=False, sort_keys=False)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _read_yaml(path: Path) -> dict:
        with open(path) as f:
            content = yaml.safe_load(f)
        return content if isinstance(content, dict) else {}

    @staticmethod
    def _traverse(data: dict, key: str, default: Any = None) -> Any:
        parts = key.split(".")
        current: Any = data
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return default
        return current
