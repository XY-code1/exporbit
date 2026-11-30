# 阶段 5 计划：Hardening & Demo Release

- 日期：2026-11-30
- 基线：`main` @ `6a1de1c`
- 状态：**计划，待批准。未开始实现。**
- 依据：`docs/STAGE_4_5_AUDIT_REPORT.md`、`docs/CURRENT_IMPLEMENTATION_STATUS.md`、`docs/DEVELOPMENT_ROADMAP.md` 阶段 5、`docs/INQUIRY_WORKSPACE_SPEC.md` 第 4 节
- 约束：不引入 Redis/Celery/LangGraph/Kubernetes；不启用知乎 LIVE；不删除现有可运行代码；认证/租户模型必须先有决策记录

## 0. 阶段 5 现状（实测）

| 项目 | 状态 | 证据 |
|---|---|---|
| Docker Compose | 仅 postgres 服务 | `docker-compose.yml` |
| Dockerfile | 不存在 | 全仓检索无 |
| 认证 / 租户隔离 | 无 | `main.py` 仅 CORS 中间件；无 auth 依赖 |
| `actor_id` | 固定 `local-user` | `domains/audit/repository.py:15` |
| 备份 / 恢复演练 | 无 | 无脚本、无记录 |
| 日志脱敏 / 监控 | 无 | 仅模块级 logger；`/health` 仅 DB ping |
| 审计查询用户端 API | 无 | 路由表无 |
| CI | 已定义，未被 runner 实测 | `.github/workflows/ci.yml` |
| 前端工程化 | JSX 原型 | `prototype/` 无 TS/Tailwind/生产构建链路 |

首要风险：**没有认证与租户隔离，当前状态不得暴露到公网。**

## 1. 目标与非目标

目标：在阶段 4 收口后，交付一个可演示、可备份、可监控、有基本身份边界的版本，并完成 DEMO 数据清单与能力声明。

非目标：Kubernetes、微服务、多区域、完整 CRM/ERP、邮箱集成、自动发信、生产级权限体系（本期只做单租户/演示级身份边界）。

## 2. 任务分解与依赖

```
E1 认证与租户决策（BLOCKED，需先决策）
   └─> E2 部署编排（Dockerfile + 全栈 compose + 机密管理）
          ├─> E3 备份与恢复演练
          └─> E4 日志脱敏 + 监控告警
E5 审计查询用户端 API（依赖 E1；阶段4 D5 可并入）
E6 前端工程化（独立，可并行）
E7 DEMO 数据清单与能力声明（独立，可并行）
```

### E1 — 认证与租户模型决策（P0，前置）

**范围**：先出决策文档，不写代码。产出 `docs/AUTH_TENANT_DECISION.md`，回答：

- 用户体系：单用户演示 / 多用户 / 团队；身份来源（本地账号、OAuth、企业 SSO）。
- 租户模型：单租户还是多租户；`tenant_id` 是否进每张表；还是先用 `owner_id` 做软隔离。
- 会话与密钥：会话存储、过期、撤销；`DEEPSEEK_API_KEY`、`ZHIHU_*`、数据库口令的服务端管理。
- `actor_id` 来源：从会话解析，替换 `LOCAL_ACTOR` 常量；`actor_type` 语义不变。
- 迁移路径：从「无认证」到「有认证」如何灰度，如何保证演示不断档。

**状态**：`BLOCKED`（决策未做）。需项目负责人 + 可能的法律/合规参与。

**验收**：文档给出候选方案、推荐项、风险与迁移步骤；经确认后另立实施任务。

### E2 — 部署编排（P0，依赖 E1）

**范围**：补齐可演示部署。

- 新增 `backend/Dockerfile`（多阶段，非 root 运行，`uvicorn` 启动）。
- 扩展 `docker-compose.yml`：`backend`、`prototype`（或静态托管）、`postgres`，端口与依赖健康检查。
- 机密只经 env / secrets 注入，`.env` 不入库；`.env.example` 保持占位。
- 迁移在启动时或_entrypoint_ 中执行，并打印 head。

