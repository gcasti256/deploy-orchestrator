"""Environment configuration management with inheritance."""

from deploy_orchestrator.environments.inheritance import merge_configs
from deploy_orchestrator.environments.manager import EnvironmentManager

__all__ = ["EnvironmentManager", "merge_configs"]
