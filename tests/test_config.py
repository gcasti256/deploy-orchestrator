"""Tests for deploy_orchestrator.config."""

from __future__ import annotations

import os
from pathlib import Path

from deploy_orchestrator.config import Config, get_config, set_config


class TestDefaultConfig:
    def test_default_config(self):
        """Config() without arguments produces sensible defaults."""
        cfg = Config()
        assert cfg.env == "development"
        assert cfg.config_dir == Path("./config")
        assert cfg.secrets_dir == Path("./.secrets")
        assert cfg.db_path == Path("./deployments.db")
        assert cfg.master_password == ""
        assert cfg.log_level == "INFO"
        assert cfg.monitoring_port == 8000


class TestConfigFromEnv:
    ENV_VARS = {
        "DEPLOY_ENV": "production",
        "DEPLOY_CONFIG_DIR": "/etc/deploy",
        "DEPLOY_SECRETS_DIR": "/run/secrets",
        "DEPLOY_DB_PATH": "/var/lib/deploy/db.sqlite",
        "DEPLOY_MASTER_PASSWORD": "hunter2",
        "DEPLOY_LOG_LEVEL": "DEBUG",
        "DEPLOY_MONITORING_PORT": "9090",
    }

    def test_config_from_env(self):
        """Config.from_env() reads all expected environment variables."""
        original: dict[str, str | None] = {}
        try:
            for key, value in self.ENV_VARS.items():
                original[key] = os.environ.get(key)
                os.environ[key] = value

            cfg = Config.from_env()
            assert cfg.env == "production"
            assert cfg.config_dir == Path("/etc/deploy")
            assert cfg.secrets_dir == Path("/run/secrets")
            assert cfg.db_path == Path("/var/lib/deploy/db.sqlite")
            assert cfg.master_password == "hunter2"
            assert cfg.log_level == "DEBUG"
            assert cfg.monitoring_port == 9090
        finally:
            for key, prev in original.items():
                if prev is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = prev


class TestGetSetConfig:
    def setup_method(self):
        """Reset the module-level singleton before each test."""
        import deploy_orchestrator.config as _mod

        self._mod = _mod
        self._original = _mod._config
        _mod._config = None

    def teardown_method(self):
        self._mod._config = self._original

    def test_get_config_returns_singleton(self):
        """get_config() returns the same object on consecutive calls."""
        first = get_config()
        second = get_config()
        assert first is second

    def test_set_config_overrides_singleton(self):
        """set_config() replaces the singleton returned by get_config()."""
        custom = Config(env="staging", log_level="WARNING")
        set_config(custom)
        retrieved = get_config()
        assert retrieved is custom
        assert retrieved.env == "staging"
        assert retrieved.log_level == "WARNING"
