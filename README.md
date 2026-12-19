# Automated Infrastructure-as-Code & GitOps Fleet Rollout System

> **New here? Start with the [step-by-step guide](docs/STEP-BY-STEP.md)** and the **[hands-on walkthrough](docs/WALKTHROUGH.md).** The guide walks through prerequisites, setup, building each component, deploying, verifying, troubleshooting and adapting the project to your own.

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

Full detail, with Windows and macOS/Linux commands, expected output and troubleshooting, is in the [step-by-step guide](docs/STEP-BY-STEP.md). The short version:

1. Install Git and Python 3.11+ (add Docker Desktop and Terraform if the guide's prerequisites list them).
2. Clone and enter the repo: `git clone https://github.com/Maarioon/Automated-IaC-GitOps-Fleet-Rollout-System.git` then `cd` into it.
3. Create and activate a virtual environment: `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (macOS/Linux).
4. Install and test:

```bash
pip install -r requirements-dev.txt && python -m pytest
cd terraform && terraform init -backend=false && terraform validate
```

5. Continue with *Build and understand it, step by step* in the guide to run the stack, deploy and adapt it.

## How to prove it works

- `pytest` covers wave planning, drift classification and suppression rules.
- `terraform validate`.

## Layout

Every tracked file and what it is for (the step-by-step guide explains each one in depth):

| Path | What it is |
|---|---|
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.github/workflows/rollout.yml` | YAML configuration |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `fleet/alerts.py` | Rollout-aware alert suppression: hide known noise, never hide real degradation. |
| `fleet/drift.py` | Compare desired and live resource attributes. |
| `fleet/waves.py` | Rollout wave planning with a blast-radius cap. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/main.tf` | Terraform configuration (5 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/test_core.py` | Unit tests (4 test functions) |

## License

MIT
