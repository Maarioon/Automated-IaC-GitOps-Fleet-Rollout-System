# Automated Infrastructure-as-Code & GitOps Fleet Rollout System

Roll changes across dev, staging and prod fleets in waves with drift detection, blast-radius limits and alert suppression during rollouts.

![Architecture](docs/architecture.svg)

## Problem

Managing many environments and clusters by hand causes drift, 'works in staging' surprises and risky hotfixes. Failed applies leave half-created resources, shared-module changes hit dozens of services, and normal restarts bury real alerts.

## Architecture

- Terraform state lives in S3 with a DynamoDB lock table; CI runs `plan` on pull requests and `apply` per wave after approval.
- The wave planner orders targets (canary environment first, then increasing percentages) and stops at the first failed wave.
- The drift detector compares desired manifests with live state and classifies drift as `manual-change` or `missing`.
- An alert filter suppresses known rollout noise (rolling restarts) but never suppresses sustained error-rate alerts.

| Component | Role |
|---|---|
| `fleet/waves.py` | Plans rollout waves from fleet size and risk tier; enforces max blast radius per wave |
| `fleet/drift.py` | Desired vs live comparison |
| `fleet/alerts.py` | Rollout-aware alert suppression |
| `terraform/` | Remote state bucket and lock table |
| .github/workflows/ | Plan on PR, gated apply |

## Operational challenges and how this design handles them

| Challenge | Approach |
|---|---|
| State locks, partial applies | DynamoDB lock; apply is per wave and stops on failure so recovery scope is one wave |
| Shared-module blast radius | Wave 1 is a single canary target; no wave exceeds the configured percentage |
| Alert fatigue | Known restart noise is suppressed during an active rollout window only |

## Getting started

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

## How to prove it works

- `pytest` covers wave planning, drift classification and suppression rules.
- `terraform validate`.

## Layout

```
src dirs   fleet
terraform/  infrastructure
other       .github
tests/      unit tests
```

## License

MIT
