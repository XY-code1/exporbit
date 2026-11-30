# 阶段 3（Knowledge &amp; Evidence）实施记录

- 日期：2026-11-30
- 范围：`docs/DEVELOPMENT_ROADMAP.md` 阶段 3 —— 业务问题、研究运行、Provider 模式、单源失败隔离、discovery candidate 晨升
- 口径：只记录已运行、可复核的结果

## 1. 起点审计

Evidence / Insight / Provider 注册表在阶段 0（POC-05）已经建成，本轮不重建：

| 已有能力 | 位置 |
|---|---|
| `source_providers` 四模式（LIVE/MANUAL/DEMO/PLANNED） | 迁移 `0003`、`providers/knowledge/fixtures.py` |
| `evidence` 快照 + sha256 + `is_demo` 表级约束 | `evidence/models.py:45` |
| `insights` + `insight_evidence` 溯源 | `evidence/models.py:74-107` |
| 采集白名单（仅 `zhihu_demo`） | `api/evidence.py:35` |
| Provider 离线不产生证据 | `test_evidence_api.py:121` |

`scripts/validate_provenance.py:287-288` 自己记录了阶段 3 的待办，与本轮范围一致：
未持久化 research_run / 部分失败、未实现 candidate 晨升、未接前端。

**真正的问题有两处：**

1. **跳过晨升闸门。** 前端 `useInquiryEvidence.js:50` 在循环里直接调用
   `captureProvider`，Provider 输出**直接写成 Evidence**。`docs/PROVIDER_DESIGN.md:71`
   要求 Provider 结果先是 discovery candidate，只有人工接受才成为证据。这条闸门此前不存在。

2. **业务问题不持久化。** 只存在 `localStorage`（`App.jsx` 的 `tp_questions`），
   刷新即丢，且与询盘无关联。`docs/DATA_MODEL_DESIGN.md:43` 定义了
   `business_questions` 表但从未建表。

## 2. 本轮交付

迁移 `20261130_0010`：

| 表 | 作用 |
|---|---|
| `business_questions` | 业务问题持久化，带 status/origin/sort_order/revision |
| `research_runs` | 一次研究执行，含 `PARTIAL_SUCCESS` 与逐 Provider 结果 |
| `discovery_candidates` | Provider 输出的人工决策闸门，`evidence_id` 唯一约束保证只晨升一次 |

API：

```
GET/POST      /inquiries/{id}/business-questions
PATCH/DELETE  /inquiries/{id}/business-questions/{qid}     (PATCH 需 If-Match)
POST          /inquiries/{id}/research-runs
GET           /inquiries/{id}/research-runs
GET           /inquiries/{id}/discovery-candidates?state=
POST          /inquiries/{id}/discovery-candidates/{cid}/decision
```

前端：`ResearchPanel.jsx`、`useResearch.js`、`api/research.js`；
`Knowledge.jsx` 改为使用服务端业务问题，移除 localStorage 版本。

## 3. 关键设计取舍

### 3.1 三种成功状态，不允许把不完整当完整

`research_runs.status` 区分 `SUCCESS` / `PARTIAL_SUCCESS` / `FAILED`，并单独记录
`succeeded_count` / `failed_count` 与每个 Provider 的 `provider_results`。

一个源成功、一个失败时是 `PARTIAL_SUCCESS`，**不是** `SUCCESS`。
UI 显示「部分来源失败」，并有测试断言 `全部来源成功` 不会同时出现。

### 3.2 单源失败必须隔离

Provider 抛 `KnowledgeProviderError` 只影响该 Provider：记 `UNAVAILABLE` + 错误码，
该 Provider 健康状态置为不可用，其余继续。研究结束后询盘读、证据读均正常
（`test_provider_outage_is_isolated_and_recorded_as_partial_failure`）。

### 3.3 晨升不得改写内容

`decide_candidate(ACCEPTED)` 直接复用 candidate 已存的 `captured_text` 与
`content_hash` 创建 Evidence，不重新抓取。测试断言证据与候选的快照、哈希、
`is_demo`、`provider_mode` 完全一致。这样「用户审阅的内容」与「进入证据链的内容」
不可能不一致。

`discovery_candidates.evidence_id` 有唯一约束，重复接受返回 409
`CANDIDATE_ALREADY_DECIDED`，不会产生第二条证据。

### 3.4 DEMO 标记贯穿全程

`discovery_candidates` 与 `evidence` 使用同一条表级约束
`is_demo = (provider_mode = 'DEMO')`。有测试直接尝试写入矛盾值并断言
`IntegrityError`。晨升后 `is_demo` 仍为 `true`（`test_demo_results_keep_machine_flag_end_to_end`）。

### 3.5 知乎决议的代码级保障

`RESEARCH_PROVIDERS` 只包含 `zhihu_demo`。`zhihu_live` 与 `fixture_live` 都不在其中，
有测试直接断言这一点。指定 `zhihu_live` 运行研究时返回 `SKIPPED` +
`PROVIDER_NOT_AVAILABLE`，**不出网**，绝不冒充已接入。

## 4. 过程中发现并修复的迁移缺陷

降级 `0010 → 0009` 首次执行失败：

```
CheckViolation: check constraint "ck_audit_logs_action" is violated by some row
```

原因：降级时先把 `action` 白名单收窄，但库里已有使用新动作的审计行，重建约束必然失败。
`0009` 的降级有同样问题（此前未暴露，因为当时库里还没有客户类审计行）。

修复：降级时先删除使用新动作的审计行，再重建约束。两级降级现已验证通过
（`0010 → 0009 → 0008 → 0010`）。

## 5. 实测结果

| 项目 | 结果 |
|---|---|
| 迁移链 | `0001 → 0010`，head `20261130_0010` |
| 降级回滚 | `0010 → 0009 → 0008` 与再升级均通过 |
| 后端全量（严格模式） | **240 passed / 0 skipped** |
| 本轮新增 | `test_research_runs.py`（17 项） |
| 原型 `test:ui` | **34 passed**（含新增 7 项研究面板用例） |
| 原型 `test:extractions` / `test:sites` | 9 / 4 passed |
| 原型 `npm run build` | 成功 |

## 6. 已知限制

- 研究只接入 `zhihu_demo` 一个可执行源。海外搜索、官方来源、企业知识均未接入，
  `RESEARCH_PROVIDERS` 扩充时需各自验证授权与条款。
- `PARTIAL_SUCCESS` 的 Provider 结果存于 JSONB，未单列成表。当前查询模式不需要，
  按 `docs/DATA_MODEL_DESIGN.md:69`「JSONB 只在真实查询模式出现后添加索引」处理。
- 研究是同步执行。单个 Provider 很快，但接入慢速外部源后需要改为异步任务——
  届时按路线图引入队列须先立决策记录，本轮不动。
- `business_questions.status` 在成功研究后置为 `RESEARCHING`，尚无「已回答」的自动判定；
  由人工改为 `ANSWERED` 或 `DISMISSED`。
- 无面向用户的审计查询端点。

## 7. 不在本轮范围

知乎 LIVE（维持 NO-GO）、真实外部搜索接入、自动观点冲突识别（P1）、
Communication 生成质量、生产部署、微服务 / Redis / Celery / LangGraph。
