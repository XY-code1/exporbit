# Exporbit — Next Sprint Plan

- Date: 2026-11-30
- Basis: `docs/CURRENT_IMPLEMENTATION_STATUS.md` (code-evidence audit) and `docs/ZHIHU_S3_POC_PLAN.md`
- Status: **proposal awaiting approval. No implementation has started.**
- Stage context: Stage 1 (Inquiry Foundation) per `docs/DEVELOPMENT_ROADMAP.md:16` is **not** near closure — see audit §4.
- Constraints honoured throughout: no large refactor, no deletion of working code, no microservices, no LangGraph, no Redis, no Celery, no Product Intelligence implementation, no DEMO-as-LIVE, no frontend redesign.

---

## 0. Sprint Framing

### Goal
Convert three unverifiable Stage 1 claims — human-edit protection, revision/409, audit — into verified, observable behaviour, and close the import retry gap. Nothing else.

### Non-goals
Product Intelligence implementation, Zhihu LIVE, UI redesign, TypeScript migration, pagination at scale, evidence editing.

### Sequencing
```
A1 ──> A2 ──> A3 ──> A4 ──> A6
                  └──> A5
B1 (blocked, external)        C1, C2 (documents only)
```
A1 first and non-negotiable: until DB tests fail loudly on a missing database, no downstream "tested" claim means anything.

### Capacity split (recommendation)
~85% Workstream A, ~0% Workstream B (externally blocked), ~15% Workstream C (design documents only).

---

## Workstream A — Inquiry Foundation Closure

### A1 — Make database-backed tests fail loudly *(P0, prerequisite for everything)*

**Scope**
`backend/tests/conftest.py:17-26` silently converts an unreachable PostgreSQL into 38 skips, so the suite reports success while every persistence, revision/409, import and extraction-API guarantee goes unverified. Add a strict mode (env var, e.g. `REQUIRE_TEST_DB=1`) that **errors** instead of skipping, and make CI set it. Keep the skip default for local convenience. Add a CI PostgreSQL service matching `docker-compose.yml` (`postgres:16-alpine`) and run migrations before the suite.

**Dependencies** None. Start here.

**Files likely to change**
`backend/tests/conftest.py`; CI workflow (add if absent); `README.md` test-running section.

**Database impact** None (test infrastructure only).

**API impact** None.

**Tests** The suite itself is the deliverable. Verify both modes: strict errors without a DB; default still skips locally.

**Acceptance criteria**
- With `REQUIRE_TEST_DB=1` and no database: suite **fails** with a clear message; it does not report success.
- With a database: **100 passed, 0 skipped**.
- CI runs the strict mode on every push.
- `README.md:503` and `docs/STAGE_0_GATE_REPORT.md:77` updated to state the number **and** the environment it requires.

---

### A2 — Wire human-edit protection onto the real path *(P0)*

**Scope**
`merge_extraction` (`backend/app/domains/extraction/service.py:30-52`) implements the required rule correctly and is unit-tested, but its only non-test consumer is a validation script. The live route uses `InquiryExtractionService`, which never calls it, and `inquiries.extracted_fields` stays `{}` forever. Today protection holds only because nothing writes the field — an accident, not a policy.

Make `InquiryExtractionService.extract` project the successful V2 extraction into `inquiries.extracted_fields` **through** a merge that preserves human-owned values, and record per-field `origin` (`AI` / `HUMAN`) per `docs/DATA_MODEL_DESIGN.md:57-59`.

Adapt — do not rewrite — the existing merge. The V2 schema (`v2_schemas.py`) is nested (`customer`/`products`/`business`) while V1 merge is flat, so add a thin projection from V2 into the flat persisted field map. Keep `merge_extraction` and its passing tests intact. **Do not delete `ExtractionService`** (`AGENTS.md`: do not delete working code); if it becomes fully redundant, propose removal separately with evidence.

Extraction records stay immutable; this only updates the inquiry's current field view.

**Dependencies** A1 (to prove it).

