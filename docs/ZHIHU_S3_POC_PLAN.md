# Zhihu S3 Integration — POC Plan

> **状态更新（2026-12-01）**：官方已提供开放平台、Access Secret 申请入口、
> HTTP API 协议与 `zhihu-cli` Skill，§2 的「无官方资料」前提不再成立。
> LIVE 已按 `docs/ZHIHU_LIVE_DECISION_S3.md` 接入（`zhihu_live` + `global_search`）。
> 本文件保留为决策过程记录。

- Date: 2026-11-30
- Status of this document: **preparation only. No implementation authorized.**
- Standing decision: **NO-GO for LIVE** (`docs/ZHIHU_PROVIDER_DECISION.md`, 2026-11-18)
- This document **does not override** that decision and does not advance it to GO.

---

## 1. Decision Status — Unchanged

The repository decision remains **NO-GO (LIVE)**. Per `docs/ZHIHU_PROVIDER_DECISION.md`:

- `zhihu_live` stays `PLANNED` and disabled.
- `zhihu_demo` (`DEMO`) and `manual_import` (`MANUAL`) remain the only Zhihu-category paths.
- No crawler, proxy, or browser-automation dependency may be introduced for Zhihu.

Code currently honours this correctly, verified in this audit:

| Control | Location | State |
|---|---|---|
| `zhihu_live` seeded disabled | `backend/app/providers/knowledge/fixtures.py:122-128` | `mode="PLANNED"`, `enabled=False` ✅ |
| Capture whitelist excludes it | `backend/app/api/evidence.py:35-37` | only `zhihu_demo` ✅ |
| Non-adapter providers rejected | `backend/app/api/evidence.py:138-145` | 409 `PROVIDER_NOT_AVAILABLE` ✅ |
| DEMO flag DB-enforced | `backend/app/domains/evidence/models.py:45` | `is_demo = (provider_mode = 'DEMO')` ✅ |
| UI states DEMO explicitly | `prototype/src/App.jsx:37` | "DEMO 数据… 并非实时搜索结果" ✅ |

**This plan changes none of the above.** It defines what evidence would be required to *reopen* the decision, and what a controlled POC would look like **if and when** that evidence arrives.

Per `ZHIHU_PROVIDER_DECISION.md:33-38`, reopening requires **all four** of: written authorization / official API access; reproducible success-rate, rate-limit, field and failure-mode records; legal confirmation on citation, snapshot storage, deletion and retention; and demonstrated single-source failure isolation.

---

## 2. Availability of Official S3 Technical Resources — BLOCKED

The task instructed: *"Inspect official S3 technical resources supplied by the project owner."*

**No such resources were found.** Searches performed across the repository and session workspace:

| Search | Result |
|---|---|
| Files matching `zhihu`/`知乎` + `s3`/`api`/`token`/`hot list`/`direct answer` | Only existing project docs (`ZHIHU_PROVIDER_DECISION.md`, `API_DESIGN.md`, `PROVIDER_DESIGN.md`, `TECH_STACK_DECISIONS.md`, `TECHNICAL_ARCHITECTURE.md`) and a prototype build artifact — **no vendor material** |
| `hot.?list`, `direct.?answer`, `热榜`, `搜索接口`, `appkey`, `access.?token` | No matches outside `.venv` vendor noise |
| `*.pdf`, `*.docx`, `*.yaml`, `*.har`, `openapi*`, `postman*` | **No matches** anywhere in the repository |
| `docs/`, `outputs/`, `backend/data/` contents | No S3 specification, schema dump, sample response or quota sheet |
| Credentials | `.env.example:13` contains `ZHIHU_PROVIDER_API_KEY=` — an **empty placeholder only** |

No API documentation, endpoint specification, authentication guide, response schema, quota sheet or credential was supplied.

**Per the task's own instruction — "If credentials or official documentation are unavailable, mark the relevant checks BLOCKED" — every technical determination below is BLOCKED.**

No endpoint has been invented. No undocumented API has been described or implemented. No network call to any Zhihu property was made during this audit.

---

## 3. Required Determinations — All BLOCKED

Each row states what must be answered, why it cannot be answered now, and the exact artifact that would unblock it.

