# Exporbit — Next Sprint Plan

- Date: 2026-11-30
- Basis: `docs/STAGE_4_5_AUDIT_REPORT.md`（commit `6a1de1c` 的代码级审计与实测）
- Status: **proposal awaiting approval. No implementation has started.**
- Baseline verification: 迁移 `0001 → 0010`，`REQUIRE_TEST_DB=1 pytest` = **240 passed / 0 skipped**；原型 `build` + `test:extractions` 9 + `test:ui` 34 + `test:sites` 4 全部通过。

## 0. Sprint Framing

### Goal

收口阶段 4 的断点（Action 缺失），并启动阶段 5 的前置决策（认证/租户）。不重做已完成且已实测的阶段 1–3。

### Non-goals

知乎 LIVE、自动发信、Redis/Celery/LangGraph、微服务、大规模重构、删除现有代码、前端技术栈迁移（除非选择 E6 迁移路线）。

### Sequencing

```
D2 ──> D3 ──> D4
        └──> D5（可并入阶段5 E5）
D6（独立，P1）
E1（BLOCKED，决策）──> E2 ──> E3 / E4
E6、E7（独立）
```

### Capacity split（建议）

约 70% 阶段 4（D2–D4），约 15% 阶段 5 前置（E1 决策 + E7 清单），约 15% 收尾与验证。

## 1. 现状摘要（实测）

| 阶段 | 状态 |
|---|---|
| 1 Inquiry Foundation | `VERIFIED` |
| 2 Product & Customer Intelligence | `PARTIAL`（缺跨询盘视图、多产品匹配、同名候选） |
| 3 Knowledge & Evidence | `VERIFIED` |
| 4 Insight/Action/Communication | `PARTIAL`（Action `NOT_STARTED`） |
| 5 Hardening | `NOT_STARTED`（无认证/租户、无全栈部署、无备份恢复） |

## 2. Workstream — 阶段 4 收口

详见 `docs/STAGE_4_IMPLEMENTATION_PLAN.md`。摘要：

| 任务 | 优先级 | 状态 | 依赖 | 验收要点 |
|---|---|---|---|---|
| D2 Insight→Action lineage | P0 | `NOT_STARTED` | — | Action 必属 ≥1 个本询盘 Insight；跨询盘引用被拒 |
| D3 Action 模型 + API | P0 | `NOT_STARTED` | D2 | 迁移 `0011`；状态 待确认/已确认/不采用/待复核；`If-Match`/审计；人工值不被 AI 覆盖 |
| D4 Action 前端 | P1 | `DEMO_ONLY` | D3 | 替换 localStorage 勾选；组件测试；空/错/加载态 |
| D5 审计查询 API | P2 | `NOT_STARTED` | E1 | 只读、分页、限本询盘、无敏感泄漏 |
| D6 跨询盘产品缺口视图 | P1 | `NOT_STARTED` | 阶段2已有模型 | 只读聚合；不冒充趋势 |

## 3. Workstream — 阶段 5 启动

详见 `docs/STAGE_5_HARDENING_PLAN.md`。摘要：

| 任务 | 优先级 | 状态 | 依赖 | 验收要点 |
|---|---|---|---|---|
| E1 认证/租户决策记录 | P0 | `BLOCKED` | 负责人 + 合规 | 文档含方案、推荐、迁移路径 |
| E2 部署编排 | P0 | `NOT_STARTED` | E1 | 全栈可启动；非 root；机密不入仓 |
| E3 备份与恢复演练 | P1 | `NOT_STARTED` | E2 | 有可复核演练记录 |
| E4 日志脱敏 + 监控 | P1 | `NOT_STARTED` | E2 | 无敏感泄漏断言；Provider 离线可观测 |
| E5 审计查询 API | P1 | `NOT_STARTED` | E1 | 同 D5 |
| E6 前端工程化 | P2 | `PARTIAL` | — | 迁移或下调文档声明，二者必居其一 |
| E7 DEMO 清单与能力声明 | P1 | `NOT_STARTED` | — | 每个 DEMO 面有位置与转 LIVE 条件 |

## 4. 明确不做

知乎 LIVE；自动发信；Redis/Celery/LangGraph；Kubernetes/微服务；删除现有可运行代码；大规模重构；未批准的 Schema 变更。

## 5. 验收汇总

| # | 检查 |
|---|---|
| 1 | `REQUIRE_TEST_DB=1 pytest` 在已迁移库上 0 skipped，新增用例全绿 |
| 2 | Action 全生命周期可追溯、有审计、并发冲突可恢复 |
| 3 | 既有 240 后端用例与原型 34/9/4 不回归 |
| 4 | E1 决策文档获批，`actor_id` 来源明确 |
| 5 | DEMO 清单覆盖全部 DEMO 面，无标签误删 |
| 6 | 无密钥入库；日志/审计无敏感泄漏 |

## 6. 风险

| 风险 | 缓解 |
|---|---|
| Action 状态机与 Spec G 节理解偏差 | 实施前以 Spec 为准逐条对齐；偏差写入文档 |
| E1 决策迟迟未定，阻塞阶段 5 | 本 Sprint 先交付决策文档，不写代码 |
| D4 前端改动扩散成重设计 | 只替换 Actions 面板数据源，不新增页面 |
| 未批准的 Schema 扩展 | `action_object` 一列的扩展单独记录并审批 |
| 交付后仍有认证缺口 | 明确标注「不得暴露公网」，列入阶段 5 |

## 7. 审批请求

1. 批准 D2 → D3 → D4 顺序与 D5/D6 优先级。
2. 批准 E1 先行的决策工作，并指定负责人。
3. 确认 Action 状态机枚举（Spec G.5）。
4. 确认 `action_object` 列扩展。
5. 确认本 Sprint 不含阶段 5 的部署实施（仅决策与清单）。