**Files likely to change**
`backend/app/application/inquiry_extraction_service.py` (call merge, persist); `backend/app/domains/extraction/service.py` (add V2→flat projection, keep existing behaviour); `backend/app/domains/inquiry/schemas.py` (expose `origin` in read model); possibly a small `extraction/projection.py`.

**Database impact**
No migration. Uses the existing `inquiries.extracted_fields` JSONB. Per-field shape becomes `{value, status, origin, evidence_ids?}`. Existing rows hold `{}` and remain valid.

**API impact**
`GET /inquiries/{id}` — `extracted_fields` becomes populated (additive; previously always `{}`).
`POST /inquiries/{id}/extract` — unchanged response shape; side effect now updates the inquiry's field view.

**Tests**
- AI re-run does **not** overwrite a `CONFIRMED`/`INFERRED` human value (must fail if merge is bypassed).
- AI fills `INSUFFICIENT_DATA` / missing fields.
- `NEEDS_CONFIRMATION` may be refreshed.
- Unknown persisted keys preserved.
- Failed extraction leaves `extracted_fields` untouched.
- `origin` is `HUMAN` for human-set, `AI` for AI-set.
- Extraction records remain immutable across re-runs.

**Acceptance criteria**
- A test fails if `merge_extraction` is removed from the path — the guarantee is falsifiable.
- A human-confirmed field survives an arbitrary number of re-extractions.
- `extracted_fields` is populated after a successful extraction.
- `raw_text` and `revision` are never mutated by extraction (preserves `test_inquiry_extraction_api.py:53`).

---

### A3 — Audit events *(P0)*

**Scope**
`audit_logs` is fully specified at `docs/DATA_MODEL_DESIGN.md:52` and referenced by `docs/API_DESIGN.md:115`, but no table, model or emission point exists. `llm_runs` audits **provider calls**, not **business changes**, and cannot answer "who changed what, when, from what value to what".

Add an append-only `audit_logs` table and emit on inquiry mutations: create, update (field-level before/after), file import, extraction applied. Plain SQLAlchemy writes inside the existing transaction — **no queue, no Celery, no Redis, no event bus.**

Single-user hackathon scope: `actor_id` may be a fixed local user; `actor_type` distinguishes `HUMAN` / `AI` / `SYSTEM`.

**Dependencies** A1. Lands with or before A2 so A2's merges are recorded.

**Files likely to change**
New `backend/app/domains/audit/{models,repository,schemas}.py`; new migration `20261201_0006_create_audit_logs.py`; `inquiry_service.py`, `inquiry_extraction_service.py`, `inquiry_file_import_service.py` (emit); `backend/tests/conftest.py:31` (add to `TRUNCATE`).

**Database impact**
New table `audit_logs`: `id, actor_id, actor_type, inquiry_id, entity_type, entity_id, action, before_json, after_json, request_id, created_at`. Indexes `(entity_type, entity_id, created_at desc)` and `(inquiry_id, created_at desc)`. Append-only: no `UPDATE`/`DELETE` paths. Migration `0005 → 0006`, additive, no backfill.

**API impact**
No new public endpoint required this sprint. Optionally return `audit_event_id` on mutations to satisfy `API_DESIGN.md:115`. A read endpoint is deferred.

**Tests**
- Create/update/import/extraction each write exactly one audit row.
- `before_json`/`after_json` capture the actual change.
- Failed transaction writes **no** audit row (rolled back together).
- Audit rows survive subsequent edits (append-only).
- No credentials or raw inquiry text leak into audit payloads.
- Migration `0006` upgrades and downgrades cleanly.

**Acceptance criteria**
- Every inquiry mutation is attributable: who, when, before, after.
- Audit writes share the caller's transaction — no partial state.
- `STAGE_0_GATE_REPORT.md:65`'s "审计日志" item can be honestly closed.

---

### A4 — Field-level edit API + UI with `If-Match` *(P1)*

**Scope**
Backend optimistic concurrency is correct (`inquiry_service.py:56`, 428 without `If-Match`, 409 `REVISION_CONFLICT`) but **the frontend never sends `If-Match` and has no PATCH call at all** — repository search over `prototype/src/` returns zero matches. The protection is unreachable by users.

