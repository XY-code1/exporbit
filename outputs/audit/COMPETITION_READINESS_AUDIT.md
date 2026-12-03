# Exporbit Competition Readiness Audit

审计日期：2026-12-02（Asia/Shanghai）  
审计基线：GitHub `origin/main` @ `6f3bb0a7358a50eaa2ff03027f2007af9a6e19e6`（PR #18 合并提交）  
仓库：`https://github.com/XY-code1/exporbit`  
审计性质：只读代码、文档、CI 与安全本地测试审计；未修改业务代码、数据库迁移、依赖或配置；未调用真实知乎 API。

## 1. 基线与保护措施

- 本地 `main` 位于 `2c8aaa5`，比 `origin/main` 落后 38 个提交。
- 用户工作区原有未跟踪内容：`_proxy_shot.png`、`exporbit-run/`、两张/个运行辅助文件及 `start.ps1` 等；本次未移动、覆盖或提交。
- 为避免污染用户工作区，使用 detached worktree 审计 `origin/main`。
- GitHub 最新 CI run `46844400661` 成功：后端 PostgreSQL 严格模式 **283 passed / 0 skipped**；前端 Vitest **51 passed**；Sites **4 passed**；Vite build 成功。
- 本地专项测试：`test_zhihu_live_provider.py` 与 `test_zhihu_hot_and_question.py` 得到 **13 passed / 4 skipped**；4 项需要 PostgreSQL 的 API 测试因本机审计 worktree 无可达测试库而明确标记为未在本地复现。CI 已在 PostgreSQL 严格模式覆盖。
- 当前电脑 `localhost:8010` 健康检查返回数据库已连接，但运行容器的 Provider 注册仍把 `zhihu_direct_answer` 标为 PLANNED，说明**本机运行实例落后于 GitHub main**，不能作为 PR #17/#18 的最终演示证据。

## 2. 当前真实开发阶段

Exporbit 已越过“静态原型/技术 POC”，处于：

> **可运行的模块化单体 MVP，核心数据链大部分真实，AI 决策闭环仍需人工拼接，比赛版尚未完成真实知乎端到端验收与演示收口。**

真实完成：询盘文本/文件导入、解析、DeepSeek 结构化抽取、人工字段保护、产品档案、五维匹配、客户档案、研究运行、候选晋升 Evidence、Insight、Business Action、回复版本、审计和 PostgreSQL 持久化。

尚不能声称完成：真实知乎账号端到端成功、自动 Research Planning、自动 Evidence Verification、观点冲突检测、自动 Business Insight/Action 生成、生产认证/租户隔离。

## 3. Git、工程和 PR 审计

### 3.1 结构

- 前端：`prototype/src/`，React 19 + JSX + 手写 CSS；已拆出页面、hooks 与 API client，但不是 README 早期设想的 TypeScript/Tailwind/shadcn。
- 后端：`backend/app/api` → `application` → `domains` → `providers` 的模块化单体。
- 数据库：Alembic `0001` 至 `0014`；Inquiry、Extraction、Evidence、Product、Communication、Audit、Customer、Research、Action 均有持久模型。
- 部署：仓库已有全栈 demo 部署相关提交和 `docs/DEPLOY.md`；生产认证、租户、备份恢复仍未完成。

### 3.2 已合并 PR 实际落点

| PR | 实际检查结论 |
|---|---|
| #1–#3 | 将 Inquiry、文件、抽取、产品/客户、研究等模块接到真实 API/DB；不是仅改 UI。 |
| #5 | 仅文档审计与计划。 |
| #6 | 跨询盘产品聚合 API；不等于单询盘多产品匹配已完整。 |
| #7–#8 | `business_actions` 模型/API/状态机及真实前端 Action Panel 已落地。 |
| #9 | 认证/租户仅决策记录；没有认证代码。 |
| #10 | 知乎站内/全网 Provider 代码与 mock HTTP 测试；真实账号调用证据不足。 |
| #11–#14 | demo 部署、并发/FK/依赖、onboarding、外部调用期间释放 DB 事务。 |
| #15 | 产品档案维护/CSV 导入及回复上下文接入。 |
| #16 | 意图首页，属于演示叙事优化。 |
| #17 | 多结果搜索、直答 Provider、候选社区信号；直答底层引用没有独立 Evidence。 |
| #18 | 热榜 API/UI 与社区提问草稿；测试以 MockTransport/Fake LLM 为主。 |

## 4. 前端审计

| 模块 | 后端连接 | 真实/模拟 | 主要结论 |
|---|---|---|---|
| Inquiry Workspace | 是 | 真实 API/PG | 列表、详情、分页、字段编辑、409 恢复均存在。 |
| Business Snapshot | 是 | 真实抽取记录 | 能读取最新/历史提取；人工 origin 受保护。 |
| Inquiry Import | 是 | 真实解析 | 文本/PDF/图片/EML 路径存在；测试含失败重试。 |
| Customer Intelligence | 是 | 本地派生 | `investigate` 主要从询盘抽取派生，不是外部企业调查。 |
| Product Profiles | 是 | 真实 PG | CRUD/CSV/匹配真实；多产品询盘匹配仍主要取 `products[0]`。 |
| Knowledge Research | 是 | LIVE/DEMO 均可 | 候选、人工晋升、来源状态真实；真实 LIVE 调用未在本审计验证。 |
| Evidence Drawer | 是 | 真实 PG | 快照、hash、来源、可信状态可见。 |
| Business Actions | 是 | 真实 PG | Action 状态与 revision 持久化；创建仍由用户发起。 |
| Communication | 是 | DeepSeek + 版本 PG | 生成、编辑、保存、恢复、确认/撤销存在；不自动发送。 |
| Onboarding/Home | 部分 | UI 状态 | onboarding 是否展示由 localStorage 控制，合理；不会影响业务数据。 |

