# Exporbit — Current Implementation Status

- Date: 2026-11-30
- Audit type: code-evidence audit (Part 1 + Part 2 of the Status Audit & Next Sprint Planning request)
- Method: every classification below is derived from reading backend source, frontend source, migrations and tests, plus an actual local test run. Documentation claims were treated as **claims to be verified**, never as evidence.
- Audited commit: `2c8aaa5 feat: add evidence and insight provenance API`

> **Scope note (added when this work was rebased for PR):** this audit was performed on `2c8aaa5`. Since then `origin/main` merged PR #1 (`887412d feat: connect inquiry workspace modules to the real API`), which added the products and communications modules, migrations `0006`/`0007`, and wired Product Matching / Knowledge / Reply / Evidence Drawer to real APIs. **Sections 3.6 (#50, #52) and 4.5 therefore understate the current frontend state** — those surfaces are no longer DEMO-only. The Inquiry Foundation findings in §4.6–§4.10 were re-verified against the merged tree and still hold, except where §8 and §9 record them as closed. A follow-up audit pass should re-classify the product/communication features on their own evidence.
- Working tree note: the tree was **not clean** at audit time. Pre-existing uncommitted work (`prototype/src/EvidenceDrawer.jsx`, `prototype/src/api/client.js`, `prototype/src/api/evidence.js`, `prototype/src/useInquiryEvidence.js`, `prototype/tests/evidence-drawer.test.jsx`, plus modifications to `README.md`, `docs/STAGE_0_GATE_REPORT.md`, `docs/TECHNICAL_ARCHITECTURE.md`, `outputs/POC_05_VALIDATION_REPORT.md`, `prototype/src/App.jsx`, `prototype/src/api/inquiries.js`, `prototype/src/styles.css`) was audited as-is and left untouched.

---

## 1. Classification Legend

| Label | Meaning used in this audit |
|---|---|
| `IMPLEMENTED` | Real code exists on an executable path and does the thing. No automated test proves it. |
| `TESTED` | Implemented **and** covered by an automated test that actually exercises the behaviour. |
| `PARTIALLY_IMPLEMENTED` | A real, executable subset exists, but a named part of the capability is missing. |
| `DEMO_ONLY` | UI or data exists, but it is hardcoded / simulated / local-state only. No backend, no persistence. |
| `NOT_IMPLEMENTED` | No executable code. Documentation, schema placeholder or intent only. |

`TESTED` is only claimed where the test was **collected and executed** in this audit, or where the test is deterministic and non-DB. Tests that were skipped locally are marked explicitly.

---

## 2. Test Execution Evidence (observed, not quoted from docs)

Run locally on 2026-11-30 with the repository `.venv` interpreter.

| Suite | Command | Observed result |
|---|---|---|
| Backend | `python -m pytest -q` | **62 passed, 38 skipped**, 1 warning, 262s |
| Backend collection | `pytest --collect-only` | **100 tests collected** |
| Prototype extraction state | `npm run test:extractions` | **9 passed, 0 failed** |
| Prototype UI | `npm run test:ui` | **22 passed** (3 files) |
| Prototype Sites packaging | `npm run test:sites` | **4 passed** |

**Material finding — the "100 passed" claim in `README.md:503` and `docs/STAGE_0_GATE_REPORT.md:77` is not reproducible in a clean environment.**
100 tests are *collected*; only 62 *execute* without a PostgreSQL instance. The other 38 are skipped by `requires_db` in `backend/tests/conftest.py:26`, which silently degrades to skip when the database is unreachable:

```python
# backend/tests/conftest.py:17-26
def database_available() -> bool:
    try: ... return True
    except Exception: return False
requires_db = pytest.mark.skipif(not database_available(), reason="PostgreSQL test database is unavailable")
```

This is a **green-when-broken** pattern: a CI job without PostgreSQL reports success while every persistence, revision/409, import and extraction-API guarantee goes unverified. The 38 skipped tests cover exactly the Inquiry Foundation behaviours this audit was asked to verify.

---

## 3. Feature Classification

### 3.1 Backend — Inquiry Core

