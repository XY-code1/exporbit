# Exporbit — 最新 main 代码级审计与阶段 4/5 规划报告

- 日期：2026-11-30
- 审计基线：`main` @ `6a1de1cc049330a3a779d9f52dc4a5d1dd5808df`（`Merge pull request #3 from XY-code1/feat/inquiry-foundation-a1-a2`）
- 审计方式：克隆仓库到本地，逐项阅读后端源码、迁移、API、测试与原型前端，并**实际运行**迁移与测试
- 口径：文档声明一律视为待验证声明；下表状态来自代码 + 迁移 + 测试 + 本次运行结果
- 状态标签：`IMPLEMENTED`（有可执行代码，无测试）/ `TESTED`（有可执行代码且测试断言该行为）/ `VERIFIED`（本次审计实际运行通过）/ `PARTIAL`（部分实现）/ `BLOCKED`（被外部依赖阻塞）/ `NOT_STARTED`（无实现）

## 0. 审计环境与运行证据

| 项目 | 命令 | 结果 |
|---|---|---|
| 迁移链 | `alembic upgrade head` | `0001 → 0010` 全部应用成功，head `20261130_0010` |
| 后端全量（严格） | `REQUIRE_TEST_DB=1 pytest` | **240 passed / 0 skipped**（PostgreSQL 16.2，已迁移） |
| 后端收集 | `pytest --collect-only` | 240 collected |
| 原型构建 | `npm run build` | 成功（含 Sites 打包） |
| 原型提取测试 | `npm run test:extractions` | 9 passed |
| 原型 UI 测试 | `npm run test:ui` | 34 passed |
| 原型 Sites 测试 | `npm run test:sites` | 4 passed |

审计环境说明：本机 Linux sandbox，PostgreSQL 16.2（pip 打包发行版），Python 3.10 venv（项目基线为 3.12；本次全部用例在 3.10 上同样通过，CI 使用 3.12）。因此 `VERIFIED` 表示「本次审计实测通过」，与 CI runner 结果可能仍有环境差异。

仓库规模：20 commits，0 个 open issue，0 个 open PR，4 个 closed PR，迁移 10 个，后端测试文件 33 个（223 个测试函数，参数化后 240 例）。

---

## 1. 当前架构与真实功能状态

### 1.1 架构现状

- 后端：FastAPI 模块化单体，7 个 router（inquiries / inquiry-files / evidence / products / customers / research / communications），统一 `/api/v1` 前缀，结构化错误响应，`AppError` + 422/503 处理器。
- 数据层：SQLAlchemy 2.x + Alembic，19 张表（迁移 0001–0010），JSONB 用于结构化提取、维度结果、审计 before/after。
- AI 提供方：`DeepSeekProvider`（结构化输出 + 重试/退避），通过 `LLMProvider` 协议注入；知识源走独立的 `KnowledgeProvider` 协议。
- 前端：**只有 `prototype/`**，纯 JSX + 手写 CSS（React 19 + Vite），无 TypeScript / Tailwind / shadcn。五个页签（业务概览 / 客户情报 / 产品匹配 / 知识研究 / 商务回复）全部接入真实 API（`VITE_API_BASE_URL`，默认 `http://localhost:8010/api/v1`）。
- 部署：`docker-compose.yml` **只定义了 postgres 一个服务**，无 backend / nginx / worker / 前端服务，无 Dockerfile。

### 1.2 后端模块真实状态

