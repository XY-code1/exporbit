# Component Restructure Plan

> 状态：待审核；这是移动、复用、合并和删除建议，不是实施记录。

## 1. 审计范围

已只读检查：

- `App.jsx`
- `CopilotPanel.jsx`
- `InquiryImport.jsx`
- `Knowledge.jsx`
- `ResearchPanel.jsx`
- `ActionsPanel.jsx`
- `Products.jsx`
- `ProductMatching.jsx`
- `CustomerIntelligence.jsx`
- `Reply.jsx`
- `EvidenceDrawer.jsx`
- 对应 hooks 与 API clients

## 2. Shell 重构

| 当前组件/区域 | 处理 | 目标 |
| --- | --- | --- |
| `Header.workspace-nav` | 删除 | 顶部只保留品牌、搜索、通知、账户 |
| `Nav.nav-workspaces` | 保留并提升 | 成为唯一全局工作空间导航 |
| `Nav` 内询盘搜索/列表 | 保留 | 仅在 Inquiry Workspace 显示为上下文区 |
| `WorkHead.tabs` | 精简 | 只在 Inquiry Detail 显示五个 Tab |
| `Products` Tab | 从 Inquiry Detail 移除 | 移至 Business Knowledge / Product Catalog |
| `CopilotPanel` 的“业务行动”mode | 移除完整 ActionsPanel 嵌入 | Business Actions 使用独立页面；Copilot 只显示相关摘要/下一步 |

建议新增的 shell 组件边界：

```text
AppShell
├── TopBar
├── WorkspaceSidebar
│   ├── GlobalWorkspaceNav
│   └── WorkspaceContextNav
├── WorkspaceOutlet
└── ContextCopilot
```

不要求本轮引入路由依赖；可以先用明确的 workspace/page state 实现。

## 3. Inquiry Workspace

| 当前组件 | 处理 | 说明 |
| --- | --- | --- |
| `Snapshot`（App 内部） | 拆分 | `InquiryOverview`、`RequirementSummary`、`CapabilitySummary`、`UncertaintyList`、`NextActionSummary` |
| `AnalysisTimeline`（App 内部） | 移动 | 作为 `InquiryAnalysisTask`，仅由真实 extraction state 驱动 |
| `ExtractionHistory` | 降级 | 移入折叠区/抽屉，不占 Overview 主流程 |
| `CustomerIntelligence` | 复用 | 保留为内部 Tab |
| `ProductMatching` | 复用并调整入口 | 保留为内部 Tab；产品资料缺口跳转 Business Knowledge |
| `Knowledge` | 不再整页嵌入 | 在询盘内替换为 `InquiryResearchSummary` |
| `Reply` | 复用 | 保留为内部 Tab |
| `Products` | 移动 | Business Knowledge 独立页面 |

Inquiry Overview 聚合现有 hooks：

- `useInquirySnapshot`
- `useInquiryExtractions`
- `useProductMatches`
- `useInquiryEvidence`
- `useActions`

聚合只负责显示，不复制 API 请求逻辑。

## 4. AI Research

当前 `Knowledge.jsx` 同时承担 Provider 开关、知乎热榜、社区提问、ResearchPanel、Evidence、手工证据、Insight 和 ETA，职责过大。

建议拆分：

```text
ResearchWorkspace
├── ResearchContextHeader
├── ResearchStageNav
├── BusinessQuestionStage
├── ResearchPlanStage
├── SourceRetrievalStage
├── CandidateReviewStage
├── InsightStage
└── ActionHandoffStage
```

| 当前能力 | 处理 | 新位置 |
| --- | --- | --- |
| `ResearchPanel` 的问题列表 | 复用 | `BusinessQuestionStage` |
| `ResearchPanel` 的 run/outcome | 复用 | `SourceRetrievalStage` |
| `ResearchPanel` 的 candidates | 复用 | `CandidateReviewStage` |
| `Knowledge` 的 Evidence 列表 | 移动 | Candidate Review 后的 Evidence 区 |
| `Knowledge` 的 Insight 表单/列表 | 移动 | `InsightStage` |
| `Knowledge` 的 ETA 静态汇总 | 删除 | 由真实 StageNav + Action Handoff 取代 |
| 知乎热榜 | 降级为探索工具 | 非默认首屏；与当前问题相关时展开 |
| 向知乎社区求助 | 降级为次级操作 | Business Question 的可选外部动作 |
| 两处来源边界 banner | 合并 | ResearchContextHeader 一处统一说明 |
| `EvidenceDrawer` | 复用并增强字段顺序 | Candidate/Evidence 详情共用抽屉骨架 |

