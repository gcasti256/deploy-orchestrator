"""Pre-built service templates for common infrastructure components."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ServiceTemplate(BaseModel):
    """A reusable service template with sensible defaults."""

    name: str = Field(description="Template identifier.")
    image: str = Field(description="Container image reference.")
    ports: list[str] = Field(default_factory=list, description="Port mappings, e.g. ['5432:5432'].")
    volumes: list[str] = Field(default_factory=list, description="Volume mounts.")
    environment: dict[str, str] = Field(default_factory=dict, description="Environment variables.")
    health_check: dict[str, Any] | None = Field(
        default=None,
        description="Docker Compose healthcheck configuration.",
    )


TEMPLATES: dict[str, ServiceTemplate] = {
    "postgres": ServiceTemplate(
        name="postgres",
        image="postgres:16-alpine",
        ports=["5432:5432"],
        volumes=["pgdata:/var/lib/postgresql/data"],
        environment={
            "POSTGRES_DB": "app",
            "POSTGRES_USER": "postgres",
            "POSTGRES_PASSWORD": "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}",
        },
        health_check={
            "test": ["CMD-SHELL", "pg_isready -U postgres"],
            "interval": "10s",
            "timeout": "5s",
            "retries": 5,
        },
    ),
    "redis": ServiceTemplate(
        name="redis",
        image="redis:7-alpine",
        ports=["6379:6379"],
        health_check={
            "test": ["CMD", "redis-cli", "ping"],
            "interval": "10s",
            "timeout": "5s",
            "retries": 5,
        },
    ),
    "web-server": ServiceTemplate(
        name="web-server",
        image="nginx:alpine",
        ports=["80:80"],
    ),
    "worker": ServiceTemplate(
        name="worker",
        image="busybox:latest",
    ),
    "proxy": ServiceTemplate(
        name="proxy",
        image="traefik:v3.0",
        ports=["80:80", "443:443", "8080:8080"],
        volumes=["/var/run/docker.sock:/var/run/docker.sock:ro"],
    ),
}


def get_template(name: str) -> ServiceTemplate:
    """Return a service template by name.

    Args:
        name: Template identifier (e.g. 'postgres', 'redis').

    Returns:
        A copy of the matching :class:`ServiceTemplate`.

    Raises:
        KeyError: If no template with the given name exists.
    """
    try:
        return TEMPLATES[name].model_copy(deep=True)
    except KeyError:
        available = ", ".join(sorted(TEMPLATES))
        raise KeyError(f"Unknown template {name!r}. Available templates: {available}") from None
