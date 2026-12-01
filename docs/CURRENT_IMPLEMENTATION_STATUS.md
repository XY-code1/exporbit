# Exporbit — Current Implementation Status

- Date: 2026-11-30
- Audited commit: `6a1de1cc049330a3a779d9f52dc4a5d1dd5808df` (`main`, merge of PR #3). The audit documents were merged as PR #5; `main` is now `a53cce4` (docs-only merge, no code change).
- Audit type: code-evidence audit + executed test/migration run
- Method: every classification below is derived from reading backend source, frontend source, migrations, API routes and tests, plus an actual local run. Documentation claims were treated as **claims to be verified**, never as evidence.
- Supersedes: the `2c8aaa5`-based audit (which understated the frontend state) and the `NEXT_SPRINT_PLAN.md` "awaiting approval" framing.

## 0. Executed Verification (this audit)

| Check | Command | Result |
|---|---|---|
| Migration chain | `alembic upgrade head` | `0001 → 0010` applied, head `20261130_0010` |
| Backend strict suite | `REQUIRE_TEST_DB=1 pytest` | **246 passed / 0 skipped** |
| Backend collection | `pytest --collect-only` | 246 collected |
| Prototype build | `npm run build` | success |
| Prototype extractions | `npm run test:extractions` | 9 passed |
| Prototype UI | `npm run test:ui` | 34 passed |
| Prototype sites | `npm run test:sites` | 4 passed |

Environment: Linux sandbox, PostgreSQL 16.2, Python 3.10 venv. CI uses Python 3.12; the suite passes on both (3.10 verified here, 3.12 verified in GitHub Actions).

## 1. Classification Legend

| Label | Meaning |
|---|---|
| `IMPLEMENTED` | Real code on an executable path; no automated test proves it. |
| `TESTED` | Implemented and covered by an automated test that exercises the behaviour. |
| `VERIFIED` | Implemented/tested **and executed in this audit** with a passing result. |
| `PARTIAL` | A real subset exists; a named part is missing. |
| `BLOCKED` | Cannot proceed until an external dependency resolves. |
| `NOT_STARTED` | No executable code. |

## 2. Stage Status Summary

| Stage | Status | Note |
|---|---|---|
| 0 — Architecture / POC gate | `VERIFIED` | closed 2026-11-18; POC reports pass. Zhihu NO-GO 已被 S3 官方能力取代 |
| 1 — Inquiry Foundation | `VERIFIED` | A1–A6, Snapshot, pagination, file retry, evidence writes all closed |
| 2 — Product & Customer Intelligence | `PARTIAL` | matching/customer done; cross-inquiry view, multi-product matching, entity candidates outstanding |
| 3 — Knowledge & Evidence | `VERIFIED` | questions/runs/candidates + single-source isolation |
| 4 — Insight, Action & Communication | `PARTIAL` | Evidence→Insight and Communication/Human Review done; **Action not started** |
| 5 — Hardening & Demo Release | `NOT_STARTED` | no auth, no full deployment, no backup/restore, no monitoring |

## 3. Stage 1 — Inquiry Foundation (`VERIFIED`)

| Item | Status | Evidence |
|---|---|---|
| A1 strict DB test gate + CI | `VERIFIED` | `tests/conftest.py` `REQUIRE_TEST_DB`; `.github/workflows/ci.yml`; `test_database_gate` 8 |
| A2 human-edit protection on real path | `VERIFIED` | `domains/extraction/projection.py`; `test_extraction_projection` 20 |
| A3 audit logs | `VERIFIED` | migration `0008`; `domains/audit/*`; `test_audit_log` 6 |
| A4 field-level edit + `If-Match`/409 + UI | `VERIFIED` | `api/inquiries.py` PATCH; `test_inquiry_field_edit` 8; `prototype/tests/field-editor.test.jsx` 4 |
| A5 file re-parse + failed-file visibility | `VERIFIED` | `api/inquiry_files.py`; `test_file_reparse` 6 |
| A6 end-to-end test | `VERIFIED` | `test_end_to_end_flow` 3 (HTTP-level; real PG + real parsers, stubbed LLM) |
| Snapshot aggregate endpoint | `VERIFIED` | `GET /inquiries/{id}/snapshot`; `test_inquiries` |
| Cursor pagination | `VERIFIED` | `test_inquiry_pagination` 6 |
| Shared upload limits | `VERIFIED` | `GET /inquiries/upload-limits` |
| Evidence / Insight writes | `VERIFIED` | `test_evidence_writes` 7 |

Note: A6 is HTTP-level, not browser-driven. There is no Playwright/Cypress harness; this is a deliberate, documented scope decision, not a gap in the persistence/revision guarantees it covers.

## 4. Stage 2 — Product & Customer Intelligence (`PARTIAL`)

| Item | Status | Evidence |
|---|---|---|
| Product catalog + 5-dimension matching | `VERIFIED` | `domains/product/*`; `test_products_api` 9; `test_product_matching_dimensions` 8 |
| UNKNOWN never auto-promoted | `VERIFIED` | table constraint + `test_product_matching_dimensions` |
| Re-evaluate on re-extraction, human dimensions preserved | `VERIFIED` | `ProductService.reevaluate_match` |
| Cross-inquiry product intelligence (summary + demand themes) | `TESTED` | `api/product_intelligence.py`; `test_product_intelligence` 6 |
| Customer profile fields with source/status | `VERIFIED` | `application/customer_service.py`; `test_customer_intelligence` 17 |
| Risk signals, no score field | `VERIFIED` | `test_no_risk_score_field_is_ever_exposed` |
| "No signals" ≠ "No risk" wording | `VERIFIED` | `CustomerIntelligence.jsx` `assessmentText()` + tests |
| Multi-product requirement matching | `PARTIAL` | `evaluate_dimensions` reads `extraction["products"][0]` only |
| Same-name entity candidates (spec E.8) | `NOT_STARTED` | `entity_candidates` never written; always `[]` |
| Cross-inquiry intelligence in the prototype UI | `NOT_STARTED` | backend API exists; no UI surface yet |
| External customer data provider | `NOT_STARTED` | `investigate` derives only from local extraction |

## 5. Stage 3 — Knowledge & Evidence (`VERIFIED`)

| Item | Status | Evidence |
|---|---|---|
| `business_questions` persistence + API | `VERIFIED` | migration `0010`; `api/research.py` |
| `research_runs` with SUCCESS/PARTIAL_SUCCESS/FAILED | `VERIFIED` | `application/research_service.py:263-274` |
| Per-provider results + single-source isolation | `VERIFIED` | `test_research_runs` 17 |
| `discovery_candidates` human-promotion gate | `VERIFIED` | `decide_candidate`; unique `evidence_id` |
| DEMO flag DB-enforced end-to-end | `VERIFIED` | `is_demo = (provider_mode='DEMO')`; `test_demo_results_keep_machine_flag_end_to_end` |
| Zhihu LIVE integrated (S3) | `TESTED` | `providers/knowledge/zhihu.py`; `test_zhihu_live_provider` 9 |
| `zhihu_live` + `global_search` runnable | confirmed | `RESEARCH_PROVIDERS` |
| Research execution model | synchronous | `await adapter.fetch` in request; no queue |
| Async task queue | `NOT_STARTED` | deliberately deferred; needs a decision record first |

## 6. Stage 4 — Insight, Action & Communication (`PARTIAL`)

| Item | Status | Evidence |
|---|---|---|
| Evidence → Insight lineage | `VERIFIED` | `insight_evidence`; `GET /insights/{id}/provenance` |
| Insight update with revision guard | `VERIFIED` | `test_evidence_writes` |
| Communication generation from real extraction + evidence + insights | `VERIFIED` | `application/communication_service.py` `_build_context` |
| Immutable versions / restore-as-new | `VERIFIED` | migration `0007`; `test_communications_api` 7 |
| Confirm / revoke with `If-Match` | `VERIFIED` | `api/communications.py` |
| No auto-send | `VERIFIED` | no send endpoint exists |
| Provider failure does not create a fake version | `VERIFIED` | `test_generate_uses_provider_and_does_not_persist_a_fake_version` |
| **Action data model + status** | `NOT_STARTED` | no `business_actions` table/model/API |
| **Insight → Action lineage** | `NOT_STARTED` | nothing to link |
| Action panel frontend | `DEMO_ONLY` | `prototype/src/App.jsx` `Actions` uses `useStored` (localStorage) |

## 7. Stage 5 — Hardening & Demo Release (`NOT_STARTED`)

| Item | Status | Evidence |
|---|---|---|
| Authentication / tenant isolation | `NOT_STARTED` | `main.py` has only CORS middleware; no auth dependency |
| `actor_id` source | fixed local user | `domains/audit/repository.py:15` |
| Full deployment (app + frontend + proxy) | `NOT_STARTED` | `docker-compose.yml` defines postgres only; no Dockerfile |
| Backup / restore drill | `NOT_STARTED` | no script or record |
| Log redaction / monitoring / alerting | `NOT_STARTED` | module-level loggers only; `/health` is a DB ping |
| User-facing audit query API | `NOT_STARTED` | no route |
| CI workflow | `VERIFIED` | `.github/workflows/ci.yml`; runs `46407143460` (`6a1de1c`), `46407244529` (`be6b042`), `46423267831`/`46423193410` (`b696fcd`), `46423510969` (`a53cce4`) all `completed/success` |
| Production auth/tenant decision | `BLOCKED` | undecided in `docs/DEVELOPMENT_ROADMAP.md`「未决策与风险」 |

## 8. Zhihu Status (`TESTED`, LIVE integrated for S3)

> 2026-12-01：S3 黑客松提供官方开放平台 + Access Secret + HTTP API，原 NO-GO 前提消失。
> 见 `docs/ZHIHU_LIVE_DECISION_S3.md`。下表描述**当前**状态。

| Control | Location | State |
|---|---|---|
| `zhihu_live` / `global_search` seeded LIVE, enabled | `providers/knowledge/fixtures.py` | ✅ |
| `zhihu_direct_answer` seeded PLANNED / disabled | `providers/knowledge/fixtures.py` | ✅ |
| Capture whitelist unchanged (Provider 输出仍走 candidate 闸门) | `api/evidence.py` | ✅ |
| Research providers: `zhihu_demo` + `zhihu_live` + `global_search` | `application/research_service.py` | ✅ |
| Secret server-side only, never in errors/logs | `providers/knowledge/zhihu.py` | ✅ |
| Non-adapter provider rejected | `api/evidence.py:138-145` | ✅ |
| `is_demo` DB constraint | `domains/evidence/models.py:45` | ✅ |
| UI labels DEMO | `prototype/src/Knowledge.jsx` | ✅ |

Official S3 material: **not present in the repository**. No API docs, schema, quota sheet or real credential; `.env.example` has an empty `ZHIHU_PROVIDER_API_KEY=` placeholder. `docs/ZHIHU_S3_POC_PLAN.md` determinations remain `BLOCKED`. No endpoint or response schema was fabricated.

## 9. Documentation vs Code Divergences

| Claim | Location | Reality |
|---|---|---|
| Stage 2 "in progress" / Stage 3 "being advanced" | `README.md` status section | Stage 3 complete (migration `0010`, 240 tests) |
| Plan "awaiting approval", acceptance "100 passed" | `docs/NEXT_SPRINT_PLAN.md` | A1–A6 closed; baseline is 240 |
| `/inquiries/{id}/questions`, `/research-runs/{id}/results` | `docs/API_DESIGN.md` | implemented as `/business-questions`, `/inquiries/{id}/research-runs` |
| `"confirmation": "HUMAN_EDITED"` | `docs/API_DESIGN.md` §7 | enum is `PENDING/CONFIRMED/REJECTED` |
| React + TypeScript + Tailwind + shadcn "Selected" | `README.md` | UI is JSX + hand-written CSS |
| `business_actions` table | `docs/DATA_MODEL_DESIGN.md:49` | does not exist |

No case of DEMO being presented as LIVE was found.

## 10. Honest Summary

Production-shaped and verified: document parsing with page-level provenance; the DeepSeek adapter's failure taxonomy and retry discipline; immutable extraction history; human-edit protection keyed on `origin`; append-only audit in the caller's transaction; evidence/provenance with DB-enforced DEMO labelling; five-dimension product matching; customer risk signals without scores; research runs with single-source isolation; immutable communication versions with human confirm/revoke.

Weaker than the docs imply: Stage 4 is half done (Action missing), Stage 5 has not started, and there is **no authentication or tenant isolation** — the platform must not be exposed publicly in its current state. The real frontend is still `prototype/` (JSX, no type safety).

Recommendation: close Stage 4 (Action lineage + model + frontend) and produce the auth/tenant decision record before any demo release. Do not start Stage 5 deployment work until authentication exists.