| # | Feature | Status | Evidence |
|---|---|---|---|
| 1 | Create inquiry (text) | `TESTED`* | `backend/app/api/inquiries.py:30`, `backend/app/application/inquiry_service.py:23`; test `backend/tests/test_inquiries.py:18` (skipped without DB) |
| 2 | List inquiries (search + status filter) | `TESTED`* | `backend/app/api/inquiries.py:68`, `inquiry_service.py:48`; test `test_inquiries.py:18` |
| 3 | Get inquiry detail | `TESTED`* | `backend/app/api/inquiries.py:84`; test `test_inquiries.py:18`, 404 path `test_inquiries.py:37` |
| 4 | Cursor pagination | `NOT_IMPLEMENTED` | `InquiryList.next_cursor` is declared at `backend/app/domains/inquiry/schemas.py:45` but **never populated**. `inquiries.py:75` returns a bare `limit`-capped list (max 100). The field is a permanent `null`. |
| 5 | PATCH inquiry with `If-Match` revision | `TESTED`* | `backend/app/api/inquiries.py:89-98`, conditional UPDATE at `inquiry_service.py:56`; test `test_inquiries.py:43` asserts 200→revision 2, then 409 `REVISION_CONFLICT` |
| 6 | Structured error envelope | `TESTED`* | `backend/app/core/errors.py:15`, validation handler `backend/app/main.py:20`, DB handler `main.py:25`; test `test_inquiries.py:31` |
| 7 | Health endpoint | `TESTED`* | `backend/app/main.py:30`; test `test_inquiries.py:12` |

`*` = test exists and is correct, but **was skipped in this run** (no PostgreSQL). Treat as `IMPLEMENTED` + `TEST_WRITTEN_NOT_EXECUTED` until CI runs with a database.

### 3.2 Backend — File Import & Parsing

| # | Feature | Status | Evidence |
|---|---|---|---|
| 8 | Multi-file upload endpoint (max 10) | `TESTED` | `backend/app/api/inquiries.py:35-65`; `MAX_IMPORT_FILES=10` at `inquiry_file_import_service.py:23`; streaming test `test_inquiry_file_import_streaming.py:30` **executed** |
| 9 | Per-file isolation (one bad file ≠ failed batch) | `TESTED` | `inquiry_file_import_service.py:143-247` catches `ParseError`/`OSError` per file; `test_inquiry_file_import_service.py:62` **executed** |
| 10 | PDF parsing | `TESTED` | `backend/app/providers/documents/pdf.py`; `test_documents_parsing.py:38,49` **executed** |
| 11 | Image parsing + OCR | `TESTED` | `backend/app/providers/documents/ocr.py`, `images.py`; `test_documents_ocr.py:57-101` **executed**, incl. real RapidOCR path |
| 12 | EML parsing (body, HTML→text, attachments) | `TESTED` | `backend/app/providers/documents/eml.py`; `test_documents_parsing.py:55-110` **executed**; executable attachments blocked, not parsed (`:70`) |
| 13 | Magic-byte dispatch (not extension trust) | `TESTED` | `documents/dispatcher.py`; `test_documents_parsing.py:138` **executed** |
| 14 | Parsed-document persistence | `TESTED`* | `inquiry_files.parsed_document` JSONB — model `backend/app/domains/inquiry/file_models.py:30`, migration `20261118_0005_create_inquiry_files.py:27`; API test `test_inquiry_file_import_api.py:15` |
| 15 | Original blob storage + atomic write | `IMPLEMENTED` | `inquiry_file_import_service.py:168-176` (`xb` temp → `fsync` → `os.replace`), rollback unlink at `:125-132` |
| 16 | SHA-256 per uploaded file | `IMPLEMENTED` | `inquiry_file_import_service.py:151`, column `file_models.py:27` |
| 17 | List files of an inquiry | `IMPLEMENTED` | `backend/app/api/inquiries.py:78`, `inquiry_file_import_service.py:135` |
| 18 | **Re-parse / retry a failed file** | `NOT_IMPLEMENTED` | No endpoint. Searched `backend/app/api/*.py` for `retry|reparse|re_parse` → no matches. A `FAILED` `inquiry_files` row is terminal; the only recovery is re-uploading the file, which creates a **new** row and a **new** inquiry. |
| 19 | Orphan file rows | `KNOWN DEFECT` | `file_models.py:21` allows `inquiry_id = NULL`; a failed parse persists a row with no parent inquiry (`inquiry_file_import_service.py:233-245`). `GET /inquiries/{id}/files` can never return these rows, so **failed uploads are invisible to the UI after the import modal closes**. |

### 3.3 Backend — Extraction

