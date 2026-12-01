# Exporbit — Next Sprint Plan

- Date: 2026-11-30（2026-12-01 按用户确认调整顺序）
- Basis: `docs/STAGE_4_5_AUDIT_REPORT.md`、`docs/CURRENT_IMPLEMENTATION_STATUS.md`
- Status: **已批准顺序。D6 已合并（PR #6）；Action D2/D3 见 PR #7。**
- Baseline verification: 迁移 `0001 → 0010`，`REQUIRE_TEST_DB=1 pytest` = **246 passed / 0 skipped**（D6 后）；原型 `build` + `test:extractions` 9 + `test:ui` 34 + `test:sites` 4 通过。

## 0. 已确认的顺序

用户 2026-12-01 确认：

```
1) 阶段 2 收尾 —— 跨询盘产品情报（D6）        ✅ 已合并（PR #6）
2) 阶段 4 —— Action 闭环（D2 → D3 → D4）
   ∥  E1 认证/租户决策记录（并行，不写代码）
```

不做：知乎 LIVE、自动发信、Redis/Celery/LangGraph、微服务、大规模重构、删除现有代码。

## 1. 现状摘要（实测）

| 阶段 | 状态 |
|---|---|
| 1 Inquiry Foundation | `VERIFIED` |
| 2 Product & Customer Intelligence | `PARTIAL`（跨询盘视图已合并；多产品匹配、同名候选未做） |
| 3 Knowledge & Evidence | `VERIFIED` |
| 4 Insight/Action/Communication | `PARTIAL`（Action D2/D3 已提交 PR #7；D4 前端未做） |
| 5 Hardening | `NOT_STARTED`（无认证/租户、无全栈部署、无备份恢复） |

## 2. 任务状态

### 阶段 2 收尾

| 任务 | 状态 | 说明 |
|---|---|---|
| D6 跨询盘产品情报 | `TESTED`（待业务验收） | 只读聚合，无迁移；见下 |
| 多产品需求匹配 | `NOT_STARTED` | `evaluate_dimensions` 只比较 `products[0]` |
| 同名主体候选（Spec E.8） | `NOT_STARTED` | `entity_candidates` 无写入方 |

**D6 交付内容**（`GET /api/v1/product-intelligence/...`）：
- `/summary`：每个产品的询盘数、MATCH/MISMATCH/UNKNOWN 分布、确认状态分布、主选数、逐维度缺口（match/mismatch/unknown）、`focus_dimensions`（按缺口排序，指出要补 MOQ/认证/交付能力）。
- `/demand-themes`：跨询盘反复出现的规格项、认证要求、定制要求、目标市场；只统计 `CONFIRMED`/`INFERRED`，扫描**全部** `products[]`（不受 `products[0]` 限制）。

### 阶段 3 扩展 —— 知乎 LIVE（S3 黑客松）

| 任务 | 状态 | 说明 |
|---|---|---|
| 知乎 LIVE 接入（`zhihu_live` + `global_search`） | `TESTED` | 官方开放平台；需 `ZHIHU_ACCESS_SECRET`，见 `docs/ZHIHU_LIVE_DECISION_S3.md` |
| 直答 / 热榜 / 问题发现 | `NOT_STARTED` | 已在注册表登记为 PLANNED |

### 阶段 4 Action 闭环

详见 `docs/STAGE_4_IMPLEMENTATION_PLAN.md`。

| 任务 | 状态 | 依赖 | 验收要点 |
|---|---|---|---|
| D2 Insight→Action lineage | `TESTED` | — | Action 必属 ≥1 个本询盘 Insight；跨询盘引用被拒（`INSIGHT_INQUIRY_MISMATCH`） |
| D3 Action 模型 + API | `TESTED` | D2 | 迁移 `0011`；状态机 + `If-Match`/审计；确认时写 `owner_id` |
| D4 Action 前端 | `TESTED` | D3 | 面板接真实 `/actions` API，替换 localStorage；空/错/加载态 + 409 可恢复 |
| D5 审计查询 API | `NOT_STARTED` | E1 | 只读、分页、限本询盘、无敏感泄漏 |

### 阶段 5 启动

详见 `docs/STAGE_5_HARDENING_PLAN.md`。

| 任务 | 状态 |
|---|---|
| E1 认证/租户决策记录 | `PARTIAL`（方案见 `docs/AUTH_TENANT_DECISION.md`，待批准） |
| E2 部署编排 | `NOT_STARTED` |
| E3 备份与恢复演练 | `NOT_STARTED` |
| E4 日志脱敏 + 监控 | `NOT_STARTED` |
| E6 前端工程化 | `PARTIAL`（文档已下调声明） |
| E7 DEMO 清单与能力声明 | `NOT_STARTED` |

## 3. 验证清单

| # | 检查 |
|---|---|
| 1 | 每个任务在真实 PostgreSQL 上 0 skipped |
| 2 | 既有用例不回归（当前 246） |
| 3 | 原型 34/9/4 与 `build` 不回归 |
| 4 | 无 DEMO 冒充 LIVE；无自动发送端点 |
| 5 | 文档状态与代码一致（CI 已实测通过） |