| # | Determination | Status | Why blocked | Unblocking artifact required |
|---|---|---|---|---|
| 1 | **Authentication** — scheme, credential type, rotation, server-side-only handling | `BLOCKED` | No auth documentation; `.env.example` placeholder is empty | Official auth specification + a scoped non-production credential |
| 2 | **Search capabilities** — query syntax, filters, pagination, sort, result ceiling | `BLOCKED` | No API surface documented | Official endpoint reference with request parameters |
| 3 | **Global search** — scope, index coverage, freshness/lag, language handling | `BLOCKED` | Capability existence not confirmed by any supplied source | Official capability description + coverage statement |
| 4 | **Hot List** — availability, refresh cadence, ranking semantics, region scope | `BLOCKED` | Not documented in any supplied material | Official Hot List endpoint specification |
| 5 | **Direct Answer** — whether returned content is extractive or generated; attribution and citation obligations | `BLOCKED` | Unknown; **critical** — a generated answer is not primary evidence and cannot enter the evidence chain as a source document | Official description incl. provenance/attribution rules |
| 6 | **Quotas** — QPS, daily/monthly caps, burst policy, throttling response, overage behaviour | `BLOCKED` | No rate-limit documentation | Official quota and rate-limit policy |
| 7 | **Actual response schemas** — field names, types, nullability, stability guarantees, versioning | `BLOCKED` | No schema or sample payload supplied. **Schemas must be observed from real responses, never assumed** | Official schema + real sample responses, or sandbox access |
| 8 | **Usage restrictions** — permitted use, redistribution, caching/snapshot retention limits, deletion obligations, attribution requirements | `BLOCKED` | No terms supplied. This is a **legal** gate, not an engineering one | Written terms of use / authorization scope |
| 9 | **Evidence compatibility** — can results populate `SourceDocument` without fabricating fields? | `BLOCKED` (structurally assessable, see §4) | Depends on #5, #7, #8 | Resolution of #5, #7, #8 |

---

## 4. Evidence Compatibility — Structural Pre-Assessment

This is the one area where useful preparation is possible **without** vendor material, because it depends on *our* contract, which is already fixed in code.

Our normalized contract — `backend/app/providers/knowledge/contracts.py:44-56`:

```python
@dataclass(frozen=True)
class SourceDocument:
    title: str
    canonical_url: str | None
    content: str
    source_category: SourceCategory
    provider_mode: ProviderMode
    is_demo: bool
    publisher: str | None = None
    published_at: datetime | None = None
    usage_note: str | None = None
```

And the persisted evidence record — `backend/app/domains/evidence/models.py:37-71` — additionally requires `content_hash`, `captured_at`, `availability_status`, `credibility_status`, with a non-empty snapshot enforced by `ck_evidence_snapshot_not_empty`.

Field-by-field compatibility risk, assuming a hypothetical compliant search API:

| Our field | Expected mapping | Risk |
|---|---|---|
| `title` | Answer/article title | Low |
| `canonical_url` | Permalink | Low — **must be a stable public permalink**, not a tokenized or expiring URL |
| `content` | Answer body | **High** — if the API returns only a snippet, the snapshot is a fragment. `PROVIDER_DESIGN.md:71` forbids a summary substituting for the original snapshot |
| `source_category` | `ZHIHU` | None |
| `provider_mode` | `LIVE` | Gated on decision reversal |
| `is_demo` | `False` | None |
| `publisher` | Author handle | **Medium** — personal-data handling must be confirmed under #8 |
| `published_at` | Publish/edit timestamp | Medium — edited answers may expose only one of the two |
| `usage_note` | License/attribution text | **High** — cannot be populated without #8 |
| `content_hash` | sha256 of snapshot | Low — computed locally |

**Two structural blockers already identifiable:**

1. **Snippet-only responses are evidence-incompatible.** Our model stores a verifiable snapshot and checks it by hash (`snapshot_verified`, `api/evidence.py:59`). A truncated snippet would make `snapshot_verified` meaningless as proof of what was actually said.
2. **Direct Answer is categorically different.** If Direct Answer returns a *generated* response, it is a derived artifact, not a source document. Per `PROVIDER_DESIGN.md:71`, derived content must reference a parent evidence ID and cannot replace the original snapshot. It would need either a distinct representation or outright exclusion — **it must not be written as `SourceCategory.ZHIHU` evidence.**

