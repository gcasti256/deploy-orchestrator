# deploy-orchestrator

A CLI toolkit for deploying containerized services with health checks, rollback, secrets management, and Docker Compose generation.

## What it does

`deploy-orchestrator` reads a YAML manifest describing your services and handles the mechanics of deploying them: rolling updates or blue-green switches, health checks with retry/backoff, encrypted secrets per environment, and generating Docker Compose files from the same manifest. It tracks deployment history in SQLite and exposes a monitoring API for querying status programmatically.

## Installation

```
pip install deploy-orchestrator
```

Or from source:

```
git clone https://github.com/gcasti256/deploy-orchestrator.git
cd deploy-orchestrator
pip install -e .          # runtime only
pip install -e ".[dev]"   # includes pytest, ruff, mypy
```

Requires Python 3.11+.

## Manifest format

Deployments are defined in a `deploy.yaml` file. Each service specifies an image (or a template), ports, health checks, resource limits, and dependencies.

```yaml
name: myapp
version: "2.4.1"

services:
  api:
    image: ghcr.io/myorg/api:2.4.1
    ports:
      - "8080:8080"
    env:
      DATABASE_URL: "${DATABASE_URL}"
      REDIS_URL: "redis://redis:6379"
    depends_on:
      - postgres
      - redis
    health_check:
      type: http
      path: /healthz
      port: 8080
      interval: 10s
      timeout: 5s
      retries: 3
    resources:
      memory: "512m"
      cpus: 1.0
    replicas: 2

  worker:
    image: ghcr.io/myorg/worker:2.4.1
    env:
      QUEUE_NAME: default
    depends_on:
      - redis
    health_check:
      type: command
      command: "python -c 'import worker; worker.ping()'"

  postgres:
    image: postgres:16-alpine
    ports: ["5432:5432"]
    volumes: [pgdata:/var/lib/postgresql/data]
    env: { POSTGRES_DB: myapp, POSTGRES_USER: myapp }
    health_check: { type: tcp, port: 5432 }

  redis:
    image: redis:7-alpine
    ports: ["6379:6379"]
    health_check: { type: tcp, port: 6379 }

hooks:
  pre_deploy:
    - run: "python manage.py migrate"
      service: api
  post_deploy:
    - run: "curl -s http://localhost:8080/healthz"

environments:
  staging:
    api:
      replicas: 1
      env:
        LOG_LEVEL: debug
  production:
    api:
      replicas: 4
      env:
        LOG_LEVEL: warn
```

The manifest supports three health check types (`http`, `tcp`, `command`), per-service resource limits, replica counts, lifecycle hooks, and per-environment overrides that layer on top of the base service definitions.

## CLI usage

The CLI is installed as `deploy`. All commands read `deploy.yaml` from the current directory unless `--manifest` is specified.

### Deploy services

```
deploy up --env production --strategy rolling
deploy up --env staging --service api --strategy blue-green
deploy up --env production --manifest ./manifests/deploy.yaml
```

The `--strategy` flag selects between `rolling` (update instances one at a time with health checks after each) and `blue-green` (deploy to an inactive slot, health-check it, then switch traffic).

### Roll back

```
deploy rollback --to 2.3.0 --env production
```

Finds the most recent deployment in the given environment and rolls it back to the specified version.

### Status and history

```
deploy status --env production
deploy history --env production --limit 20
```

### Health checks

```
deploy health check --env staging
deploy health check --env staging --service api
```

Runs health checks against deployed services as defined in the manifest. Checks run concurrently with configurable retry count and exponential backoff. Exits non-zero if any service is unhealthy.

### Secrets management

Secrets are encrypted with Fernet (derived from a master password) and stored per-environment in `.vault` files.

```
deploy secrets set DATABASE_URL=postgres://user:pass@db:5432/app --env production
deploy secrets get DATABASE_URL --env production
deploy secrets list --env production
```

### Generate Docker Compose

```
deploy compose generate --env production -o docker-compose.prod.yml
deploy compose generate
```

Translates the deployment manifest into a Docker Compose file, applying environment-specific overrides (replica counts, image tags, env vars). Named volumes are extracted automatically.

### Monitoring API

```
deploy serve --port 8000
```

Starts a FastAPI server with these endpoints:

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Server health check |
| GET | `/deployments` | List deployments (filter by `?environment=`) |
| GET | `/deployments/{id}` | Deployment detail with event log |
| GET | `/services?environment=` | Current service status per environment |
| POST | `/deploy` | Trigger a deployment (returns 202, runs in background) |

## Configuration

All configuration is via environment variables. Copy `.env.example` to get started:

```
DEPLOY_ENV=development
DEPLOY_CONFIG_DIR=./config
DEPLOY_SECRETS_DIR=./.secrets
DEPLOY_DB_PATH=./deployments.db
DEPLOY_MASTER_PASSWORD=change-me-in-production
DEPLOY_LOG_LEVEL=INFO
DEPLOY_MONITORING_PORT=8000
```

`DEPLOY_MASTER_PASSWORD` is required for any secrets operations. The secrets directory and DB file are created automatically on first use.

## Architecture

```
src/deploy_orchestrator/
    cli.py                  # Click CLI — top-level commands and subgroups
    config.py               # Pydantic config from env vars
    db.py                   # SQLite deployment database

    core/
        manifest.py         # Pydantic models for deploy.yaml parsing
        engine.py           # Deployment engine — orchestrates strategy + hooks
        hooks.py            # Pre/post deploy lifecycle hooks
        state.py            # Deployment state tracking

    deployment/
        rolling.py          # Rolling update strategy
        blue_green.py       # Blue-green with traffic switching
        rollback.py         # Rollback manager

    health/
        checker.py          # Orchestrator with retry + exponential backoff
        http_check.py       # HTTP endpoint checks
        tcp_check.py        # TCP port checks
        command_check.py    # Shell command checks

    compose/
        generator.py        # Manifest-to-Compose YAML generator
        templates.py        # Predefined service templates
        validator.py        # Compose file validation

    secrets/
        vault.py            # Encrypted per-environment secret storage
        crypto.py           # Fernet encryption, key derivation

    environments/
        manager.py          # YAML-based env config with inheritance
        inheritance.py      # Config inheritance chain resolution

    monitoring/
        app.py              # FastAPI application factory
        routes.py           # REST API endpoints
        history.py          # Deployment history queries
```

## Development

```
pip install -e ".[dev]"
pytest
ruff check src/ tests/
mypy src/
```

## License

MIT
