"""Multi-environment configuration example — config inheritance across environments."""

from pathlib import Path

import yaml

from deploy_orchestrator.environments.manager import EnvironmentManager


def main() -> None:
    config_dir = Path("config")
    config_dir.mkdir(exist_ok=True)

    # Create base config shared by all environments
    base = {
        "app": {"name": "my-app", "log_level": "INFO"},
        "database": {"host": "localhost", "port": 5432, "name": "myapp"},
        "cache": {"host": "localhost", "port": 6379},
        "replicas": 1,
    }

    # Environment-specific overrides
    staging = {
        "database": {"host": "staging-db.internal", "name": "myapp_staging"},
        "cache": {"host": "staging-redis.internal"},
        "replicas": 2,
    }

    production = {
        "app": {"log_level": "WARNING"},
        "database": {"host": "prod-db.internal", "name": "myapp_prod"},
        "cache": {"host": "prod-redis.internal"},
        "replicas": 4,
    }

    for name, data in [("base", base), ("staging", staging), ("production", production)]:
        path = config_dir / f"{name}.yaml"
        path.write_text(yaml.dump(data, default_flow_style=False))
        print(f"Wrote {path}")

    # Load merged configs
    mgr = EnvironmentManager(config_dir)

    for env in mgr.list_environments():
        config = mgr.load(env)
        print(f"\n--- {env} ---")
        print(f"  DB host:   {config['database']['host']}")
        print(f"  Replicas:  {config['replicas']}")
        print(f"  Log level: {config['app']['log_level']}")


if __name__ == "__main__":
    main()
