# 阶段 4 实施计划：Insight → Action → Communication → Human Review

- 日期：2026-11-30
- 基线：`main` @ `6a1de1c`
- 状态：**计划，待批准。未开始实现。**
- 依据：`docs/STAGE_4_5_AUDIT_REPORT.md`、`docs/CURRENT_IMPLEMENTATION_STATUS.md`、`docs/DATA_MODEL_DESIGN.md`、`docs/API_DESIGN.md`、`docs/INQUIRY_WORKSPACE_SPEC.md` G 节
- 约束：不删除现有可运行代码；不引入 Redis/Celery/LangGraph/微服务；不启用知乎 LIVE；不自动发送邮件；不擅自修改既有业务 Schema（如需变更单独提方案）

## 0. 阶段 4 现状

| 能力 | 状态 |
|---|---|
| Evidence → Insight 溯源 | `VERIFIED`（已完成） |
| Communication 生成 / 不可变版本 / 恢复 / 确认撤销 | `VERIFIED`（已完成） |
| Human Review（字段编辑、候选决策、回复确认） | `VERIFIED`（已完成） |
| **Action 数据模型与执行状态** | `NOT_STARTED` |
| **Insight → Action lineage** | `NOT_STARTED` |
| Action 前端面板 | `DEMO_ONLY`（localStorage 勾选） |

结论：阶段 4 的断点集中在 **Action**。本计划的主体是把 Action 补齐并接入现有 Evidence/Insight/Communication 链路。

## 1. 目标与非目标

目标：让「Evidence → Insight → Action」可追溯，Action 有真实数据模型、状态机、人工确认与审计，前端面板由 API 驱动。

非目标：自动发送、自动执行 Action、跨询盘趋势（列 P1/D6）、Communication 生成质量调优（可选增强）、前端技术栈迁移。

## 2. 任务分解与依赖

```
D2 Insight→Action lineage ──> D3 Action 模型与 API ──> D4 Action 前端
                                              └──> D5 审计查询 API（可选，阶段5 E5）
D6 跨询盘产品缺口视图（P1，独立）
```

### D2 — Insight → Action lineage（P0）

**范围**：Action 必须关联至少一个本询盘 Insight；读取 Action 时返回其证据链。

**复用而非重造**：直接复用 `GET /insights/{id}/provenance` 的溯源结构，不新建并行机制。

**文件**：`backend/app/domains/action/*`（新）、`backend/app/application/action_service.py`（新）、`backend/app/api/actions.py`（新）。

**数据库影响**：无（D2 只是契约约束，表在 D3 建）。

**API 影响**：`GET /actions/{id}` 返回 `insight_ids` 与 `provenance`（或按需内联）。

**测试**：无 Insight 的 Action 创建被拒；跨询盘 Insight 引用被拒；被 Action 引用的 Insight 删除被拒或标注。

**验收**：每个 Action 可追溯到 ≥1 个本询盘 Insight；证据链可展开到 `provider_mode`/`is_demo`/快照哈希。

### D3 — Action 数据模型与 API（P0）

**范围**：新建 `business_actions` 表与模型。基线字段对齐 `docs/DATA_MODEL_DESIGN.md:49`：
`id, inquiry_id, insight_id, title, rationale, status, priority, owner_id, origin, confirmed_at, revision`；
另需补一列 `action_object`（G.3 的「向客户询问 / 内部核实 / 暂缓」），这是对基线 Schema 的**唯一扩展**，需单独记录偏差。

**状态机（以 `docs/INQUIRY_WORKSPACE_SPEC.md` G.5 为准）**：
`PENDING`（待确认）→ `CONFIRMED`（已确认）/ `DISMISSED`（不采用）→ `NEEDS_REVIEW`（待复核）。
「已确认」不表示已执行（G.5），因此**不设「已完成」状态**。
`origin ∈ {AI, HUMAN}`；行动对象 `action_object ∈ {CUSTOMER_INQUIRY, INTERNAL_VERIFY, DEFER}`（G.3）。
状态集合需表级 CheckConstraint；若 `docs/DATA_MODEL_DESIGN.md:49` 与该节冲突，以 Spec 为准并记录偏差。

