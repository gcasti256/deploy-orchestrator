"""Monitoring dashboard — FastAPI-based deployment status API."""

from deploy_orchestrator.monitoring.app import create_app

__all__ = ["create_app"]