Neither blocker can be resolved without #5, #7 and #8.

---

## 5. Proposed POC — Conditional, Not Authorized

**Entry condition (all must hold before any code is written):**

1. Official S3 documentation received and reviewed.
2. A scoped, non-production credential issued for testing.
3. Written usage terms confirming citation, snapshot retention and deletion obligations.
4. A new decision record explicitly superseding the NO-GO, per `ZHIHU_PROVIDER_DECISION.md:33`.

**If and only if those hold**, the POC proceeds in the staged form below. Each stage has a hard stop.

### Stage Z0 — Documentation review (no code)
Produce a capability matrix answering §3 items 1–8 from the official material only. Explicitly mark anything the documentation does not state. **Stop if** auth, quotas or usage terms remain undefined.

### Stage Z1 — Read-only probe behind a disabled flag
Minimal client that performs a small number of authenticated reads against documented endpoints only. Captures: real response schemas, HTTP status taxonomy, latency, rate-limit headers and throttle behaviour. Runs **outside** the business path; writes nothing to `evidence`.
- Constraints: documented endpoints only; no login bypass, no captcha handling, no robots circumvention; credentials server-side only, never logged or returned (`PROVIDER_DESIGN.md:26`).
- **Stop if** observed schemas or quotas contradict the documentation.

### Stage Z2 — Contract conformance
Map observed responses onto `SourceDocument` and record every field that cannot be populated **without fabrication**. Explicitly answer: is full content available, or snippets only? Is Direct Answer extractive or generated?
- **Stop if** a required evidence field can only be filled by invention, or if content is snippet-only (§4 blocker 1).

### Stage Z3 — Failure isolation
Verify the standing guarantee holds with a real provider: provider down/throttled/erroring must yield `UNAVAILABLE` with **no** evidence created, while inquiry, parsing, extraction and historical evidence remain fully functional — mirroring the existing proof at `backend/tests/test_evidence_api.py:121` and `test_evidence_provenance.py:141`.
- **Stop if** any Zhihu failure degrades a core flow.

### Stage Z4 — Report and second decision
Produce `outputs/POC_ZHIHU_S3_REPORT.md` with success rate, quota observations, schema stability, failure modes and compliance findings. Then a **new** go/no-go record. **LIVE remains disabled until that record is accepted.**

**Architecture constraints throughout:** implement as a `KnowledgeProvider` behind the existing protocol — no new service, no Redis, no Celery, no queue, no LangGraph, no browser automation. One adapter file plus configuration; no change to the evidence schema unless Z2 proves it necessary, in which case it returns as a separate proposal.

---

## 6. What Must Not Happen

Restated from `ZHIHU_PROVIDER_DECISION.md:40-45`, and binding on this plan:

- Do not call undocumented endpoints or bypass login, captcha, robots or access controls.
- Do not guess endpoint paths, parameters or schemas from blog posts, network captures or community reverse-engineering.
- Do not write scraped or unauthorized content into the repository, tests, reports or demo data.
- Do not enable `zhihu_live`, add it to `CAPTURE_PROVIDERS`, or flip its seed to `enabled=True` before a new accepted decision record.
- Do not present DEMO data as live results, or state "知乎已接入" anywhere in UI, docs or reports.
- Do not introduce dedicated infrastructure for Zhihu.

---

## 7. Current Recommendation

**Hold at NO-GO.** Zero of the nine technical determinations can be made, because no official material was supplied.

The correct next action is **not engineering** — it is obtaining, from the project owner: the official S3 documentation, a test credential, and written usage terms. Until those arrive, Zhihu work should consume no sprint capacity beyond this plan, and Workstream B in `docs/NEXT_SPRINT_PLAN.md` stays blocked by design.

The existing DEMO + manual-import path remains fully functional and honestly labelled, and the core product does not depend on Zhihu (`PROVIDER_DESIGN.md:76`). Nothing is on fire; this is a procurement/legal dependency, not a technical debt.
