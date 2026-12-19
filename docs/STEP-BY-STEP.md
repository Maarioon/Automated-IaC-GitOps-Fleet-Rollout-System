# Automated Infrastructure-as-Code & GitOps Fleet Rollout System: step-by-step guide

> Follow this document from top to bottom and you will have the whole project running on your own machine, understand every moving part, and know exactly what to change to build your own version. Commands are given for **Windows PowerShell** and for **macOS / Linux (bash)** wherever they differ.

## Contents

1. [What you are building](#what-you-are-building)
2. [Prerequisites](#prerequisites)
3. [Get the code](#get-the-code)
4. [Project map: what every file is for](#project-map-what-every-file-is-for)
5. [Set up your local environment](#set-up-your-local-environment)
6. [Build and understand it, step by step](#build-and-understand-it-step-by-step)
7. [Deploy the infrastructure](#deploy-the-infrastructure)
8. [Verify it works](#verify-it-works)
9. [How the CI pipeline protects you](#how-the-ci-pipeline-protects-you)
10. [Make it your own](#make-it-your-own)
11. [Troubleshooting](#troubleshooting)
12. [Clean up](#clean-up)
13. [Further reading](#further-reading)

## What you are building

Roll changes across dev, staging and prod fleets in waves with drift detection, blast-radius limits and alert suppression during rollouts.

**The problem it solves.** Managing many environments and clusters by hand causes drift, 'works in staging' surprises and risky hotfixes. Failed applies leave half-created resources, shared-module changes hit dozens of services, and normal restarts bury real alerts.

![Architecture](architecture.svg)

*Figure 1: the architecture you will assemble. The same diagram, with a written walkthrough of every box and arrow, is in [architecture.md](architecture.md).*

| | |
|---|---|
| Difficulty | Intermediate |
| Time to reproduce | 3 to 5 hours including cloud deployment |
| What you need | Git, Python 3.11+, Terraform 1.5+, AWS CLI v2 |
| Cloud cost | Deploying the Terraform creates billable AWS resources; see [Clean up](#clean-up). Running the tests costs nothing. |

**How much has been verified.** The unit tests pass (4 tests on the last run). `terraform validate` passes for the Terraform in this repo, but it has **not** been applied to a real AWS account by the author, so read the plan carefully before you apply. Anything not listed here is a design described in the documentation rather than something measured.

## Prerequisites

Install each tool below, then run its check command. Every check should print a version number rather than an error.

| Tool | Windows (PowerShell) | macOS (Homebrew) | Check |
|---|---|---|---|
| Git | `winget install --id Git.Git -e` | `brew install git` | `git --version` |
| Python 3.12+ | `winget install --id Python.Python.3.12 -e` | `brew install python@3.12` | `python --version` |
| Terraform 1.6.0+ | `winget install --id Hashicorp.Terraform -e` | `brew install hashicorp/tap/terraform` | `terraform version` |
| AWS CLI v2 | `winget install --id Amazon.AWSCLI -e` | `brew install awscli` | `aws --version` |

On Linux use your package manager (`apt`, `dnf`, ...) or the vendor's download page for the same tools.

**An AWS account** is also required for the deployment steps. Create one at <https://aws.amazon.com>, then create an IAM user or SSO profile for yourself (do not use the root user for daily work), and configure it:

```bash
aws configure sso        # recommended: short-lived credentials
# or: aws configure         # access key + secret for an IAM user
aws sts get-caller-identity   # prints the account you are about to change
```
Always run that last command before `terraform apply`. It prints the account ID and ARN that Terraform will act on. **Never paste that account ID into a public repository, issue or screenshot.**

## Get the code

```bash
git clone https://github.com/Maarioon/Automated-IaC-GitOps-Fleet-Rollout-System.git
cd Automated-IaC-GitOps-Fleet-Rollout-System
```
Look around before you run anything:

```bash
ls            # macOS / Linux
dir           # Windows
```
## Project map: what every file is for

| Path | What it is |
|---|---|
| `.editorconfig` | Editor formatting rules |
| `.github/workflows/ci.yml` | GitHub Actions pipeline (lint, test, validate on every push and pull request) |
| `.github/workflows/rollout.yml` | YAML configuration |
| `.gitignore` | Files Git must never track (virtualenvs, state, secrets) |
| `LICENSE` | MIT license |
| `README.md` | Project overview |
| `conftest.py` | pytest configuration so tests can import the project from the repo root |
| `docs/architecture.md` | Documentation |
| `docs/architecture.svg` | Architecture diagram (vector) |
| `fleet/__init__.py` | Package marker |
| `fleet/alerts.py` | Rollout-aware alert suppression: hide known noise, never hide real degradation. |
| `fleet/drift.py` | Compare desired and live resource attributes. |
| `fleet/waves.py` | Rollout wave planning with a blast-radius cap. |
| `requirements-dev.txt` | Python dependencies |
| `terraform/.terraform.lock.hcl` | Pinned provider checksums (commit this file) |
| `terraform/main.tf` | Terraform configuration (5 resources) |
| `terraform/versions.tf` | Terraform and provider version pins |
| `tests/__init__.py` | Package marker |
| `tests/test_core.py` | Unit tests (4 test functions) |

## Set up your local environment

**Step 1. Create an isolated Python environment** so this project's packages do not mix with anything else on your machine.

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```
If PowerShell refuses to run the script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and retry.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```
Your prompt now starts with `(.venv)`. Everything you install from here stays inside this folder.

**Step 2. Install the dependencies.**

```bash
pip install -r requirements-dev.txt
```
`requirements-dev.txt` lists exactly what is needed:

```text
pytest>=8
```
**Step 3. Run the tests.** This is the quickest way to prove your environment is correct.

```bash
python -m pytest -v
```
What you should see: every test line ending in `PASSED`, and a final summary like:

```text
4 passed, 1 warning in 0.06s
```
## Build and understand it, step by step

This is the heart of the guide. Each step explains **what** you are building, **why** it is designed that way, and shows the real code from this repository so you can copy the approach for your own project.

### Step 1. Terraform state lives in S3 with a DynamoDB lock table; CI runs plan on pull requests...

**What and why.** Terraform state lives in S3 with a DynamoDB lock table; CI runs `plan` on pull requests and `apply` per wave after approval.

**Implemented in Terraform.** This step is infrastructure, so it is built by these resources (see the full variable and resource tables in [Deploy the infrastructure](#deploy-the-infrastructure)):

| Resource | Name | Purpose |
|---|---|---|
| `aws_s3_bucket` | `state` | S3 bucket |
| `aws_s3_bucket_versioning` | `state` | Turns on object versioning for a bucket |
| `aws_s3_bucket_server_side_encryption_configuration` | `state` | Default encryption for a bucket |
| `aws_s3_bucket_public_access_block` | `state` | Blocks all public access to a bucket |
| `aws_dynamodb_table` | `lock` | DynamoDB table |

To build this step yourself: copy the resource blocks into your own `.tf` file, change the names, run `terraform validate`, then `terraform plan` and read the plan before applying.

**Checkpoint 1.** Re-read the files above and confirm you can explain what each one does before moving on. If a test fails, the failure message names the exact function and the expected value.

### Step 2. The wave planner orders targets (canary environment first, then increasing...

**What and why.** The wave planner orders targets (canary environment first, then increasing percentages) and stops at the first failed wave.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 3. The drift detector compares desired manifests with live state and classifies drift as...

**What and why.** The drift detector compares desired manifests with live state and classifies drift as `manual-change` or `missing`.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 4. An alert filter suppresses known rollout noise (rolling restarts) but never suppresses...

**What and why.** An alert filter suppresses known rollout noise (rolling restarts) but never suppresses sustained error-rate alerts.

**Status of this step.** This repository documents the step as part of the design, but does not ship a separate source file for it. To build it yourself: write the smallest module or script that does exactly this one job, give it a unit test in `tests/` that fails first, then connect it to the neighbouring steps using the data shapes shown in the surrounding code.

### Step 5. Supporting files that wire the pieces together

**What and why.** Supporting files that wire the pieces together

**Files for this step:** `fleet/alerts.py`, `fleet/drift.py`, `fleet/waves.py`

`fleet/alerts.py` explained: Rollout-aware alert suppression: hide known noise, never hide real degradation.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `should_page` | def | `(alert: dict, rollout_active: bool, error_rate: float, max_error_rate: float=0.02) -> bool` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `should_page` (line 7)
  - **Takes** `alert` (`dict`), `rollout_active` (`bool`), `error_rate` (`float`), `max_error_rate` (`float`)
  - **Decides on** `error_rate > max_error_rate`; `rollout_active and alert['name'] in NOISY`
  - **Returns** `alert.get('severity') in ('critical', 'high')`; `True`; `False`

<details>
<summary><code>fleet/alerts.py</code> (12 lines) &mdash; click to read the full file</summary>

```python
"""Rollout-aware alert suppression: hide known noise, never hide real degradation."""
from __future__ import annotations

NOISY = {"PodRestart", "TargetDeregistered", "AutoscalingEvent"}


def should_page(alert: dict, rollout_active: bool, error_rate: float, max_error_rate: float = 0.02) -> bool:
    if error_rate > max_error_rate:
        return True                                  # sustained degradation always pages
    if rollout_active and alert["name"] in NOISY:
        return False
    return alert.get("severity") in ("critical", "high")
```

</details>

`fleet/drift.py` explained: Compare desired and live resource attributes.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `detect` | def | `(desired: dict[str, dict], live: dict[str, dict]) -> list[dict]` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `detect` (line 5)
  - **Takes** `desired` (`dict[str, dict]`), `live` (`dict[str, dict]`)
  - **Decides on** `have is None`; `have.get(k) != v`
  - **Returns** `sorted(out, key=lambda d: (d['resource'], d['kind']))`

<details>
<summary><code>fleet/drift.py</code> (17 lines) &mdash; click to read the full file</summary>

```python
"""Compare desired and live resource attributes."""
from __future__ import annotations


def detect(desired: dict[str, dict], live: dict[str, dict]) -> list[dict]:
    out = []
    for name, want in desired.items():
        have = live.get(name)
        if have is None:
            out.append({"resource": name, "kind": "missing"})
            continue
        for k, v in want.items():
            if have.get(k) != v:
                out.append({"resource": name, "kind": "manual-change", "attr": k, "desired": v, "live": have.get(k)})
    for name in live.keys() - desired.keys():
        out.append({"resource": name, "kind": "unmanaged"})
    return sorted(out, key=lambda d: (d["resource"], d["kind"]))
```

</details>

`fleet/waves.py` explained: Rollout wave planning with a blast-radius cap.

| Name | Kind | Signature | Notes |
|---|---|---|---|
| `plan` | def | `(targets: list[str], canary: str, max_pct: float=0.25, first_pct: float=0.1) -> list[list[str]]` | Raises: `ValueError('canary must be one of the targets')` |
| `run` | def | `(waves: list[list[str]], apply) -> dict` | see source |

**Reading guide.** Read the code in this order; each entry says what the function takes, what it decides, what it calls and what it gives back, so you can follow the logic before reading the lines.

- `plan` (line 7)
  - **Takes** `targets` (`list[str]`), `canary` (`str`), `max_pct` (`float`), `first_pct` (`float`)
  - **Decides on** `canary not in targets`; `i < len(rest)`
  - **Calls** `ValueError`, `floor`, `ceil`
  - **Returns** `waves`
  - **Raises** `ValueError('canary must be one of the targets')`
- `run` (line 22)
  - **Takes** `waves` (`list[list[str]]`), `apply`
  - **Decides on** `failed`
  - **Calls** `extend`, `apply`
  - **Returns** `{'status': 'complete', 'applied': done}`; `{'status': 'halted', 'wave': n, 'failed': failed, 'applied': done}`

<details>
<summary><code>fleet/waves.py</code> (29 lines) &mdash; click to read the full file</summary>

```python
"""Rollout wave planning with a blast-radius cap."""
from __future__ import annotations

import math


def plan(targets: list[str], canary: str, max_pct: float = 0.25, first_pct: float = 0.1) -> list[list[str]]:
    if canary not in targets:
        raise ValueError("canary must be one of the targets")
    rest = [t for t in sorted(targets) if t != canary]
    waves = [[canary]]
    cap = max(1, math.floor(len(targets) * max_pct))
    i, size = 0, max(1, math.ceil(len(targets) * first_pct))
    while i < len(rest):
        size = min(size, cap)
        waves.append(rest[i:i + size])
        i += size
        size *= 2
    return waves


def run(waves: list[list[str]], apply) -> dict:
    done = []
    for n, w in enumerate(waves, 1):
        failed = [t for t in w if not apply(t)]
        if failed:
            return {"status": "halted", "wave": n, "failed": failed, "applied": done}
        done.extend(w)
    return {"status": "complete", "applied": done}
```

</details>

**Checkpoint 5.** Run `python -m pytest -v` again; the tests that exercise these files must still pass. If a test fails, the failure message names the exact function and the expected value.

## Deploy the infrastructure

> **Read this first.** The commands below create real AWS resources in your account, and some of them cost money while they exist. `terraform plan` is free and changes nothing, so always run it and read it before `apply`. When you finish experimenting run `terraform destroy` (see [Clean up](#clean-up)).

### Terraform root: `terraform`

Files: `main.tf`, `versions.tf`. Providers: aws.

**Resources it creates and why each exists**

| Resource | Name | Purpose |
|---|---|---|
| `aws_s3_bucket` | `state` | S3 bucket |
| `aws_s3_bucket_versioning` | `state` | Turns on object versioning for a bucket |
| `aws_s3_bucket_server_side_encryption_configuration` | `state` | Default encryption for a bucket |
| `aws_s3_bucket_public_access_block` | `state` | Blocks all public access to a bucket |
| `aws_dynamodb_table` | `lock` | DynamoDB table |

**Step 1. Move into the folder and download the providers**

```bash
cd terraform
terraform init
```
`init` downloads the provider plugins and prepares the working directory. It is safe to run repeatedly.

**Step 2. Format and validate** (catches typos and wrong argument names without touching AWS)

```bash
terraform fmt -check
terraform validate
```
You should see `Success! The configuration is valid.`

**Step 3. (Optional) override variables.** Create `terraform.tfvars` next to the `.tf` files. It is git-ignored, so values stay private:

```hcl
# no variables to set
```
**Step 4. Preview the changes**

```bash
terraform plan -out tfplan
```
Read the list. `+` means create, `~` update in place, `-` destroy. On a first run you should see only `+` lines. If you see anything you do not understand, stop and ask before continuing.

**Step 5. Apply exactly the plan you reviewed**

```bash
terraform apply tfplan
```
**Step 6. Confirm the result**

```bash
terraform output
terraform state list
```
<details>
<summary><code>terraform/main.tf</code> (43 lines) &mdash; click to read the full file</summary>

```hcl
provider "aws" {
  region = "us-east-1"
}

data "aws_caller_identity" "me" {}

resource "aws_s3_bucket" "state" {
  bucket = "tfstate-${data.aws_caller_identity.me.account_id}"
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "state" {
  bucket = aws_s3_bucket.state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_dynamodb_table" "lock" {
  name         = "tf-locks"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"
  attribute {
    name = "LockID"
    type = "S"
  }
}
```

</details>

<details>
<summary><code>terraform/versions.tf</code> (9 lines) &mdash; click to read the full file</summary>

```hcl
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.60"
    }
  }
}
```

</details>

## Verify it works

The tests are the executable specification of the behaviour. Run them all, then one file or one test while you work:

```bash
python -m pytest -v
python -m pytest tests/ -k <word-in-test-name> -v
```
| Test file | Test | What it proves |
|---|---|---|
| `tests/test_core.py` | `test_waves_start_with_canary_and_respect_cap` | Waves start with canary and respect cap. |
| `tests/test_core.py` | `test_run_halts_at_first_failed_wave` | Run halts at first failed wave. |
| `tests/test_core.py` | `test_drift_classification` | Drift classification. |
| `tests/test_core.py` | `test_suppression_never_hides_real_errors` | Suppression never hides real errors. |

To see that a test genuinely protects behaviour, break the code on purpose (for example change a threshold constant), run the tests, watch the matching test fail with a clear message, then undo the change.

**Further checks suggested by the project:**

- `pytest` covers wave planning, drift classification and suppression rules.
- `terraform validate`.

## How the CI pipeline protects you

`.github/workflows/ci.yml` runs automatically on every push and pull request on GitHub, so nobody can merge code that breaks the checks. Its steps, in order:


Open the **Actions** tab of your fork to watch it run. A red cross means a step failed; click it to read the log, fix the cause locally with the same command, and push again.

<details>
<summary><code>.github/workflows/ci.yml</code> (28 lines) &mdash; click to read the full file</summary>

```yaml
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -q

  terraform:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: 1.9.8 }
      - run: terraform -chdir=terraform fmt -check -recursive
      - run: terraform -chdir=terraform init -backend=false -input=false
      - run: terraform -chdir=terraform validate
```

</details>

## Make it your own

Follow this checklist to turn the project into your own, not a copy of mine:

1. **Fork or copy.** Click *Fork* on GitHub (or `git clone` then delete `.git` and run `git init`) so history starts clean.
2. **Rename identifiers.** Search for the project's resource and package names and replace them with yours: `git grep -n "<old-name>"`.
3. **Set your own values.** Put your region, domain names and sizing in `terraform.tfvars`; nothing account-specific is committed. Never commit state files or credentials.
4. **Change one resource at a time.** Edit a `.tf` file, run `terraform plan`, read the diff, apply, and commit. Small steps are easy to roll back.
5. **Keep the tests green.** They are your safety net when you change thresholds, schemas or rules.
6. **Update the diagram** in `docs/architecture.svg` and the notes in `docs/architecture.md` whenever the design changes, so the documentation stays true.
7. **Never commit secrets or account IDs.** Use environment variables or a secret manager; `.gitignore` already excludes common secret files.

### Design decisions you should understand before changing anything

| Challenge | Approach |
|---|---|
| State locks, partial applies | DynamoDB lock; apply is per wave and stops on failure so recovery scope is one wave |
| Shared-module blast radius | Wave 1 is a single canary target; no wave exceeds the configured percentage |
| Alert fatigue | Known restart noise is suppressed during an active rollout window only |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python` is not recognized | Python not on PATH | Reinstall and tick *Add python.exe to PATH*; or use `py` on Windows |
| `ModuleNotFoundError` when running tests | Virtual environment not active or dependencies not installed | Activate `.venv`, then re-run the install command |
| PowerShell: *running scripts is disabled* | Execution policy | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `pytest` collects 0 tests | Wrong directory | Run it from the repository root, where `conftest.py` lives |
| `Error: No valid credential sources found` | AWS credentials missing or expired | `aws sso login` or `aws configure`, then `aws sts get-caller-identity` |
| `AccessDenied` during apply | The IAM identity lacks permission | Attach the permissions the failing service needs; the message names the action |
| `BucketAlreadyExists` / name taken | S3 and some other names are global | Add a unique suffix variable to the name |
| `Error acquiring the state lock` | A previous run was interrupted | Confirm nobody else is running, then `terraform force-unlock <ID>` |
| Plan wants to destroy something unexpectedly | Resource renamed or moved | Use `terraform state mv` or a `moved` block instead of recreating |
| Provider download fails (`PROTOCOL_ERROR`, timeout) | Flaky network | Re-run `terraform init`; set `TF_PLUGIN_CACHE_DIR` to cache providers |

## Clean up

Destroy cloud resources as soon as you finish so they stop costing money:

```bash
terraform destroy
```
Review the list, type `yes`, and wait. Afterwards check the AWS console (or `terraform state list`, which should be empty). Some resources such as KMS keys are scheduled for deletion after a waiting period; that is normal.

Leave the Python environment with `deactivate` and delete the `.venv` folder when you no longer need it.

## Further reading

- [Terraform AWS provider docs](https://registry.terraform.io/providers/hashicorp/aws/latest/docs)
- [Argo CD and Argo Rollouts docs](https://argo-rollouts.readthedocs.io/)
- [pytest documentation](https://docs.pytest.org/)
- [AWS documentation](https://docs.aws.amazon.com/)
- [GitHub Actions documentation](https://docs.github.com/actions)

- Architecture write-up for this repo: [architecture.md](architecture.md)