| 模块 | 状态 | 关键证据 |
|---|---|---|
| Inquiry 核心（CRUD / 详情 / Snapshot / 分页） | `VERIFIED` | `api/inquiries.py`；`test_inquiries` 5、`test_inquiry_pagination` 6 |
| 文件导入与解析（PDF/图片 OCR/EML） | `VERIFIED` | `providers/documents/*`；`test_documents_parsing` 14、`test_documents_ocr` 7、`test_inquiry_file_import_*` |
| DeepSeek 抽取（V2 schema、不可变记录、失败留存） | `VERIFIED` | `providers/deepseek.py`、`application/inquiry_extraction_service.py`；`test_provider_deepseek` 11、`test_inquiry_extraction_api` 13 |
| 人工编辑保护（origin 合并 + V2→扁平投影） | `VERIFIED` | `domains/extraction/projection.py`；`test_extraction_projection` 20、`test_inquiry_field_edit` 8 |
| 审计日志 | `VERIFIED` | 迁移 0008、`domains/audit/*`；`test_audit_log` 6 |
| 文件重解析 / 失败文件可见 | `VERIFIED` | `api/inquiry_files.py`；`test_file_reparse` 6 |
| 端到端链路 | `VERIFIED`（HTTP 级） | `test_end_to_end_flow` 3（真实 PG + 真实解析器，LLM 用确定性假实现；非浏览器驱动） |
| Evidence / Insight / Provenance | `VERIFIED` | `domains/evidence/*`；`test_evidence_api` 9、`test_evidence_provenance` 11、`test_evidence_writes` 7 |
| 产品档案与五维匹配 | `VERIFIED` | `domains/product/*`；`test_products_api` 9、`test_product_matching_dimensions` 8 |
| 客户情报与风险信号 | `VERIFIED` | `application/customer_service.py`；`test_customer_intelligence` 17 |
| 知识研究（问题 / 运行 / 候选 / 单源隔离） | `VERIFIED` | `application/research_service.py`、迁移 0010；`test_research_runs` 17 |
| 商务回复（版本 / 恢复 / 确认） | `VERIFIED` | `application/communication_service.py`、迁移 0007；`test_communications_api` 7 |
| Action（建议行动） | `NOT_STARTED` | 无 `business_actions` 表 / 模型 / API（见 §2） |
| 认证 / 租户隔离 | `NOT_STARTED` | 无任何 auth 中间件或依赖（见 §3 重点核查） |
| 审计查询用户端 API | `NOT_STARTED` | 路由表中无 audit 读取端点 |

---

## 2. 已完成 / 未完成清单

### 2.1 阶段 1（Inquiry Foundation）— 已完成并实测通过

A1 严格测试闸门、A2 人工编辑保护接入真实路径、A3 审计日志、A4 字段级编辑 + `If-Match`/409、A5 文件重试、A6 端到端测试，以及服务端 Snapshot、游标分页、前后端统一上传限制、Evidence/Insight 写入 —— 全部 `VERIFIED`。验收口径「创建→解析→修改→刷新后保留」在 HTTP 级成立；「失败可重试」在抽取与文件解析两条路径均成立。

### 2.2 阶段 2（Product & Customer Intelligence）— 主体完成

五维匹配（规格 / MOQ / OEM-ODM / 交付 / 认证，MATCH/MISMATCH/UNKNOWN，缺失不自动判 MATCH）、重新评估端点、人工维度保护、客户背景字段与来源状态、枚举式风险信号（无评分）均 `VERIFIED`。

未完成的缺口：

- **跨询盘产品资料缺口视图**：`NOT_STARTED`（全仓无跨询盘聚合查询）。
- **多产品需求匹配**：`PARTIAL`——`evaluate_dimensions` 只取 `extraction["products"][0]`，一条询盘里的多个产品需求只按第一个匹配。
- **同名主体候选（规格 E.8）**：`NOT_STARTED`——`customer_profiles.entity_candidates` 字段存在，但全仓无任何代码写入，恒为 `[]`；`selected_candidate` 只能从空列表选择，逻辑不可达。

### 2.3 阶段 3（Knowledge & Evidence）— 已完成

业务问题、研究运行（SUCCESS/PARTIAL_SUCCESS/FAILED + 逐 Provider 结果）、discovery candidate 人工晨升闸门、单源失败隔离、DEMO 机器标记贯穿（表级约束 `is_demo = (provider_mode = 'DEMO')`）均 `VERIFIED`。

限制（与文档一致）：只有 `zhihu_demo` 一个可执行源；研究为**同步**执行；`actor_id` 固定。

