"""Tests for environments/manager.py and environments/inheritance.py."""

from __future__ import annotations

from pathlib import Path

import yaml

from deploy_orchestrator.environments.inheritance import (
    build_inheritance_chain,
    merge_configs,
)
from deploy_orchestrator.environments.manager import EnvironmentManager

# ------------------------------------------------------------------
# merge_configs tests
# ------------------------------------------------------------------


class TestMergeConfigs:
    def test_merge_configs_simple(self):
        """Merging disjoint keys produces the union."""
        result = merge_configs({"a": 1}, {"b": 2})
        assert result == {"a": 1, "b": 2}

    def test_merge_configs_override(self):
        """Override value replaces the base value for the same key."""
        result = merge_configs({"a": 1}, {"a": 2})
        assert result == {"a": 2}

    def test_merge_configs_deep(self):
        """Nested dicts are merged recursively; missing keys are preserved."""
        base = {"db": {"host": "a", "port": 5432}}
        override = {"db": {"host": "b"}}
        result = merge_configs(base, override)
        assert result == {"db": {"host": "b", "port": 5432}}

    def test_merge_configs_list_replace(self):
        """Lists are replaced wholesale, not appended."""
        result = merge_configs({"items": [1, 2]}, {"items": [3]})
        assert result == {"items": [3]}


# ------------------------------------------------------------------
# build_inheritance_chain tests
# ------------------------------------------------------------------


class TestBuildInheritanceChain:
    def test_build_inheritance_chain(self):
        """Chaining base -> development -> staging merges all three in order."""
        configs = {
            "base": {"db": {"host": "localhost", "port": 5432}},
            "development": {"db": {"host": "dev-db"}, "debug": True},
            "staging": {"db": {"host": "staging-db"}, "debug": False},
        }
        result = build_inheritance_chain(configs, target="staging")

        assert result["db"]["host"] == "staging-db"
        assert result["db"]["port"] == 5432
        assert result["debug"] is False


# ------------------------------------------------------------------
# EnvironmentManager tests
# ------------------------------------------------------------------


def _write_yaml(path: Path, data: dict) -> None:
    """Helper to write a dict as YAML to a file."""
    path.write_text(yaml.dump(data, default_flow_style=False), encoding="utf-8")


class TestEnvironmentManager:
    def test_environment_manager_load(self, tmp_path: Path):
        """load() merges base.yaml and environment-specific YAML."""
        _write_yaml(tmp_path / "base.yaml", {"app": "myapp", "port": 3000})
        _write_yaml(tmp_path / "staging.yaml", {"port": 4000, "replicas": 2})

        mgr = EnvironmentManager(tmp_path)
        config = mgr.load("staging")

        assert config["app"] == "myapp"
        assert config["port"] == 4000
        assert config["replicas"] == 2

    def test_list_environments(self, tmp_path: Path):
        """list_environments returns env names excluding 'base'."""
        _write_yaml(tmp_path / "base.yaml", {"a": 1})
        _write_yaml(tmp_path / "dev.yaml", {"a": 2})
        _write_yaml(tmp_path / "staging.yaml", {"a": 3})

        mgr = EnvironmentManager(tmp_path)
        envs = mgr.list_environments()

        assert "base" not in envs
        assert "dev" in envs
        assert "staging" in envs

    def test_get_value_dot_notation(self, tmp_path: Path):
        """get_value with dot notation traverses nested dicts."""
        _write_yaml(
            tmp_path / "base.yaml",
            {"database": {"host": "localhost", "port": 5432}},
        )
        _write_yaml(tmp_path / "dev.yaml", {})

        mgr = EnvironmentManager(tmp_path)
        assert mgr.get_value("dev", "database.host") == "localhost"
        assert mgr.get_value("dev", "database.port") == 5432

    def test_set_value(self, tmp_path: Path):
        """set_value writes to the environment-specific YAML file."""
        _write_yaml(
            tmp_path / "base.yaml",
            {"database": {"host": "localhost", "port": 5432}},
        )
        _write_yaml(tmp_path / "dev.yaml", {})

        mgr = EnvironmentManager(tmp_path)
        mgr.set_value("dev", "database.host", "newhost")

        # Read the raw dev.yaml to verify it was written there.
        raw = yaml.safe_load((tmp_path / "dev.yaml").read_text(encoding="utf-8"))
        assert raw["database"]["host"] == "newhost"

        # Also verify through the manager's load path.
        assert mgr.get_value("dev", "database.host") == "newhost"