**数据库影响**：无。

**测试/验收**：`docker compose up` 能起全栈；`/health` 返回 connected；前端能连上后端；无密钥入库（有检查）；容器以非 root 运行。

**说明**：本任务是否需要 Docker 由批准决定；若环境不具备 Docker，可先交付「进程级启动脚本 + 静态前端构建」，但需在文档中如实标注未验证 Docker 路径。

### E3 — 备份与恢复演练（P1，依赖 E2）

**范围**：`scripts/backup.sh` 与 `scripts/restore.sh`（或等价文档化流程），覆盖 PostgreSQL 逻辑备份与对象存储中的原始文件。

**验收**：在一次性库上完成一次「备份 → 删除 → 恢复 → 校验行数与关键表」的演练并记录结果；恢复 RTO/RPO 写明；备份文件不含明文口令。

### E4 — 日志脱敏与监控告警（P1，依赖 E2）

**范围**：统一日志格式；确保审计与日志不写入询盘原文、证据快照正文、密钥；`/health` 之外增加就绪/存活指标；错误率与 Provider 不可用有可观测信号。

**验收**：有测试或检查断言日志/审计不泄漏敏感字段；演示环境可看到基本指标；Provider 离线有告警或明确状态。

### E5 — 审计查询用户端 API（P1，依赖 E1）

**范围**：`GET /inquiries/{id}/audit`（只读、keyset 分页），返回 `actor_id`、`actor_type`、`action`、`before_json`、`after_json`、`request_id`、`created_at`。

**验收**：仅本询盘审计可见；分页稳定；无敏感泄漏（有测试断言）；与阶段 4 的 Human Review 面板衔接。

### E6 — 前端工程化（P2，独立）

**范围**：把 `prototype/` 迁移到 README 宣称的 React + TypeScript + Tailwind + shadcn/ui，或**下调 README 的技术栈声明**使其与现状一致。

**验收**：二选一——要么完成迁移并通过既有 34/9/4 测试；要么文档如实标注「原型栈」，去掉 aspirational 描述。不允许文档与代码继续不一致。

### E7 — DEMO 数据清单与能力声明（P1，独立）

**范围**：产出 `docs/DEMO_TRANSITION_MAP.md`（或在现有文档中新增一节），逐项列出 Product Matching / Knowledge / Communication / Action 面板中哪些是 API 驱动、哪些是 DEMO，精确到 `file:line`，并写明每个 DEMO 标签可以移除的条件。

**验收**：每个 DEMO 面都有代码位置与「转 LIVE 条件」；本阶段不移除任何 DEMO 标识。

## 3. 明确不做

Kubernetes、微服务、Redis/Celery、LangGraph、多区域部署、自动发信、完整 CRM/ERP、知乎 LIVE。

## 4. 验证清单

| # | 检查 |
|---|---|
| 1 | E1 决策文档已批准，`actor_id` 来源明确 |
| 2 | 全栈可启动；`/health` connected；前端连通 |
| 3 | 备份→恢复演练有可复核记录 |
| 4 | 日志/审计无敏感字段泄漏（有断言） |
| 5 | 审计查询 API 只读、分页、限本询盘 |
| 6 | 前端栈与 README 声明一致（迁移或下调声明） |
| 7 | DEMO 清单覆盖全部 DEMO 面，标签未误删 |
| 8 | `REQUIRE_TEST_DB=1 pytest` 0 skipped；原型 34/9/4 不回归 |

## 5. 审批请求

1. 批准 E1 先行的顺序，并指定决策文档负责人。
2. 确认本期认证目标（演示级单用户边界 vs 多用户/多租户）。
3. 确认 E2 的部署形态（Docker 全栈 vs 进程级启动 + 静态前端）。
4. 确认 E6 走「迁移」还是「下调文档声明」。
