---
description: "Squad consumption ledger: members, models, estimated tokens, cost, and AI credits"
---

# Squad Consumption Ledger (Run: b27535d7-docs-02)

## Attribution

| Role | Member | Agent | Model | Model Source | Priced As | Tier |
| ---- | ------ | ----- | ----- | ------------ | --------- | ---- |
| architect | Zeta | System Architecture Reviewer | claude-opus-5.5 | session-inherited | Claude Opus 5.5 | default |
| iac-author | Theta | Squad IaC Author | claude-opus-5.5 | session-inherited | Claude Opus 5.5 | default |
| security | Mu | Security Planner | claude-opus-5.5 | session-inherited | Claude Opus 5.5 | default |
| cost-manager | Psi | Squad Cost Manager | claude-haiku-5.5 | agent-pinned | Claude Haiku 5.5 | default |
| technical-writer | Delta-2 | Squad Technical Writer | claude-haiku-5.5 | agent-pinned | Claude Haiku 5.5 | fast |
| orchestration |  | Squad Scribe | claude-opus-5.5 | session-inherited | Claude Opus 5.5 | mixed |

## Usage & Cost

| Role | Turns | In Tokens | Cached | Cache Wr | Out Tokens | Est. Cost (USD) | Est. Credits | Basis |
| ---- | ----- | --------- | ------ | -------- | ---------- | ---------------- | ------------ | ----- |
| architect | 26 | 520,000 | 2,080,000 | 150,000 | 39,000 | 4.0260 | 402.60 | estimated |
| iac-author | 80 | 4,752,000 | 19,008,000 | 534,000 | 160,000 | 28.6796 | 2,867.96 | estimated |
| security | 40 | 1,024,000 | 4,096,000 | 206,000 | 60,000 | 7.1452 | 714.52 | estimated |
| cost-manager | 45 | 1,242,000 | 4,968,000 | 226,000 | 67,500 | 1.1794 | 117.94 | estimated |
| technical-writer | 175 | 11,790,000 | 47,160,000 | 1,158,000 | 350,000 | 9.8518 | 985.18 | estimated |
| orchestration | 20 | 78,000 | 312,000 | 120,000 | 16,000 | 1.2944 | 129.44 | estimated |
| **Total** | **386** | **19,406,000** | **77,624,000** | **2,394,000** | **692,500** | **52.1764** | **5,217.64** | |

### Derivation

```text
Security Planner.md — 1 block(s) — identities: c8d772ae
Squad Cost Manager.md — 1 block(s) — identities: 47ecba7a
Squad IaC Author.md — 1 block(s) — identities: 9afc74b9
Squad Scribe.md — 5 block(s) — identities: 730391c4,9684de19,04b58743,789dd243,14c482b1
Squad Technical Writer.md — 2 block(s) — identities: e9da5c24,c92ccb1c
System Architecture Reviewer.md — 1 block(s) — identities: 880c0331
architect      turns 26           520000 × 4.00 + 2080000 × 0.20 + 150000 × 5.00 + 39000 × 20.00 = 4026000 / 1e6 = 4.0260
iac-author     turns 80           4752000 × 4.00 + 19008000 × 0.20 + 534000 × 5.00 + 160000 × 20.00 = 28679600 / 1e6 = 28.6796
security       turns 40           1024000 × 4.00 + 4096000 × 0.20 + 206000 × 5.00 + 60000 × 20.00 = 7145200 / 1e6 = 7.1452
cost-manager   turns 45           1242000 × 0.50 + 4968000 × 0.05 + 226000 × 0.62 + 67500 × 2.50 = 1179400 / 1e6 = 1.1794
technical-writer turns 110+65=175   11790000 × 0.50 + 47160000 × 0.05 + 1158000 × 0.62 + 350000 × 2.50 = 9851750 / 1e6 = 9.8518
orchestration  turns 4+4+4+4+4=20 78000 × 4.00 + 312000 × 0.20 + 120000 × 5.00 + 16000 × 20.00 = 1294400 / 1e6 = 1.2944
                                                                                        total = 52.1764
```

> This is the initialization and fallback shape. Exact mode replaces `Turns` with
> `Requests`, `Est. Cost` / `Est. Credits` with `Exact Cost` / `Exact Credits`, and
> every row's basis with `exact-native`. Its input column is uncached billed input;
> cache read and cache write remain separate, so the four token columns are
> disjoint and reproduce native token-detail charges. The exact Attribution table
> uses `host-reported` and `native credits`; fallback Attribution preserves the
> existing model-source ladder. 1 AI credit = 0.01 USD.
>
> The `<file>.md — <n> block(s) — identities: <hash>,<hash>,...` line uses the history file's basename, without a `history/` prefix. It is the ledger's own record of which `###` entries it has already folded in, one short deterministic hash per entry in file order. The initial Scribe-only seed records an empty prefix; the first ledger write replaces it with actual identities. A rewrite that finds this run's recorded identities are not an ordered prefix of the file's current identities — same count but different hashes, or fewer current entries than recorded — means an entry was overwritten, reordered, or removed since the last rewrite rather than only appended to, and `Measure-SquadLedger.ps1 -Check` (or render mode) refuses rather than silently accepting it. A pre-existing ledger with no recorded identities at all (an older-format entry) only warns when checked plainly; it never fails on that account alone. But the Scribe's own post-write self-check always runs `-Check` together with `-ExpectedHistoryCounts` (*scribe-procedure.md*'s Write-Completeness Self-Check Step 3), and in that combination a Derivation missing identities entirely, or missing them for only some of the touched files (a partial paste), FAILS instead of warning — that call always follows a fresh write, so a missing or partial paste there is this run's own defect, never a genuinely old ledger.

## Unit Economics (value)

| Measure | Value | Label |
| ------- | ----- | ----- |
| Deliverables produced | 5 | derived |
| Accepted by an independent review | 0 | derived |
| Rejected | 0 | derived |
| Unreviewed | 5 | derived |
| Dispatches (excluding Scribe) | 6 | derived |
| Rework dispatches | 1 | derived |
| First-pass yield | n/a | derived |
| Est. credits per accepted deliverable | n/a | estimated |
| Rework share of est. credits | 5.5% | estimated |
| Orchestration share of est. credits | 2.5% | estimated |

Value is counted only for deliverables an independent review-class verdict accepted; a produced but unaccepted deliverable adds cost and no value. A review that names deliverables covers only those it names. Rework counts a repeat of the same agent and deliverable path only: a fix by a different agent, to a different file, or with no deliverable path is not counted, so the rework figures are a floor. Compare runs only for like work, using medians of several runs. Source: FinOps Foundation unit-economics KPIs (cost per unit of value, error and retry waste).

## Cost Comparison (illustrative)

This run consumed an estimated **$52.1764 (~5217.64 AI credits)** across 5 specialized agent(s) (squad figure only; native per-role attribution unavailable; manual baseline and saving unavailable).