### 2.4 阶段 4（Insight, Action & Communication）— 部分完成

- Evidence → Insight 溯源：`VERIFIED`（`insight_evidence` + `GET /insights/{id}/provenance`）。
- Communication：`VERIFIED`（不可变版本、恢复即新版本、`confirm`/`revoke` 带 `If-Match`、生成只消费真实提取/证据/洞察、Provider 失败不产生伪版本）。
- Human Review：`VERIFIED`（字段编辑、候选决策、回复确认）。
- 禁止自动发送：`VERIFIED`（无发送端点）。
- **Action：`NOT_STARTED`**——`docs/DATA_MODEL_DESIGN.md:49` 定义了 `business_actions` 表、`docs/API_DESIGN.md:66-67` 定义了 `/actions` 端点，但**无迁移、无模型、无 API**；原型右侧「下一步」面板是 `localStorage` 勾选（`useStored`），属 `DEMO_ONLY`。因此阶段 4 的 Evidence→Insight→**Action** lineage 断裂。

### 2.5 阶段 5（Hardening & Demo Release）— 未开始

- Docker Compose：仅有 postgres，无应用/前端/反代服务。
- 备份恢复演练：无任何脚本或记录。
- 日志脱敏 / 监控：仅模块级 `logging.getLogger`，无脱敏、无指标、无健康检查（除 `/health` 连通性）。
- 认证 / 租户隔离：无。
- CI：工作流已定义且口径正确，但文档自述**尚未在 GitHub runner 上实际跑过**；本次审计无法访问 Actions 运行记录，故 CI 标记为 `IMPLEMENTED`（未实测）。

---

## 3. 代码与文档不一致

| # | 声明 / 位置 | 实际 | 处理建议 |
|---|---|---|---|
| 1 | README「阶段 2 进行中 / 阶段 3 正在推进」 | 阶段 3 已完工（迁移 0010，240 测试） | 更新 README 状态段 |
| 2 | `NEXT_SPRINT_PLAN.md` 标「proposal awaiting approval」，验收写 100 passed | A1–A6 均已 CLOSED，测试基线 240 | 重写为阶段 4/5 计划 |
| 3 | `API_DESIGN.md` 用 `/inquiries/{id}/questions`、`/research-runs/{id}/results` | 实现为 `/inquiries/{id}/business-questions`、`/inquiries/{id}/research-runs` | 修正 API_DESIGN 或加别名说明 |
| 4 | `API_DESIGN.md` §7 示例 `"confirmation": "HUMAN_EDITED"` | 实际枚举为 `PENDING/CONFIRMED/REJECTED` | 修正示例 |
| 5 | README 技术栈「React + TypeScript + Tailwind + shadcn/ui — Selected」 | 前端是 JSX + 手写 CSS，无 TS/Tailwind/shadcn | 标注为 aspirational，或列入后续迁移 |
| 6 | `CURRENT_IMPLEMENTATION_STATUS.md` 审计基线 `2c8aaa5`，且工作树不干净 | 现已推进到 `6a1de1c`，工作树干净 | 刷新审计基线 |
| 7 | `DATA_MODEL_DESIGN.md:49` 定义 `business_actions` | 表不存在 | 阶段 4 计划落地 |
| 8 | `STAGE_0_GATE_REPORT.md:77` 仍写 100 passed | 已在 §8 附注修正为 162/240 | 历史文档，保留但已在状态文档说明 |

未发现任何「DEMO 冒充 LIVE」的情况；所有 DEMO 界面与数据均带机器字段与 UI 标识。

---

## 4. 风险与技术债务