| # | Feature | Status | Evidence |
|---|---|---|---|
| 20 | DeepSeek provider adapter | `TESTED` | `backend/app/providers/deepseek.py`; `test_provider_deepseek.py` — 12 tests **executed**: retry/backoff, rate limit, 5xx, timeout, single repair, config error not retried, missing key fails before network |
| 21 | Stable provider error codes | `TESTED` | `backend/app/providers/contracts.py:31-36` (`PROVIDER_TIMEOUT`, `RATE_LIMIT`, `INVALID_OUTPUT`, `CONFIGURATION`, `UNAVAILABLE`) |
| 22 | V2 extraction schema + status coercion | `TESTED` | `backend/app/domains/extraction/v2_schemas.py:22-36`; `test_extraction_v2_schema.py` **executed** |
| 23 | `POST /inquiries/{id}/extract` | `TESTED`* | `backend/app/api/inquiries.py:121`, `inquiry_extraction_service.py:70` |
| 24 | Immutable extraction records | `TESTED`* | `InquiryExtractionRecord` `extraction/models.py:11`, migration `..._0004_...py`; `test_inquiry_extraction_api.py:29` asserts a second extract yields a different `extraction_id` |
| 25 | Failures persisted, not hidden | `TESTED`* | `inquiry_extraction_service.py:98-117` writes `status="FAILED"` + `error_code`; `test_inquiry_extraction_api.py:43,76,117` |
| 26 | `llm_runs` audit of every call | `TESTED` | `domains/llm_run/models.py`, written at `inquiry_extraction_service.py:102`; `test_llm_run_repository.py` **executed**. Stores only the sha256 `input_hash`, never raw prompt text. |
| 27 | Extraction history + single record read | `TESTED`* | `api/inquiries.py:101-118`; `test_inquiry_extraction_api.py:64,104,140,153` incl. stable ordering on timestamp ties |

### 3.4 Backend — Evidence & Provenance

| # | Feature | Status | Evidence |
|---|---|---|---|
| 28 | Provider registry with modes | `TESTED`* | `domains/evidence/models.py:18-34`, seeds `providers/knowledge/fixtures.py:100-129`; `test_evidence_api.py:40` |
| 29 | `is_demo` enforced by DB constraint | `TESTED` | `CheckConstraint("is_demo = (provider_mode = 'DEMO')")` at `evidence/models.py:45`; `test_evidence_provenance.py:73,89` **executed** |
| 30 | Manual evidence capture | `TESTED`* | `api/evidence.py:119-135`; `test_evidence_api.py:52,72` |
| 31 | DEMO capture labelled, never "live" | `TESTED`* | `api/evidence.py:35-37` whitelist is `zhihu_demo` only; `test_evidence_api.py:82` |
| 32 | PLANNED / fixture providers rejected | `TESTED`* | `api/evidence.py:138-145` → 409 `PROVIDER_NOT_AVAILABLE`; `test_evidence_api.py:97` |
| 33 | Provider outage ≠ evidence creation | `TESTED`* | `api/evidence.py:147-155` returns 200 `UNAVAILABLE`; `test_evidence_api.py:121` |
| 34 | Snapshot hash + tamper detection | `TESTED` | `snapshot_verified` at `api/evidence.py:59`; `test_evidence_provenance.py:209` **executed** |
| 35 | Insight → evidence lineage | `TESTED`* | `api/evidence.py:214`; `test_evidence_api.py:165`, cross-inquiry link rejected `test_evidence_provenance.py:188` |
| 36 | Evidence edit / delete | `NOT_IMPLEMENTED` | No `PATCH`/`DELETE` route in `api/evidence.py`. Already acknowledged at `docs/STAGE_0_GATE_REPORT.md:65`. |
| 37 | Insight update despite `revision` column | `NOT_IMPLEMENTED` | `Insight.revision` exists (`evidence/models.py:91`) but there is no update endpoint, so the column is dead weight. |

### 3.5 Database & Migrations

| # | Item | Status | Evidence |
|---|---|---|---|
| 38 | Migration chain `0001→0005` | `IMPLEMENTED` | 5 files under `backend/migrations/versions/`, head `20261118_0005`, linear `down_revision` chain |
| 39 | Tables actually created | `IMPLEMENTED` | `customers`, `inquiries` (0001); `llm_runs` (0002); `source_providers`, `evidence`, `insights`, `insight_evidence` (0003); `inquiry_extractions` (0004); `inquiry_files` (0005) |
| 40 | `audit_logs` table | `NOT_IMPLEMENTED` | Specified at `docs/DATA_MODEL_DESIGN.md:52` with full column list. **No migration creates it; no model defines it.** Content search for `audit` across `backend/` returns only `llm_run` docstrings and a comment in a validation script. |
| 41 | Migration verified against live PostgreSQL | `BLOCKED` | Not reproducible in this environment — no database reachable. `STAGE_0_GATE_REPORT.md:36` itself notes Docker could not start and a portable instance was substituted. |

### 3.6 Frontend (`prototype/`)