比赛演示风险：`prototype/src/App.jsx` 仍含 Nordlicht 默认文本；它是演示输入占位而非真实客户资料，应继续标明 DEMO。`Knowledge.jsx` 的部分顶部问题展示仍使用 localStorage 的 `DEFAULT_QUESTIONS`，而真实研究问题来自 `useResearch`，存在双状态叙事不一致风险。

## 5. 后端与架构审计

### 保持良好的部分

- Provider 抽象有效：DeepSeek 和 Knowledge Provider 未直接嵌入 Inquiry CRUD。
- 外部调用期间释放数据库事务：`inquiry_extraction_service.py`、`research_service.py`、`evidence/service.py` 有明确三阶段处理。
- Evidence 快照与 hash 不依赖外链继续可解释。
- candidate 必须人工 ACCEPTED 才成为 Evidence；晋升不改写快照/hash（`tests/test_research_runs.py:117-140`）。
- AI 重跑不静默覆盖人工字段；写路径有 revision/409 与 audit。
- Communication 版本不可变，恢复只加载旧版、保存产生新版本。

### 架构缺口

1. `product_service.py:113-116` 的匹配读取首个产品需求，多产品匹配并未闭合。
2. Customer Intelligence 没有真实外部企业资料 Provider；当前是“询盘内信息整理”，不应称为背景调查完成。
3. Research Planning 没有 LLM planner；`ResearchService.run_research` 执行用户给定 query/provider，而非自动拆解业务问题。
4. Evidence Verification 主要是 hash 完整性和人工可信状态，不是事实交叉核验。
5. 没有自动冲突检测；`SOURCE_CONFLICT` 只是风险类型枚举，不代表实现了冲突分析器。
6. Action 强制关联 Insight，但没有证据质量阈值或自动降级规则；用户可以从弱洞察创建 Action。
7. 无认证与租户隔离，当前只能本地/受控演示，不能公网生产部署。

## 6. AI Agent 与业务决策能力

当前不是完整 Agent，而是一个**AI-assisted、人工闸门驱动的工作流**：

- 真 LLM：结构化询盘抽取、商务回复、知乎提问草稿。
- Provider 检索：知乎站内、全网、直答、热榜代码已实现。
- 规则逻辑：产品匹配、客户风险信号、状态机、来源约束。
- 人工逻辑：业务问题、候选采纳、Insight 写入、Action 创建与确认。

因此 `Inquiry → Research → Evidence → Decision → Action → Verify` 中：Inquiry/Research/Evidence/Action 的数据骨架真实；Decision 主要由人输入；Verify 只有来源/hash/人工状态，没有自动交叉验证。不能宣传为“自主 Agent 完整闭环”。

## 7. 比赛竞争力评分（内部审计，非知乎官方评分）

| 维度 | 权重 | 当前得分 | 依据与提升条件 |
|---|---:|---:|---|
| 知乎赛题契合度 | 20 | 16 | 已把知乎接进询盘研究/候选/Evidence，并有热榜和社区提问；需真实账号成功录像与可追溯直答引用。 |
| 真实用户需求 | 20 | 17 | 外贸询盘、匹配、缺口和回复问题真实；需用户访谈/使用证据。 |
| 创新性 | 15 | 12 | Evidence-to-Action、社区求助闭环有差异化；自动决策能力仍弱。 |
| 数据可获得性与可信度 | 10 | 6 | 来源模式、快照、hash 完整；知乎真实可用性、额度和海外官方资料质量未实证。 |
| AI 幻觉可控性 | 10 | 8 | schema、状态、人工晋升、不可变证据较强；无自动冲突检测/事实核验。 |
| 商业及平台价值 | 15 | 12 | 对中小出口企业价值清晰，也能形成知乎专业问题/内容回流；缺真实客户验证。 |
| 比赛落地与演示能力 | 10 | 7 | 全栈 demo 和 CI 完整；本机实例落后、LIVE API 未验、核心故事仍有人工断点。 |
| **合计** | **100** | **78** | 有竞争力，但还不是“奖项稳态”。 |

## 8. 最大五个差距

1. **真实知乎调用证据不足**：代码和 mock 测试不等于账号/额度/真实返回已成功。
2. **Decision 自动化不足**：研究问题、洞察、行动大多由人创建，AI 没有完成业务推理编排。
3. **证据核验不足**：直答没有底层独立引用，缺冲突检测和官方来源优先规则。
4. **演示环境漂移**：本机运行容器落后于 GitHub main，现场可能出现“代码有、演示没有”。热榜真实 500 是否解决仍未验证。
5. **安全与产品收口不足**：无 auth/tenant；多产品匹配和客户外部调查不完整；文档状态存在历史矛盾。

## 9. 结论

明确建议：**继续现有架构，进行局部重构，不整体重构。**

最值得投入的三个任务：

1. 用一个受控真实账号完成知乎站内/全网/直答/热榜的小样本端到端验证，记录 quota、响应、错误与 Evidence 入链；不做批量调用。
2. 实现最小自动 Research Planner + Evidence Synthesis：从缺口产生 2–3 个业务问题，基于证据生成带引用 Insight 和 Action 草案，仍需人工确认。
3. 冻结一条 Nordlicht 演示链，重建本机部署、验证主分支版本、准备失败降级和 5 分钟脚本。