1. **无认证与租户隔离（最高风险）**：所有 API 对任何能访问端口的人完全开放，`actor_id` 恒为 `local-user`。当前只适合本地/演示，绝不能暴露到公网。阶段 5 必须优先处理。
2. **Action 链路缺失**：产品定义了数据模型与 API 契约但未实现，阶段 4 的核心卖点「Evidence→Insight→Action」目前断在 Action。
3. **前端不是生产架构**：`prototype/` 无类型、无组件库、无测试覆盖到的真实后端联调（组件测试 mock 了 fetch）。README 宣称的技术栈与实际不符。
4. **外部客户调查未接 Provider**：`investigate` 只消费本系统抽取结果，无企查查/邓白氏等 connector；`business_description` / `company_size` / `years_active` 恒为 `INSUFFICIENT_DATA`（如实反映，但能力有限）。
5. **研究同步执行**：接入慢速外部源后会阻塞请求，需改异步（引入队列需先立决策记录）。
6. **CI 未被 runner 验证**：工作流逻辑正确，但首次真实运行未确认。
7. **多产品需求只匹配第一个**：一条询盘多个产品时匹配结果不完整。
8. **同名主体候选逻辑不可达**：`entity_candidates` 无写入方，相关 UI/服务端逻辑为死代码。
9. **测试环境依赖**：DB 相关覆盖率依赖严格模式；宽松模式会静默跳过（已有告警横幅缓解）。

---

## 5. 阶段 4、5 任务依赖关系

```
阶段4:
  D1 Evidence→Insight lineage（已完成）
  D2 Insight→Action lineage（依赖 A2/A3 的 origin/audit 模式）
  D3 Action 数据模型 + API + 执行状态（依赖 D2）
  D4 Action 前端面板（依赖 D3；替换 localStorage 勾选）
  D5 Communication 生成质量 / 模板（可选增强，依赖 D1）
  D6 跨询盘产品缺口视图（P1，依赖阶段2产品模型，已有）

阶段5（部分可与阶段4并行）:
  E1 认证与租户隔离（前置：需求决策——用户体系/租户模型未定）
  E2 部署编排（Dockerfile + compose 全栈）（依赖 E1 的机密管理）
  E3 备份与恢复演练（依赖 E2）
  E4 日志脱敏 + 监控告警（依赖 E2）
  E5 审计查询用户端 API（依赖 E1；阶段4 D3 也依赖 audit 表，已存在）
  E6 前端工程化（TS/Tailwind/生产构建）（独立，可并行）
  E7 DEMO 数据清单与能力声明（独立，可并行）
```

关键路径：**D2 → D3 → D4**（阶段 4 收口）与 **E1 → E2 → E3**（阶段 5 生产化）。E1 被「生产认证与 tenant 模型未决策」阻塞，需先做决策记录。

---

## 6. 下一轮 Sprint 优先级与验收标准

建议下一个 Sprint 聚焦阶段 4 收口（D2–D4），并把 E1 的决策记录作为并行小任务。

优先级建议：

1. **P0 — D3 Action 数据模型与 API**：新建迁移 `0011_create_business_actions`，模型字段严格对齐 `DATA_MODEL_DESIGN.md:49`（id, inquiry_id, insight_id, title, rationale, status, priority, owner_id, origin, confirmed_at, revision），落地 `GET/POST /inquiries/{id}/actions` 与 `PATCH /actions/{id}`，动作写入 `audit_logs`，人工确认/完成/撤销确认需 `If-Match`。
   - 验收：每个 Action 可追溯到 ≥1 个本询盘 Insight；跨询盘引用返回 409/400；状态机只有合法迁移；人工确认后 AI 重跑不覆盖；操作产生审计行。
2. **P0 — D2 Insight→Action lineage**：Action 通过 `insight_id` 关联，`GET /actions/{id}` 返回其证据链（复用 `/insights/{id}/provenance`）。
   - 验收：无证据链的 Action 无法创建；删除被 Action 引用的 Insight 被拒绝或级联标注。
3. **P1 — D4 Action 前端**：用真实 API 替换 `localStorage` 勾选，保留「下一步」面板形态。
   - 验收：组件测试断言调用 `/actions`；确认状态刷新后保留。