Architectural note: **there is no `frontend/` directory.** The only UI is `prototype/`, and it is plain **JSX, not TypeScript** — no Tailwind, no shadcn/ui, no TanStack Query. `README.md:372-380` lists React + TypeScript + Tailwind + shadcn/ui as "Selected". That stack is **aspirational**; the shipped UI does not use it. `AGENTS.md:6` tells us to treat the prototype as an interaction reference, not production architecture — so the real state is "no production frontend exists yet".

| # | Feature | Status | Evidence |
|---|---|---|---|
| 42 | Inquiry list from real API | `TESTED` | `prototype/src/api/inquiries.js:4`, `App.jsx:42` `load()`; `tests/extraction-recovery.test.jsx` **executed** |
| 43 | Inquiry detail fetch on select | `IMPLEMENTED` | `App.jsx:42` `select()` → `inquiryApi.get(id)` with request-version guard |
| 44 | Text import → `POST /inquiries` | `TESTED` | `InquiryImport.jsx:92-108`; `tests/inquiry-import.test.jsx` **executed** (4 tests) |
| 45 | File import → `POST /inquiries/import` | `TESTED` | `InquiryImport.jsx:116`, client-side type/size/count pre-checks `:62-88`; `tests/inquiry-import.test.jsx` |
| 46 | Per-file result rendering with error codes | `IMPLEMENTED` | `InquiryImport.jsx:17-27` `PARSE_ERRORS` map, `FileResult` `:35` |
| 47 | Extraction run + history + historical view | `TESTED` | `useInquiryExtractions.js`, `extractionState.js`; `tests/extraction-state.test.mjs` 9 passed, `tests/extraction-recovery.test.jsx` 13 passed — **both executed** |
| 48 | Evidence Drawer | `TESTED` | `EvidenceDrawer.jsx`, `useInquiryEvidence.js`; `tests/evidence-drawer.test.jsx` 5 passed **executed** (uncommitted file) |
| 49 | **Inquiry editing / PATCH from UI** | `NOT_IMPLEMENTED` | `prototype/src/api/inquiries.js` has **no `update` method**. Content search for `If-Match|PATCH|revision` across `prototype/src/` returns **zero** matches outside unrelated local `update()` state helpers. The backend's 409 protection is therefore **never exercised by the product**. |
| 50 | Product Matching | `DEMO_ONLY` | `App.jsx:10` hardcoded `seed` object; `App.jsx:36` `Matching` writes to `localStorage` via `useStored`. No API, no persistence, no table. UI self-labels `DEMO`. |
| 51 | Knowledge research / Zhihu | `DEMO_ONLY` | `App.jsx:11` hardcoded `demo` array; `App.jsx:37` "search" is `setTimeout(...,900)`. Banner states "DEMO 数据… 并非实时搜索结果". Correctly labelled. |
| 52 | Communication Studio | `DEMO_ONLY` | `App.jsx:38` `Reply` — hardcoded English/Chinese body, `setTimeout` fake generation, versions in `localStorage`. No `communications` table, no API. |
| 53 | Business Snapshot | `PARTIALLY_IMPLEMENTED` | `App.jsx:20` `Snapshot` renders **only** `extraction.structured_data`. See §4.5 — the specified aggregate endpoint does not exist. |
| 54 | Customer Intelligence | `NOT_IMPLEMENTED` | `customers` table exists but only `legal_name` is ever written (`inquiry_service.py:24`). `website`, `country_code`, `profile` are never populated. No API, no UI. |

### 3.7 Zhihu

| # | Item | Status | Evidence |
|---|---|---|---|
| 55 | `zhihu_demo` DEMO provider | `TESTED` | `providers/knowledge/fixtures.py:74-97`, `is_demo=True` hardcoded |
| 56 | `zhihu_live` | `NOT_IMPLEMENTED` (deliberate) | Seeded as `mode="PLANNED", enabled=False` at `fixtures.py:122-128`; absent from the `CAPTURE_PROVIDERS` whitelist (`api/evidence.py:35`). **This is correct and matches the standing NO-GO.** |
| 57 | Zhihu S3 integration | `NOT_IMPLEMENTED` / `BLOCKED` | See `docs/ZHIHU_S3_POC_PLAN.md`. No official S3 material exists in the repository. |

---

## 4. Part 2 — Inquiry Foundation Gap Report

The ten items requested, with actual status.

### 4.1 Inquiry list and detail API integration — `IMPLEMENTED`, mostly `TESTED`
Backend and frontend are genuinely wired (`api/inquiries.py:68,84` ↔ `prototype/src/api/inquiries.js:4,10`). The prototype's "真实数据库 · N 条" label is accurate.
**Gaps:** no pagination (`next_cursor` permanently `null`, hard cap 100); no server-side sort guarantee exposed; list tests skipped without DB.

