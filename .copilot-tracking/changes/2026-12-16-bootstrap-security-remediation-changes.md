# Changes — remédiation sécurité du bootstrap (council `setup-best-practices-2026-12-15`, verdict Stop)

- Author: Theta (`iac-author`), 16/12/2026
- Decision Ref: `.copilot-tracking/squad/decisions.md#council-verdict-2026-12-15t17540956195760000-setup-best-practices-2026-12-15`
- Order: « go fix ça alors » (Dorian, administrateur du dépôt)
- Scope: files only. No `terraform apply`, no Azure or GitHub write, no commit or push.

## Files

| File | Change |
|---|---|
| `infra/bootstrap/main.tf` | Read-only plan UAMI per environment, `pull_request` FIC moved onto it (Reader on the env RG, Storage Blob Data Reader on its state container). ABAC allowlist (12 GUIDs, verified with `az role definition list`) plus `PrincipalType` ∈ {ServicePrincipal, Group} on write and delete. One state container per environment (`tfstate-<env>`). Locks: CanNotDelete on the state account, ReadOnly on deploy and plan UAMIs. Precondition: the CI/CD RG must not be a workload RG. `https_traffic_only_enabled = true`, inline Checkov skips with reasons. |
| `infra/bootstrap/github.tf` | Variables limited to non-sensitive values. `AZURE_CLIENT_ID` is environment-only; `AZURE_PLAN_CLIENT_ID` is repository-level. Secrets (`github_actions_environment_secret` and `github_actions_secret` for the PR plan): `FABRIC_CAPACITY_ADMINS`, `FABRIC_WORKSPACE_ADMINS`, `TEAM_GROUP_OBJECT_ID`, `BUDGET_CONTACT_EMAILS`, `APIM_PUBLISHER_EMAIL`, `EVENTS_API_URL`. New `FABRIC_CAPACITY_NAME` variable. Two rulesets: `main` (PR, code-owner review, admin bypass in `pull_request` mode) and `main-required-checks` (no bypass, `integration_id = 15368`). Variables and secrets `depends_on` the rulesets. `for_each` keys depend only on input variables (the old filter on unknown values would have failed on the first plan). |
| `infra/bootstrap/variables.tf` | `budget_contact_emails`, `environments.*.fabric_capacity_name` / `events_api_url`, descriptions. |
| `infra/bootstrap/outputs.tf` | `tfstate_containers`, plan identity IDs, per-env `backend_config`, sensitive `adoption_variables`. |
| `infra/bootstrap/terraform.tfvars.example` | Placeholders only; dedicated CI/CD RG (`""`); `register_resource_providers = true`. |
| `infra/bootstrap/tests/bootstrap.tftest.hcl` | New: 8 mocked runs. |
| `.github/actions/terraform-init/action.yml` | No `toJSON(vars)`/`GH_VARS`. Explicit inputs (variables vs secrets), `::add-mask::` on each element of the JSON secrets, capacity check by name. |
| `.github/workflows/ci.yml` | `plan-dev` uses `AZURE_PLAN_CLIENT_ID`, skips forks and Dependabot. Checkov action repinned to v12.3151.0 (Checkov 3.4.15), CLI and SARIF output. Bootstrap tests added. |
| `.github/workflows/cd.yml`, `drift.yml` | Explicit inputs. `fromJSON(needs.infra.outputs.outputs \|\| '{}')` guard. |
| `.github/workflows/capacity.yml` | Capacity selected by `FABRIC_CAPACITY_NAME`; waits for the final state. |
| `.github/CODEOWNERS`, `.github/dependabot.yml` | New. |
| `infra/budget.tf`, `infra/variables.tf`, `infra/environments/dev.tfvars` | Budget 100; alerts at 50 % actual, 80 % forecasted, 100 % actual. The budget is absent from the dev state (count 0), so the dev plan stays empty. |
| `docs/deploiement.md` | v0.2: identities, variables vs secrets, locks, rulesets, verification commands, `-migrate-state` procedure, admin UPN removed. |

## Validation (local, 16/12/2026)

- `terraform fmt -recursive -check infra`: exit 0
- `terraform -chdir=infra/bootstrap init -backend=false` and `validate`: Success
- `terraform -chdir=infra validate`: Success
- `terraform -chdir=infra test`: 13 passed, 0 failed
- `terraform -chdir=infra/bootstrap test`: 8 passed, 0 failed
- TFLint `infra` and `infra/bootstrap` (`--config=../.tflint.hcl`): exit 0, no findings
- actionlint on the 4 workflows (absolute paths): exit 0
- Checkov 3.4.14 (local venv; `rustworkx` stubbed and `CHECKOV_GRAPH_FRAMEWORK=NETWORKX` on the ARM64 host):
  - `-d infra --config-file .checkov.yaml`: 33 passed, 0 failed
  - bootstrap without the repo config: 12 passed, 0 failed, 8 skipped (inline)

## Not verified

- Checkov 3.4.15 in CI (job `iac-security`).
- Whether a Reader-only plan completes. The plan identity has no Fabric workspace role, which would need a change in `infra/fabric.tf`.
- Secret masking in a real run log.
- The Fabric state value after `suspend` (`Paused` or `Suspended`; both are accepted).