## 5. Business Actions

`ActionsPanel` 与 `useActions` 已具备真实列表、创建、状态转换和 409 恢复，应复用为独立页面数据层。

建议：

- 新建 `BusinessActionsWorkspace`。
- 按现有状态先展示 `PENDING / NEEDS_REVIEW / CONFIRMED / DISMISSED`。
- “执行中/已完成/撤销”若要成为正式状态，必须先确认后端状态机和迁移；不能只在前端改名。
- Copilot 仅显示当前上下文中最相关的 1–3 条 Action 和“打开全部”。

## 6. Business Knowledge

| 当前能力 | 处理 |
| --- | --- |
| `Products` | 移动为默认 Product Catalog |
| 产品 CSV 导入 | 保留 |
| 客户知识 | 暂无独立完整组件，标记待确认范围 |
| 可复用资料 | 暂无真实数据能力，标记 PLANNED，不创建假卡片 |

## 7. Copilot 重构

保留：

- 展开/收起。
- 宽度调整。
- Inquiry ID 切换隔离。

重构：

- 删除“副驾驶 / 业务行动”双 mode。
- 删除无真实对话 API 的 composer。
- 由 `CopilotStateAdapter` 根据当前 workspace 与真实 hook 状态生成统一视图模型：

```text
state: IDLE | RUNNING | NEEDS_REVIEW
context: inquiry/research/action/knowledge object
task: current persisted operation
result: last real result
error: backend error code/message
nextActions: executable navigation or mutation commands
```

Adapter 不产生业务结论，只转换现有后端状态。

## 8. 建议删除或合并

1. 删除顶部全局工作空间导航。
2. 删除左侧导航中只弹 Toast 的伪入口，替换为真实 workspace 切换。
3. 删除 `openWorkspace('actions')` 只提示“去右侧”的逻辑。
4. 删除 Business Knowledge → `knowledge` 的错误映射。
5. 删除 Knowledge 页静态 Evidence-to-Action 汇总卡。
6. 合并重复来源边界 banner。
7. 删除 Copilot 无后端能力的聊天输入框。
8. 将产品档案从询盘 Tab 移出，避免 Product Catalog 与 Product Matching 混淆。

## 9. 保持不动

- FastAPI、PostgreSQL、数据库表和 Alembic。
- 现有 API 路径。
- `useInquiryExtractions` 的并发保护。
- 字段 HUMAN 优先级和 revision 冲突处理。
- Candidate → Evidence 人工审核机制。
- Provider mode 和 DEMO/LIVE/UNAVAILABLE 标记。
- Communication versions 和恢复逻辑。

## 10. 建议实施顺序（审核后）

1. 抽出 `AppShell`，删除顶部重复导航。
2. 建立唯一 workspace state 与左侧上下文导航。
3. 重组 Inquiry Detail 五个 Tab，移动 Products。
4. 重构 Business Overview 首屏。
5. 将 Knowledge 拆成 AI Research 六阶段。
6. 重构 Copilot state adapter。
7. 回归测试 Inquiry 切换、Research Run、Candidate 决策、Evidence、Action、Reply。

## 11. 实施验收门槛

- 先只实施 Inquiry Workspace 与 AI Research。
- 不修改后端状态机；发现缺失状态时报告而不是前端伪造。
- 原有测试全部通过，并补充 workspace 导航与 Copilot 状态测试。
- 使用 PostgreSQL 中真实 Inquiry 联调。
- 浏览器验证无重复主导航、无横向溢出、无严重 console error。
- 完成后再决定 Business Actions 与 Business Knowledge 的后续实施。