Extend `InquiryUpdate` (currently only `subject` + `workflow_status`) to accept field-level edits to `extracted_fields` with `origin=HUMAN`, and add a minimal edit affordance in the existing Snapshot UI: edit a field, send `If-Match: <revision>`, handle 409 by showing the server value and offering reload/retry.

**Minimal edit affordance only** — inline edit on existing Snapshot rows. No redesign, no new screens, no component library introduction.

**Dependencies** A2 (merge must exist first, or human edits get overwritten), A3 (edits must be audited).

**Files likely to change**
`backend/app/domains/inquiry/schemas.py`, `backend/app/application/inquiry_service.py`, `backend/app/api/inquiries.py`; `prototype/src/api/inquiries.js` (add `update`), `prototype/src/App.jsx` (Snapshot inline edit + conflict UX), `prototype/src/styles.css`.

**Database impact** None beyond A2/A3. Reuses `inquiries.revision`.

**API impact**
`PATCH /inquiries/{id}` accepts field-level updates; still requires `If-Match`; still 409 on stale revision; returns new revision (and audit event ID if A3 exposes it).

**Tests**
Backend: field edit sets `origin=HUMAN` and bumps revision; stale `If-Match` → 409 and value unchanged; missing `If-Match` → 428; edited field survives a later AI re-run (joins A2).
Frontend: edit sends correct `If-Match`; 409 surfaces a recoverable conflict state, does not silently discard input; reload shows server value.

**Acceptance criteria**
- The roadmap criterion "创建→解析→修改→刷新后保留" (`DEVELOPMENT_ROADMAP.md:22`) is satisfiable through the UI.
- A concurrent-edit conflict is visible and recoverable, never silent.
- A human-edited field is still intact after re-running extraction.

---

### A5 — File re-parse / retry + surface failed uploads *(P1)*

**Scope**
Two defects: (1) no re-parse endpoint — a `FAILED` `inquiry_files` row is terminal, so a transient `STORAGE_ERROR`/`PARSER_ERROR` requires re-upload, violating "失败可重试"; (2) failed imports persist with `inquiry_id = NULL` (`file_models.py:21`), so `GET /inquiries/{id}/files` can never return them — **failed uploads vanish once the import modal closes**.

Add `POST /inquiry-files/{file_id}/reparse` that re-parses the stored blob (`storage_key`) and, on success, creates the inquiry and links the file. Add a route to list recent unlinked failed imports.

Only files whose original blob was stored can be re-parsed. `FILE_TOO_LARGE` never stored a blob and must return a clear non-retryable error.

**Dependencies** A1, A3 (re-parse is an auditable event).

**Files likely to change**
`backend/app/application/inquiry_file_import_service.py` (extract reusable parse-and-link path), `backend/app/api/inquiries.py` (or a new `api/inquiry_files.py`), `prototype/src/InquiryImport.jsx` (retry button on failed rows).

**Database impact**
No schema change. `inquiry_files.inquiry_id` transitions `NULL → <id>` on successful re-parse. Consider an index on `(parse_status, created_at)` for the unlinked list if it proves slow — measure first.

**API impact**
New: `POST /inquiry-files/{file_id}/reparse` → re-parsed item or structured error.
New: `GET /inquiry-files?parse_status=FAILED&unlinked=true`.

**Tests**
- Re-parse of a stored failed file succeeds and links a new inquiry.
- Re-parse without a stored blob returns a non-retryable error.
- Re-parse of an already-successful file is rejected or idempotent (pick one, test it).
- Failed unlinked imports are listable.
- Re-parse emits an audit event.

**Acceptance criteria**
- A transient parse failure is recoverable without re-uploading.
- No failed upload is permanently invisible.
- Original blob and sha256 remain unchanged by re-parse.

---

### A6 — One real end-to-end test *(P2)*

**Scope**
No test anywhere exercises browser → FastAPI → PostgreSQL. Backend tests use `TestClient`; frontend tests mock `fetch`.

