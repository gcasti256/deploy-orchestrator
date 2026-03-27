"""Global configuration for deploy-orchestrator."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field


class Config(BaseModel):
    """Application configuration loaded from environment variables."""

    env: str = Field(default="development")
    config_dir: Path = Field(default=Path("./config"))
    secrets_dir: Path = Field(default=Path("./.secrets"))
    db_path: Path = Field(default=Path("./deployments.db"))
    master_password: str = Field(default="")
    log_level: str = Field(default="INFO")
    monitoring_port: int = Field(default=8000)

    @classmethod
    def from_env(cls) -> Config:
        """Load configuration from environment variables."""
        return cls(
            env=os.getenv("DEPLOY_ENV", "development"),
            config_dir=Path(os.getenv("DEPLOY_CONFIG_DIR", "./config")),
            secrets_dir=Path(os.getenv("DEPLOY_SECRETS_DIR", "./.secrets")),
            db_path=Path(os.getenv("DEPLOY_DB_PATH", "./deployments.db")),
            master_password=os.getenv("DEPLOY_MASTER_PASSWORD", ""),
            log_level=os.getenv("DEPLOY_LOG_LEVEL", "INFO"),
            monitoring_port=int(os.getenv("DEPLOY_MONITORING_PORT", "8000")),
        )


_config: Config | None = None


def get_config() -> Config:
    """Get the global configuration singleton."""
    global _config
    if _config is None:
        _config = Config.from_env()
    return _config


def set_config(config: Config) -> None:
    """Override the global configuration (useful for testing)."""
    global _config
    _config = config