**迁移**：`20261201_0011_create_business_actions.py`，`0010 → 0011`，additive，无回填。

**API**：
```
GET  /inquiries/{id}/actions
POST /inquiries/{id}/actions            # 生成/创建建议行动
PATCH /actions/{id}                     # 确认、完成、撤销确认、Dismiss（需 If-Match）
```
写操作写入 `audit_logs`，`actor_id` 沿用现有 `LOCAL_ACTOR`/`AI_ACTOR`，`actor_type` 区分 HUMAN/AI。

**数据库影响**：新增 1 张表 + `(inquiry_id, status)`、`(inquiry_id, priority)` 索引。

**测试**：创建/确认/不采用/待复核各写一条审计；`If-Match` 缺失返回 428、过期返回 409；非法状态迁移被拒；AI 重跑不覆盖 `origin=HUMAN` 的 Action；跨询盘 Insight 拒绝；内部事项（`INTERNAL_VERIFY`）不得进入 Communication 草稿上下文。

**验收**：Action 全生命周期可追溯；并发冲突可见且可恢复；人工确认值不被 AI 覆盖。

### D4 — Action 前端面板（P1）

**范围**：用真实 API 替换 `prototype/src/App.jsx` 的 `Actions` 面板中的 `localStorage` 勾选（`tp_action_delivery` / `tp_action_logo`）。

**文件**：`prototype/src/api/actions.js`（新）、`prototype/src/useActions.js`（新）、`prototype/src/App.jsx`（替换 `Actions` 内勾选为真实项）。

**数据库/API 影响**：无（消费 D3）。

**测试**：`prototype/tests/actions-panel.test.jsx`（新）——断言加载调用 `/actions`、确认后刷新保留、409 有可恢复提示。

**验收**：面板不再依赖 `localStorage`；空/加载/错误态存在；不新增页面或组件库。

### D5 — 审计查询用户端 API（P2，可并入阶段 5 E5）

**范围**：`GET /inquiries/{id}/audit`（只读、keyset 分页），返回 `actor_id`、`actor_type`、`action`、`before_json`、`after_json`、`request_id`、`created_at`。

**约束**：不得返回凭证或原始询盘正文；敏感字段脱敏。

**验收**：仅本询盘审计可见；分页稳定；无敏感泄漏（有测试断言）。

### D6 — 跨询盘产品缺口视图（P1，独立）

**范围**：按 `products` 聚合多个询盘的未满足需求（MISMATCH/UNKNOWN 维度），只读。

**依赖**：阶段 2 产品模型（已存在）。

**验收**：只读聚合，不引入写路径；空结果有明确文案；不把单询盘结论冒充跨询盘趋势。

## 3. 明确不做

知乎 LIVE、自动发信、Action 自动执行、Redis/Celery/LangGraph、微服务、大规模重构、删除现有代码、修改既有业务 Schema（除非单独提方案并批准）。

## 4. 验证清单

| # | 检查 |
|---|---|
| 1 | 迁移 `0001 → 0011` 升级/降级干净 |
| 2 | `REQUIRE_TEST_DB=1 pytest` 在已迁移库上 **0 skipped**，新增用例全绿 |
| 3 | Action 的每个状态迁移（待确认/已确认/不采用/待复核）都有测试与审计行 |
| 4 | 无 Insight 的 Action 无法创建；跨询盘引用被拒 |
| 5 | `If-Match` 缺失 428 / 过期 409，前端可恢复 |
| 6 | 原型 Action 面板测试通过；`npm run build` 成功 |
| 7 | 既有 240 个后端用例不回归；原型 34/9/4 不回归 |
| 8 | 无 DEMO 冒充 LIVE；无自动发送端点 |

## 5. 审批请求

1. 批准 D2 → D3 → D4 顺序与 D5/D6 的优先级。
2. 确认 Action 状态机枚举（以 Spec G 节为准）。
3. 确认是否将 D5 提前到本阶段（否则归入阶段 5）。
4. 确认迁移编号 `0011` 与新增 `actions` router 不与其它并行工作冲突。