Add **one** end-to-end test covering the Stage 1 acceptance path: create inquiry → import file → run extraction (stubbed LLM) → edit a field → reload → verify persistence and that the human edit survived.

Prefer the lightest harness that does the job. If a browser driver is needed, Playwright is the default choice — but it is a **dev-dependency decision requiring approval**, since `AGENTS.md:14` restricts new dependencies. If approval is withheld, implement as an HTTP-level integration test against a running backend plus the existing component tests; state the residual gap honestly.

**Dependencies** A4 (editing must exist).

**Files likely to change**
New `tests/e2e/` (location depends on harness); CI workflow; possibly `prototype/package.json`.

**Database impact** None (uses the test database).

**API impact** None.

**Tests** This is the test.

**Acceptance criteria**
- One test proves the real chain with a real database.
- It fails if persistence, revision handling or edit protection regresses.
- It runs in CI and does not call the real DeepSeek API.

---

### Deliberately deferred from Workstream A

| Item | Reason |
|---|---|
| Pagination (`next_cursor` always `null`) | Correctness issue in a published field, but harmless at demo scale. Backlog P2-2. |
| Shared import limits (client/server constant drift) | Real drift risk, cosmetic today. Backlog P2-3. |
| Evidence edit/delete, insight update | Known gap (`STAGE_0_GATE_REPORT.md:65`); off the Stage 1 critical path. |
| `Idempotency-Key` (`API_DESIGN.md:8`) | Not implemented anywhere; no observed duplicate-write problem. Needs a decision, not silent implementation. |
| TypeScript / Tailwind / shadcn migration | Explicitly out of scope — would be a large frontend redesign. |

---

## Workstream B — Zhihu S3 Technical Validation

**Status: BLOCKED. Zero engineering capacity allocated this sprint.**

The standing decision is **NO-GO for LIVE** (`docs/ZHIHU_PROVIDER_DECISION.md`) and this sprint does not override it. No official S3 documentation, credential, schema, quota sheet or usage terms exists in the repository — verified by search (`ZHIHU_S3_POC_PLAN.md` §2). All nine technical determinations are therefore `BLOCKED`.

### B1 — Obtain official S3 materials *(blocked, external dependency)*

**Scope** Non-engineering. Obtain from the project owner: official S3 API documentation; a scoped non-production credential; written usage terms covering citation, snapshot retention, deletion and attribution.

**Dependencies** Project owner / legal. Nothing engineering can unblock.

**Files likely to change** None this sprint.

**Database impact** None.

**API impact** None. `zhihu_live` stays `PLANNED`/disabled (`fixtures.py:122`) and out of `CAPTURE_PROVIDERS` (`api/evidence.py:35`).

**Tests** None. Existing guards already prove `zhihu_live` cannot capture (`test_evidence_provenance.py:199`, `test_evidence_api.py:97`) — these must keep passing.

**Acceptance criteria**
- Materials received **or** explicitly recorded as unavailable.
- No code written against an undocumented API.
- `zhihu_live` remains disabled; no DEMO content is presented as live.

### B2 — Staged POC *(conditional, not authorized)*
Defined in `docs/ZHIHU_S3_POC_PLAN.md` §5 (Z0 documentation review → Z1 read-only probe → Z2 contract conformance → Z3 failure isolation → Z4 report + new decision). **Do not start any stage until B1 completes and a new decision record supersedes the NO-GO.**

---

## Workstream C — Product Intelligence Preparation

**Implementation is explicitly forbidden this sprint.** Preparation means **documents only** — no tables, no endpoints, no UI, no migrations.

Current reality: Product Matching and Communication Studio are `DEMO_ONLY` — hardcoded seeds and `localStorage` (`App.jsx:10,36,38`), with no `products`, `product_matches`, `communications` or `communication_versions` tables.

### C1 — Product Intelligence data-model proposal *(document only)*

**Scope** Design-only proposal for product profiles and five-dimension matching (spec / MOQ / OEM-ODM / delivery / certification) with `MATCH|MISMATCH|UNKNOWN`, honouring `PRODUCT_DECISIONS_V1.0.md:24` (UNKNOWN never auto-promoted to MATCH) and human-value precedence. Must state how it reuses A2's `origin` pattern and A3's audit table rather than inventing parallel mechanisms.