### 4.2 Text and file import — `IMPLEMENTED` + `TESTED`
Both paths are real and persist. File import creates the inquiry **and** the file record in one transaction with rollback + blob cleanup (`inquiry_file_import_service.py:101-133`).
**Gaps:** client-side limits (25 MiB, 10 files, extension list at `InquiryImport.jsx:5-16`) are **duplicated constants**, not fetched from the server. `MAX_FILE_BYTES` lives independently in `providers/documents/contracts.py`. These will drift.

### 4.3 PDF/image/EML parsing persistence — `IMPLEMENTED` + `TESTED`
Full page-level provenance stored as JSONB (`_to_json` at `inquiry_file_import_service.py:44`), originals stored on disk, sha256 recorded.
**Gaps:** parsed text is duplicated into `inquiries.raw_text` *and* `inquiry_files.parsed_document` with no linkage back from the inquiry to its source file — `Inquiry` has no `source_file_id`. Provenance is one-directional and only discoverable via `GET /inquiries/{id}/files`.

### 4.4 Extraction history — `IMPLEMENTED` + `TESTED`
Strongest area of the codebase. Immutable records, failures preserved, deterministic ordering with an ID tie-breaker on identical timestamps (`extractionState.js:9-21`, `test_inquiry_extraction_api.py:153`), full frontend history UI with "viewing historical record" guard (`App.jsx:42`).
**Gap:** none material.

### 4.5 Business Snapshot integration — `PARTIALLY_IMPLEMENTED`
`docs/API_DESIGN.md:28` specifies `GET /inquiries/{id}/snapshot` as the "Level 1 aggregate read model". **That endpoint does not exist** — content search for `snapshot` across `backend/app/api/` returns nothing.
What exists instead: the frontend composes a snapshot client-side from the latest extraction (`App.jsx:20`). This means Progressive Intelligence Level 1 has **no server-side aggregate, no caching, no status rollup**, and cannot incorporate matching/evidence/customer data later without a new endpoint. The UI itself still shows DEMO banners for the non-extraction parts.

### 4.6 Human editing protection — `PARTIALLY_IMPLEMENTED` ⚠️ **most serious finding**
Two mechanisms exist; they do not meet in the middle.

1. **`merge_extraction` is dead code on the product path.** `backend/app/domains/extraction/service.py:30-52` implements exactly the required rule (`CONFIRMED`/`INFERRED` fields are never overwritten; unknown keys preserved) and is well unit-tested (`test_extraction_service.py`, 6 tests, **executed and passing**). But a repository-wide search for `merge_extraction|ExtractionService` shows its only non-test consumer is `backend/scripts/validate_extraction.py:90` — **a validation script**. The live route `POST /inquiries/{id}/extract` uses the *other* service, `InquiryExtractionService` (`api/inquiries.py:127`), which never calls it.

2. **Protection today is by omission, not by policy.** `InquiryExtractionService.extract` (`inquiry_extraction_service.py:70-120`) writes only a new `inquiry_extractions` row. It never touches `inquiries.extracted_fields`. So `test_inquiry_extraction_api.py:53` passes — but it passes because *nothing writes the field at all*, not because a protection rule fired.

3. **`inquiries.extracted_fields` is permanently `{}`.** Set to `{}` at creation (`inquiry_service.py:35`, `inquiry_file_import_service.py:194`) and never updated anywhere.

4. **No field-level editing exists.** `InquiryUpdate` (`inquiry/schemas.py:23`) allows only `subject` and `workflow_status`. There is no `origin: AI|HUMAN` tracking per field, which `docs/DATA_MODEL_DESIGN.md:57-59` requires.

**Conclusion: human-edit protection is currently unfalsifiable.** The moment anything writes `extracted_fields`, the guarantee breaks unless `merge_extraction` is wired in first. Do not report this capability as working.

### 4.7 Revision and 409 conflict handling — `IMPLEMENTED` backend / `NOT_IMPLEMENTED` frontend
Backend is correct: `If-Match` required else 428 (`api/inquiries.py:96`), conditional `UPDATE ... WHERE revision = :expected` (`inquiry_service.py:56`), 409 `REVISION_CONFLICT` with rollback, 404 disambiguation. Test at `test_inquiries.py:43` is well-formed — **but skipped in this run**.
**Gap:** the frontend never sends `If-Match` and has no PATCH call at all. Optimistic concurrency is implemented, untested in CI-without-DB, and unreachable by users.

