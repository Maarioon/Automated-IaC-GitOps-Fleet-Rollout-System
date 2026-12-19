# Hands-on walkthrough: roll an infrastructure change across 20 accounts without breaking all of them

Applying one Terraform change to one account is easy. Applying it to **a fleet** (dozens of accounts or clusters) is where a single mistake becomes an outage everywhere. This project shows the controls that make fleet changes safe: **wave planning** with a blast-radius cap and a canary first, a **halt-on-failure runner**, **drift detection**, **alert suppression during rollouts that never hides real degradation**, a **remote Terraform state** foundation, and a GitHub Actions workflow with a human approval gate per wave.

Time: about 90 minutes. Python 3.11+ locally; Terraform 1.6+ and a lab AWS account for the state backend.

---

## Step 1. Tests

```powershell
git clone https://github.com/Maarioon/Automated-IaC-GitOps-Fleet-Rollout-System.git
cd Automated-IaC-GitOps-Fleet-Rollout-System
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
```

## Step 2. Plan the waves (`fleet/waves.py`)

`plan(targets, canary, max_pct=0.25, first_pct=0.1)`:

1. The **canary** goes alone in wave 1. It must be one of the targets (otherwise `ValueError`).
2. The rest (sorted by name) go in waves that **start small and double**: the first wave is 10 % of the fleet (at least 1), then 2x, 4x and so on...
3. No wave may exceed the **cap** of 25 % of the fleet (at least 1). That is the blast radius: a bad change can never touch more than a quarter at once.

Real run with 20 accounts (`acct-00` to `acct-19`) and `acct-07` as canary:

```text
wave sizes: [1, 2, 4, 5, 5, 3]
wave 1: ['acct-07']          wave 2: ['acct-00', 'acct-01']  ...
4 accounts, canary a0       -> [1, 1, 1, 1]   (tiny fleets get one at a time)
```

Waves 4 and 5 are capped at 5 (25 % of 20) even though doubling would give 8. Choose the canary as the least critical, most representative account.

## Step 3. Run with a circuit stop (`run`)

`run(waves, apply)` applies each wave and **halts at the first wave with any failure**, reporting which targets failed and what has already been applied. Real run where `acct-12` fails:

```text
{'status': 'halted', 'wave': 5, 'failed': ['acct-12'],
 'applied': ['acct-07', 'acct-00', ..., 'acct-11']}      <- 12 accounts done, 8 untouched
```

With no failures the status is `complete`. The failing target tells you where to look, the applied list tells you what to roll back or leave, and the untouched accounts are safe. Your `apply` callable runs `terraform apply` for that account and returns `True` on success.

## Step 4. Detect drift (`fleet/drift.py`)

Drift is when reality no longer matches the code: someone clicked in the console. `detect(desired, live)` reports:

- `missing`: desired resource not found live,
- `manual-change`: an attribute differs (with the desired and live values),
- `unmanaged`: a live resource that is not in the desired set.

Real run (desired: `b1` versioned and encrypted, `b2` versioned; live: `b1` with versioning off, and an unknown `b3`):

```text
{'resource': 'b1', 'kind': 'manual-change', 'attr': 'versioning', 'desired': True, 'live': False}
{'resource': 'b2', 'kind': 'missing'}
{'resource': 'b3', 'kind': 'unmanaged'}
```

In practice produce `live` from `terraform show -json` or the cloud APIs on a schedule, and open a ticket (or auto-correct) when the list is not empty. Note: `terraform plan -detailed-exitcode` also detects drift for Terraform-managed resources; this model shows the logic and also catches unmanaged resources that Terraform does not know about.

## Step 5. Quiet noise, never hide problems (`fleet/alerts.py`)

During a rollout, pods restart and targets deregister: expected noise that causes alert fatigue. `should_page(alert, rollout_active, error_rate, max_error_rate=0.02)`:

1. If the error rate is above 2 %, **always page**, rollout or not.
2. If a rollout is active and the alert is one of the known noisy names (`PodRestart`, `TargetDeregistered`, `AutoscalingEvent`), suppress it.
3. Otherwise page for `critical` or `high` severity.

Real results:

| Alert | Rollout? | Error rate | Pages? |
|---|---|---|---|
| PodRestart (high) | yes | 0.1 % | **no** (noise) |
| PodRestart (high) | no | 0.1 % | yes |
| PodRestart (low) | yes | 5 % | **yes** (real degradation overrides) |
| DiskFull (critical) | yes | 0.1 % | yes (not in the noisy list) |
| anything low | no | 0.1 % | no |

The rule that matters: suppression is **allowed to reduce noise but never to hide an error-rate breach**.

## Step 6. The state backend (`terraform/main.tf`)

Fleet changes need shared, locked, versioned state:

- `aws_s3_bucket.state` named `tfstate-<account id>`, **versioning on** (recover any earlier state), AES256 encryption, public access fully blocked,
- `aws_dynamodb_table.lock` named `tf-locks` for state locking, so two people (or two pipeline runs) cannot apply at once and corrupt state.

Create these once, then point each stack at them with a `backend "s3"` block (bucket, key per account, `dynamodb_table = "tf-locks"`).

```powershell
aws sso login
cd terraform
terraform init
terraform validate
terraform plan -out tfplan
terraform apply tfplan
```

## Step 7. The pipeline (`.github/workflows/rollout.yml`)

- On **pull requests** the `plan` job runs `terraform init -backend=false` and `terraform validate`: syntax and schema checks with no credentials needed.
- On a manual **workflow_dispatch** with a `wave` input, the `apply` job runs in the `production` **environment**. In GitHub, set required reviewers on that environment, so every wave waits for a person to approve. The job as written only echoes the wave: replace the `echo` with your real `terraform apply` for that wave's accounts (using OIDC role assumption; the workflow already requests `id-token: write`).

## Exercises

1. Write a script that turns `plan()` output into the GitHub `workflow_dispatch` inputs.
2. Add a "bake time" between waves (wait N minutes and check an error-rate gate) in `run`.
3. Add `skip` handling so a known-bad account can be excluded without halting.
4. Feed `detect` from real `terraform show -json` output.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `Error acquiring the state lock` | A previous run crashed | `terraform force-unlock <id>` after confirming nobody is applying |
| Bucket name taken | Global namespace | Change the prefix |
| Apply job never starts | Environment has required reviewers | Approve it in the Actions UI |

## Clean up

Empty the (versioned) state bucket including all versions, then `terraform destroy`.