**Dependencies** A2, A3 (patterns must exist before being reused).

**Files likely to change** New `docs/PRODUCT_INTELLIGENCE_DESIGN.md`. **No code, no migration.**

**Database impact** **None this sprint** — proposed schema only, in the document.

**API impact** **None this sprint** — proposed contracts only.

**Tests** None (no code).

**Acceptance criteria**
- Document specifies tables, indexes, ownership and override rules.
- No migration, model or endpoint is created.
- Explicitly reuses the audit and `origin` mechanisms from A2/A3.
- States clearly that implementation awaits separate approval.

### C2 — DEMO-to-real transition map *(document only)*

**Scope** For each `DEMO_ONLY` surface (Product Matching, Knowledge research, Communication Studio), record exactly what is simulated, where (`file:line`), what persistence it would need, and what must change in the UI's DEMO labelling when it becomes real. Protects against DEMO silently appearing LIVE during later work.

**Dependencies** Audit (done).

**Files likely to change** New `docs/DEMO_TRANSITION_MAP.md`. No code.

**Database impact** None.

**API impact** None.

**Tests** None.

**Acceptance criteria**
- Every DEMO surface is listed with precise code locations.
- Each entry states the exact condition under which its DEMO label may be removed.
- No DEMO labelling is removed in this sprint.

---

## Verification Summary

At sprint end, these must hold:

| # | Check |
|---|---|
| 1 | `REQUIRE_TEST_DB=1` with a database: **100 passed, 0 skipped**. Without: suite **fails**, does not pass. |
| 2 | A test fails if `merge_extraction` is bypassed — human-edit protection is falsifiable. |
| 3 | Every inquiry mutation produces an append-only audit row with before/after. |
| 4 | A field edited in the UI sends `If-Match`, survives AI re-run, and conflicts surface recoverably. |
| 5 | A transient import failure is retryable without re-upload; failed uploads are never invisible. |
| 6 | One test proves browser/HTTP → FastAPI → PostgreSQL with a real database. |
| 7 | `zhihu_live` still `PLANNED`/disabled; no Zhihu LIVE code; no DEMO presented as LIVE. |
| 8 | No Product Intelligence tables, endpoints or UI exist. |
| 9 | No Redis, Celery, LangGraph, microservice or state-management framework added. |
| 10 | No working code deleted; no large refactor; no frontend redesign. |
| 11 | `README.md` test claims match reproducible reality. |

---

## Risks

| Risk | Mitigation |
|---|---|
| A1 exposes failures currently hidden behind skips | That is the point. Budget time to fix what surfaces before A2. |
| A2's V2→flat projection grows into a refactor | Hard-bound: add a projection, keep `merge_extraction` and its tests unchanged. If it cannot be done additively, stop and re-scope. |
| A4 UI edit expands into redesign | Inline edit on existing Snapshot rows only. No new screens, no component library. |
| A6 needs a new dev dependency | Requires explicit approval (`AGENTS.md:14`). If withheld, deliver HTTP-level integration and state the residual gap. |
| Workstream B pressure to "just try an endpoint" | Forbidden by `ZHIHU_PROVIDER_DECISION.md:41`. B stays blocked until materials arrive. |
| C drifting into implementation | C deliverables are `.md` files only. Any migration or endpoint in C is a scope breach. |

---

## Approval Requested

This plan is **not** authorization to code. Requested decisions:

1. Approve Workstream A scope and the A1 → A2/A3 → A4 → A5 → A6 ordering.
2. Confirm Workstream B stays blocked, and assign an owner for obtaining the S3 materials.
3. Confirm Workstream C is documents-only this sprint.
4. Decide on the A6 end-to-end harness dependency (Playwright vs. HTTP-level integration).
5. Confirm correcting the `README.md` / `STAGE_0_GATE_REPORT.md` test-count claims (A1) is in scope.
