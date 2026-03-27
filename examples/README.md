# Examples

| File | Description |
|------|-------------|
| `sample_manifest.yaml` | Complete deployment manifest with services, health checks, hooks |
| `basic_deploy.py` | Deploy all services using the orchestration engine |
| `blue_green_deploy.py` | Zero-downtime deployment with blue-green traffic switching |
| `multi_env_setup.py` | Environment configuration with inheritance (base → staging → prod) |

## Running

```bash
# Install the package first
pip install -e .

# Basic deployment
python examples/basic_deploy.py

# Blue-green deployment
python examples/blue_green_deploy.py

# Multi-environment config setup
python examples/multi_env_setup.py
```