4. **P1 — E1 决策记录**：产出 `docs/AUTH_TENANT_DECISION.md`，明确用户体系、tenant 模型、会话/密钥管理、审计 `actor_id` 来源。
   - 验收：文档给出可选方案与推荐，含迁移路径；未批准前不写代码。
5. **P2 — E5 审计查询 API**：`GET /inquiries/{id}/audit`（只读、分页），供 Human Review 追溯。
   - 验收：返回 before/after 与 actor；敏感字段不泄漏。
6. **P2 — D6 跨询盘产品缺口视图**：按 `products` 聚合多询盘未满足需求。
   - 验收：只读聚合，不引入写路径。

明确不做（保持现有约束）：知乎 LIVE、自动发信、Redis/Celery/LangGraph、微服务、大规模重构、删除现有可运行代码。

---

## 7. 知乎状态核查

维持 **NO-GO（LIVE）**，代码层面一致且可验证：

| 控制点 | 位置 | 状态 |
|---|---|---|
| `zhihu_live` 种子为 `PLANNED` / `enabled=False` | `providers/knowledge/fixtures.py:122-128` | `VERIFIED` |
| 采集白名单只含 `zhihu_demo` | `api/evidence.py:35-37` | `VERIFIED` |
| `RESEARCH_PROVIDERS` 只含 `zhihu_demo` | `application/research_service.py:50-52` | `VERIFIED` |
| 非适配器 Provider 返回 409 `PROVIDER_NOT_AVAILABLE` | `api/evidence.py:138-145` | `VERIFIED` |
| `is_demo = (provider_mode = 'DEMO')` 表级约束 | `domains/evidence/models.py:45` | `VERIFIED` |
| UI 明示 DEMO 非实时 | `prototype/src/Knowledge.jsx` | `VERIFIED` |

官方 S3 资料：**未进入仓库**。全仓检索无 API 文档、schema、配额表或真实凭证；`.env.example` 的 `ZHIHU_PROVIDER_API_KEY=` 为空占位。`docs/ZHIHU_S3_POC_PLAN.md` 九项技术判定维持 `BLOCKED`。本次审计未编造任何接口或响应 Schema，未发起任何网络请求。

---

## 8. 附：重点核查 10 项结论

| # | 核查项 | 结论 | 证据 |
|---|---|---|---|
| 1 | Snapshot 是否完整支持多个产品 | **否** | `InquirySnapshot` 无产品字段；`evaluate_dimensions` 只取 `products[0]` |
| 2 | actor_id 是否仍为固定本地用户 | **是** | `domains/audit/repository.py:15` `LOCAL_ACTOR = "local-user"` |
| 3 | 是否存在完整认证与租户隔离 | **否** | `main.py` 仅 CORS 中间件；无 auth 依赖 |
| 4 | 审计查询是否有用户端 API | **否** | 路由表无 audit 读取端点 |
| 5 | Research 是否同步执行 | **是** | `research_service.run_research` 顺序 `await adapter.fetch`，无队列 |
| 6 | 产品情报是否支持跨询盘分析 | **否** | 无跨询盘聚合查询 |
| 7 | 外部客户调查是否真正连接 Provider | **否** | `investigate` 仅派生自本地抽取 |
| 8 | Communication 是否完成版本管理和人工确认 | **是** | 迁移 0007 + `communication_versions` + confirm/revoke |
| 9 | Action 是否有真实数据模型和执行状态 | **否** | 无 `business_actions` 表/模型/API |
| 10 | 是否有完整部署与备份恢复验证 | **否** | compose 仅 postgres；无 Dockerfile/备份脚本 |

---

## 9. 结论

阶段 1–3 的交付是**真实、可运行、可测试**的，且本次审计在真实 PostgreSQL 上复现了 240 passed / 0 skipped。阶段 4 完成了一半（Communication 与 Human Review 就绪，Action 未开始），阶段 5 基本未开始，且**认证/租户隔离缺失**是阻碍演示发布的首要风险。

按任务要求，本次审计到此停止，不启动下一轮功能开发；等待确认后再进行阶段 4/5 实施。
