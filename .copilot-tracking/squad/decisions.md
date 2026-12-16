---
description: "Append-only log of squad decisions and their rationale"
---

# Squad Decisions

Entries are appended below in chronological order. Each entry records the decision, its rationale, the turn it was made on, and a reference to an ADR when the decision is architecturally significant. Council Verdicts use the `## Council Verdict <timestamp> <topic-id>` heading and the schema in `skills/squad/references/rules/squad-council.md`; Discovery Verdicts and Intake Readiness Verdicts use their own headings and schemas from `skills/squad/references/rules/squad-discovery-gate.md` and `skills/squad/references/rules/squad-intake-gate.md`. Prior entries are never edited or removed.

## Initialization 2026-12-15T17:39:13.6098300+00:00

* Turn: 1
* Provenance: full +fabric +cloud-native +foundry
* Model routing: off
* Pack resources: microsoft-foundry=available; use-ai-gateway=declined; azure-aigateway=available; caira=declined; foundry-iq=declined; appinsights-instrumentation=available; agentops-agent=declined; eval-faq=declined; agentops-config=declined; agentops-eval=declined; agentops-report=declined; agentops-governance=declined; agt-policy-authoring=declined; semantic-model-authoring=declined; powerbi-report-cli=declined; e2e-medallion-architecture=declined; sqldw-cli=declined; sqldb-cli=declined; eventhouse-cli=declined; eventstream-cli=declined; activator-cli=declined; spark-cli=declined; dataflows-cli=declined; onelake-catalog-cli=declined; databricks-migration=declined; synapse-migration=declined; hdinsight-migration=declined; pipeline-migration=declined

## Council Verdict 2026-12-15T17:54:09.5619576+00:00 setup-best-practices-2026-12-15

* Topic: Is the R4T Colis Express project (Terraform IaC, GitHub CI/CD, dev on subscription 51398503) fully configured with WAF/CAF best practices?
* Proposal Ref: docs/deploiement.md
* Council Members Dispatched: architect, security, cost-manager
* Council Members Not Proposed: product-owner — Infrastructure and CI/CD setup review; no backlog or product-fit decision involved; rai — No AI behaviour or model deployment configured yet (model_deployments empty); RAI to be reviewed when models are chosen
* Verdict: Stop

### Findings by Role

| Role | Verdict | Risk | Blocking Issues | Conditions | Suggested Follow-ups |
|------|---------|------|-----------------|------------|----------------------|
| architect | Conditional | Risk: Medium | main is public and unprotected while CD is active; Resource providers not registered; Fabric adoption needs capacity admin; Checkov never run although required | Bootstrap applied with main ruleset and dev environment limited to main before any Azure variable; Providers registered and Fabric tenant settings enabled; Adoption plan with 0 destroy/0 replace, green CD then empty second plan; Checkov green or each failure justified; prevent_destroy or deletion guard on Fabric SQL DB and workspace; Exemption tags removed or documented; CI/CD boundary fixed; separate plan identity or ADR; Budget actually deployed and capacity suspension rule decided; App auth and SQL migrations decided in ADR and coded, or deferred with owner; Diagram and architecture.md aligned with infra; Position-to-map latency under 10 s measured before demo | Clarify Fabric Maps item vs map in the tour app; Confirm who can create Entra app registrations |
| security | Block | Risk: High | pull_request OIDC subject maps to the fully privileged dev deploy identity (environment protection bypass) | Move pull_request federated credential to a read-only plan identity or remove it and disable plan-dev; Isolate deploy identities and state from the workload RG, or operator-owned locks; No PII/UPN through GitHub variables (allowlist env, environment secrets), verified in a run log; ABAC condition as role allowlist plus principal-type limit; Entra auth enforced on tour, terrain, api before non-placeholder images; Checkov green, ruleset active with integration_id before deploy variables, Dependabot enabled; Placeholders in example and docs; MFA confirmed on admin account; Qualified human security sign-off | Pin @microsoft/powerbi-modeling-mcp version and review .agents/skills; Reduce Fabric workspace roles of workloads; disable App Insights local auth |
| cost-manager | Conditional | Risk: Medium | No end-of-event teardown runbook; about 860-1160 USD/month if left running | Set BUDGET_CONTACT_EMAILS and verify the budget exists; Resize budget to about 100 and add a 50% actual threshold; Decide on Bastion and the jumpbox VM with an owner; Reviewed end-of-event teardown runbook; Scheduled F4 suspend or a named owner; Priced token rate, lowered quota and spend alert before any Foundry model; Inventory the RG for resources outside Terraform | Consider ai_search_enabled=false until Foundry IQ is needed |

### Synthesis

* Blocking Issues: (architect) main is public and unprotected while CD is active; (architect) Resource providers not registered; Fabric adoption needs capacity admin; (architect) Checkov never run although required; (security) pull_request OIDC subject maps to the fully privileged dev deploy identity (environment protection bypass); (cost-manager) No end-of-event teardown runbook; about 860-1160 USD/month if left running
* Conditions: (architect) Bootstrap applied with main ruleset and dev environment limited to main before any Azure variable; (architect) Providers registered and Fabric tenant settings enabled; (architect) Adoption plan with 0 destroy/0 replace, green CD then empty second plan; (architect) Checkov green or each failure justified; (architect) prevent_destroy or deletion guard on Fabric SQL DB and workspace; (architect) Exemption tags removed or documented; CI/CD boundary fixed; separate plan identity or ADR; (architect) Budget actually deployed and capacity suspension rule decided; (architect) App auth and SQL migrations decided in ADR and coded, or deferred with owner; (architect) Diagram and architecture.md aligned with infra; (architect) Position-to-map latency under 10 s measured before demo; (security) Move pull_request federated credential to a read-only plan identity or remove it and disable plan-dev; (security) Isolate deploy identities and state from the workload RG, or operator-owned locks; (security) No PII/UPN through GitHub variables (allowlist env, environment secrets), verified in a run log; (security) ABAC condition as role allowlist plus principal-type limit; (security) Entra auth enforced on tour, terrain, api before non-placeholder images; (security) Checkov green, ruleset active with integration_id before deploy variables, Dependabot enabled; (security) Placeholders in example and docs; MFA confirmed on admin account; (security) Qualified human security sign-off; (cost-manager) Set BUDGET_CONTACT_EMAILS and verify the budget exists; (cost-manager) Resize budget to about 100 and add a 50% actual threshold; (cost-manager) Decide on Bastion and the jumpbox VM with an owner; (cost-manager) Reviewed end-of-event teardown runbook; (cost-manager) Scheduled F4 suspend or a named owner; (cost-manager) Priced token rate, lowered quota and spend alert before any Foundry model; (cost-manager) Inventory the RG for resources outside Terraform
* Suggested Follow-ups: (architect) Clarify Fabric Maps item vs map in the tour app; (architect) Confirm who can create Entra app registrations; (security) Pin @microsoft/powerbi-modeling-mcp version and review .agents/skills; (security) Reduce Fabric workspace roles of workloads; disable App Insights local auth; (cost-manager) Consider ai_search_enabled=false until Foundry IQ is needed

### Implementation Gate

* Permits Implementation Dispatch: no (Stop)
* Conditions Outstanding: 25

## 2026-12-16T00:19:13Z User override of council Stop for remediation and dev deployment

* Turn: 3
* Rationale: Dorian explicitly ordered to push, deploy dev and fix the security conditions (go fix ca alors). Deployment ran inline because the deployer endpoint was blocked by connection-isolation-unavailable; remediation C1-C4, C6, C7 and cost C1/C2 implemented by Theta; C5 (app auth) and C8 (human sign-off) remain open.