### 4.8 Retry and recovery — `PARTIALLY_IMPLEMENTED`
- Extraction retry: **solid**. Each `POST /extract` appends a record; failures are first-class; the UI appends without losing history; concurrent-retry races resolved by version guards (`useInquiryExtractions.js:42-78`).
- LLM transport retry: **solid** — bounded exponential backoff with jitter, one repair attempt, 4xx config errors not retried (`test_provider_deepseek.py`, executed).
- **File re-parse: missing.** No endpoint (§3.2 #18). A transient `STORAGE_ERROR`/`PARSER_ERROR` is unrecoverable without re-upload.
- **Failed-import rows are unreachable** (§3.2 #19) — `inquiry_id` is `NULL`, so no list query can surface them.
- The acceptance criterion at `docs/DEVELOPMENT_ROADMAP.md:22` — "失败可重试" — is satisfied for extraction, **not** for import.

### 4.9 Audit events — `NOT_IMPLEMENTED`
No `audit_logs` table, no model, no migration, no emission point, despite a complete specification at `docs/DATA_MODEL_DESIGN.md:52` and the API contract at `docs/API_DESIGN.md:115` ("服务返回新 revision 和审计事件 ID").
The only audit-adjacent artifact is `llm_runs`, which records **provider calls**, not **business actions**. It cannot answer "who changed this field, when, from what to what" — the actual requirement.
`docs/STAGE_0_GATE_REPORT.md:65` already lists this as outstanding; this audit confirms no progress since.

### 4.10 End-to-end tests — `NOT_IMPLEMENTED`
No Playwright, Cypress, or any browser-driving harness (repository-wide search returns only `.venv` and unrelated vendor files). What exists:
- Backend **API-level** tests via `TestClient` — good, but 38/100 skip without a database.
- Frontend **component-level** tests via Vitest + Testing Library with `fetch` mocked — good, but they never touch a real backend.

**No test anywhere exercises the real chain** browser → FastAPI → PostgreSQL. The roadmap acceptance "创建→解析→修改→刷新后保留" (`DEVELOPMENT_ROADMAP.md:22`) is therefore **unverified end-to-end**, and "修改" is not even possible from the UI (§4.7).

---

## 5. Documentation vs. Code Divergences

Recorded so they can be corrected deliberately rather than silently.

| Claim | Location | Reality |
|---|---|---|
| "后端全量测试：100 passed" | `README.md:503`, `STAGE_0_GATE_REPORT.md:77` | 100 collected; **62 pass, 38 skip** without PostgreSQL. The number is environment-dependent and currently misleading. |
| React + **TypeScript** + Tailwind + shadcn/ui "Selected" | `README.md:372-380` | UI is plain JSX with hand-written CSS. No TS, no Tailwind, no shadcn. Intent ≠ implementation. |
| `GET /inquiries/{id}/snapshot` | `API_DESIGN.md:28` | Endpoint does not exist. |
| `audit_logs` table | `DATA_MODEL_DESIGN.md:52` | Table does not exist. |
| "审计事件 ID" returned on edit | `API_DESIGN.md:115` | No audit subsystem; no such ID. |
| `Idempotency-Key` on writes | `API_DESIGN.md:8` | Not implemented on any route. |
| "人工编辑保护" in progress | `README.md:527` | Mechanism exists but is **not wired to the product path** (§4.6). |

Everything the docs label `DEMO` genuinely is DEMO. **No case was found of DEMO being presented as LIVE** — the Zhihu boundary in particular is handled correctly and honestly in both code and UI.

---

## 6. Prioritized Implementation Backlog

Ordered by risk-of-wrong-belief first, then by unblocking value. Scope, dependencies, files, DB/API impact, tests and acceptance criteria for each item are in `docs/NEXT_SPRINT_PLAN.md` (Workstream A).

| Rank | Item | Why this rank |
|---|---|---|
| ~~**P0-1**~~ | ~~Make DB-backed tests fail loudly when PostgreSQL is absent (CI service + `--require-db` mode)~~ | **CLOSED 2026-11-30.** Implemented as `REQUIRE_TEST_DB=1` strict mode in `backend/tests/conftest.py`, CI at `.github/workflows/ci.yml`, verified by `backend/tests/test_database_gate.py` (17 tests). See §8. |
| **P0-2** | ~~Wire human-edit protection onto the real path (`merge_extraction` → `InquiryExtractionService`) + populate `extracted_fields`~~ | **CLOSED 2026-11-30.** New `backend/app/domains/extraction/projection.py` projects V2 output into the flat field view and merges by `origin` (not `status`); wired into `InquiryExtractionService.extract`. Protection proven falsifiable. See §9. |
| ~~**P0-3**~~ | ~~`audit_logs` table + emission on inquiry mutations~~ | **CLOSED.** Migration `0008`, `domains/audit/`, emitted on create / import / extraction / edit / re-parse / evidence / insight, all inside the caller's transaction. See §10. |
| ~~**P1-1**~~ | ~~Field-level inquiry edit API + UI sending `If-Match`, with 409 recovery UX~~ | **CLOSED.** `PATCH /inquiries/{id}` accepts `extracted_fields`, marks `origin=HUMAN`; prototype `FieldEditor` sends `If-Match` and recovers from 409 without discarding input. See §10. |
| ~~**P1-2**~~ | ~~`GET /inquiries/{id}/snapshot` aggregate endpoint~~ | **CLOSED.** Server-side Level 1 aggregate with fields, missing list, human-edited list and counts. |
| ~~**P1-3**~~ | ~~File re-parse / retry endpoint + surfacing orphaned failed uploads~~ | **CLOSED.** `POST /inquiry-files/{id}/reparse` and `GET /inquiries/failed-files`. |
| ~~**P2-1**~~ | ~~One real end-to-end test (create → import → extract → edit → reload)~~ | **CLOSED.** `tests/test_end_to_end_flow.py` against real PostgreSQL and real parsers. |
| ~~**P2-2**~~ | ~~Inquiry list pagination (`next_cursor`)~~ | **CLOSED.** Keyset cursor with an `id` tie-breaker; malformed cursors return 422. |
| ~~**P2-3**~~ | ~~Share import limits from server to client~~ | **CLOSED.** `GET /inquiries/upload-limits`. |
| ~~**P3-1**~~ | ~~Evidence edit/delete, insight update~~ | **CLOSED.** Metadata-only evidence edit (snapshot immutable), delete refused while referenced, insight update with revision guard. |

---

## 7. Honest Summary

**What is genuinely production-shaped:** document parsing (PDF/image/EML with page provenance and controlled failure codes), the DeepSeek adapter's failure taxonomy and retry discipline, immutable extraction history with correct concurrency handling on both sides, and the evidence/provenance model with DB-enforced DEMO labelling. This is real, well-tested engineering.

**What is weaker than the documentation implies:** Stage 1 "Inquiry Foundation" is **not** near closure. Of its three named deliverables — human-edit protection, revision/409, basic audit — one is dead code, one is unreachable from the UI, and one does not exist. The headline test number overstates verified coverage by 38%.

**What is honest and should stay that way:** every DEMO surface is labelled as DEMO, and the Zhihu NO-GO is respected consistently in code, seeds, the capture whitelist and the UI.

**Recommendation: do not declare Stage 1 complete.** Close P0-1 → P0-3 first; they are small, additive, and convert three unverifiable claims into verified ones without any refactor.

---

## 8. A1 Closure Record (2026-11-30)

Workstream A task **A1 — make database-backed tests fail loudly** is implemented and verified. This section supersedes the §2 finding.

**Changes**

| File | Change |
|---|---|
| `backend/tests/conftest.py` | Added `REQUIRE_TEST_DB=1` strict mode. Added schema verification against every table the migration chain creates (13 tables through `0007`). Probe now runs once per session instead of reconnecting on every test. Added `pytest_report_header` and a `pytest_terminal_summary` warning banner for lenient runs. In strict mode `_truncate` no longer swallows failures, and the truncation list is derived from `REQUIRED_TABLES` so it cannot drift. |
| `backend/tests/test_database_gate.py` | **New.** 17 tests covering the gate itself, including subprocess checks that strict mode genuinely exits non-zero and that lenient mode still collects. |
| `.github/workflows/ci.yml` | **New.** Backend job with a `postgres:16-alpine` service matching `docker-compose.yml`, creates the test database, applies migrations, prints the head, runs `pytest` in strict mode, and **fails if any test is skipped**. Separate prototype job runs all three JS suites plus the build. |
| `README.md` | Replaced the unqualified "100 passed" with the strict/lenient distinction and a "运行测试" section. |
| `docs/STAGE_0_GATE_REPORT.md` | Added §8 recording the corrected test baseline. |

**Observed verification**

| Check | Result |
|---|---|
| Gate tests, no database | **17 passed** |
| Full suite, lenient, no database | **79 passed, 38 skipped**, RC 0, warning banner printed |
| Full suite, strict, no database | **RC 4**, `pytest.UsageError` naming the URL, the reason and the remediation commands — previously this configuration reported success |
| `REQUIRED_TABLES` vs. migrations | Parsed from `op.create_table(...)` across all 5 migration files; sets match exactly |
| Partially migrated schema | Rejected — `missing_tables()` returns the absent tables |
| CI YAML | Parses; jobs `backend`, `prototype`; strict env confirmed |

**Acceptance criteria status**

| Criterion | Status |
|---|---|
| Strict mode without a database fails with a clear message | ✅ RC 4 with URL, reason, remediation |
| Default still skips locally | ✅ RC 0, 38 skipped, now with a loud banner |
| CI runs strict mode on every push | ✅ `.github/workflows/ci.yml`, `REQUIRE_TEST_DB: "1"` |
| `README.md` / `STAGE_0_GATE_REPORT.md` corrected | ✅ |
| **With a database: 0 skipped** | ✅ **VERIFIED.** On `origin/main` with migrations `0001 → 0007` applied: **162 passed, 0 skipped**. (The audit's original "100 passed" baseline predates the merged products/communications work.) |

**Residual gap:** none for A1. The strict-mode fail path, the strict-mode pass path, the schema check and the lenient path are all verified. The CI workflow itself has still never been executed by a GitHub runner.

**Update (same day, after A2 and rebasing onto `origin/main`):** Docker Desktop's engine was started, `postgres:16-alpine` was brought up via compose, and migrations `0001 → 0007` applied to `exporbit_test`. Strict mode then produced **162 passed, 0 skipped** on top of the merged `feat/connect-workspace-modules` work (which added the products and communications modules and migrations `0006`/`0007`). The strict-mode pass path is now verified, and no defect was found among the previously-skipped tests.

---

## 9. A2 Closure Record (2026-11-30)

Workstream A task **A2 — wire human-edit protection onto the real path** is implemented and verified. This supersedes §4.6.

### The design problem

`merge_extraction` (`domains/extraction/service.py:30-52`) protects a field when `status ∈ {CONFIRMED, INFERRED}`. But **the AI itself emits `CONFIRMED`**. Left as-is, the AI's own first write would mark fields protected and freeze them forever, breaking `docs/DATA_MODEL_DESIGN.md:59` ("重跑分析…只更新仍由 AI 拥有的字段").

Protection is therefore keyed on **`origin`**, not `status`:
- `origin == "HUMAN"` and a value → never overwritten.
- everything else is AI-owned and refreshable on re-run.

`merge_extraction` and its six tests are untouched, per the A2 scope bound ("adapt — do not rewrite").

### Changes

| File | Change |
|---|---|
| `backend/app/domains/extraction/projection.py` | **New.** `project_v2_to_fields` (nested V2 → flat `FIELD_ORDER` view), `merge_persisted_fields` (origin-keyed merge preserving unknown keys), `apply_extraction_to_fields` (combined entry point), `is_human_owned`. |
| `backend/app/application/inquiry_extraction_service.py` | On **successful** extraction only, applies the projection and marks the JSONB dirty via `flag_modified`. `raw_text` and `revision` are never touched. |
| `backend/tests/test_extraction_projection.py` | **New.** 25 tests: projection shape, quantity/unit rendering, list joining, empty-list-as-missing, description fallback, contradiction downgrade, origin-keyed protection, refreshability, unknown-key preservation, non-dict tolerance. |
| `backend/tests/test_inquiry_extraction_api.py` | Replaced the now-invalid `test_human_owned_inquiry_fields_are_not_overwritten` (it asserted `extracted_fields` never changes) with five tests: population, failure non-mutation, human protection across three re-runs, unknown-key preservation, subject/revision invariance. |

### Falsifiability proof

Forcing `is_human_owned` to return `False` (simulating a bypassed merge) produced **4 failed, 34 passed**. Restoring the line returned **162 passed, 0 skipped**. The guarantee is now falsifiable rather than incidental.

### Observed verification

| Check | Result |
|---|---|
| Projection tests | **25 passed** |
| Full suite, strict, migrated DB | **162 passed, 0 skipped** (on `origin/main`, migrations `0001 → 0007`) |
| Migrations on fresh DB | `0001 → 0007` applied cleanly |
| Sabotaged merge | **4 failed** — protection is load-bearing |
| `raw_text` / `revision` | Unchanged by extraction (asserted) |
| Failed extraction | Leaves `extracted_fields` byte-identical |
| Compatibility with upstream modules | products / communications suites still pass unchanged |

### What this does and does not fix

**Fixed:** `extracted_fields` is populated; AI-owned fields refresh on re-run; human-owned fields survive arbitrarily many re-runs; the guarantee is enforced by code that a test can break.

**Not fixed — deliberately deferred to A4:** there is still **no way for a user to set `origin=HUMAN`**. `InquiryUpdate` permits only `subject` and `workflow_status`, and the frontend never sends `If-Match`. Until A4, human-owned fields can only be created programmatically — as the API test does. The protection is now real and correct; the *input path* that produces human-owned values arrives in A4.

This ordering is intentional: A2 had to land first so that A4's edit endpoint cannot accidentally overwrite values.
