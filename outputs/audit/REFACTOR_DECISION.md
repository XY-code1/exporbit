# Exporbit Refactor Decision

基线：`origin/main` @ `6f3bb0a`。

## 决策

**不整体重构。继续模块化单体，做局部重构。**

当前 Inquiry、Persistence、Evidence、Action、Communication 的边界和迁移已经足以支撑比赛。推倒重来会破坏已验证的 283 项后端测试和 51 项 UI 测试，且不会直接提升比赛价值。

## A. 保留

| 模块 | 理由 |
|---|---|
| FastAPI 模块化单体 | 业务边界已经形成，复杂度与 MVP 匹配。 |
| PostgreSQL + Alembic | 迁移链完整，CI 严格验证。 |
| Inquiry/File/Extraction | 真实纵向链，人工字段保护正确。 |
| LLM Provider 抽象 | DeepSeek 可替换，错误分类清晰。 |
| Knowledge Provider 契约 | LIVE/DEMO/MANUAL/PLANNED 边界明确。 |
| Candidate → Evidence 人工闸门 | 是核心可信机制。 |
| Evidence 快照/hash/provenance | 是产品差异化基础。 |
| Action 状态机 | 已关联 Insight，revision/audit 完整。 |
| Communication 不可变版本 | 满足人工复核与历史恢复。 |
| 现有高保真 UI 结构 | 比赛演示足够，不应做视觉推倒重来。 |

## B. 局部重构

| 模块 | 问题 | 调整范围 |
|---|---|---|
| Knowledge 前端状态 | localStorage 默认问题与服务端 Business Questions 并存 | 只保留服务端问题；默认问题作为“一键添加草案”。 |
| Zhihu Direct Answer | 无底层引用、canonical URL 为空 | 解析引用或强制标为 AI_SYNTHESIS/NEEDS_CONFIRMATION。 |
| Zhihu Question Draft | 脱敏只依赖 prompt | 增加确定性输出审查和可编辑草稿。 |
| Product Matching | 只读取首个产品需求 | 对每个 requirement 建立候选/匹配，UI 明确产品组。 |
| Customer Intelligence | “调查”名称超出真实能力 | 未接外部 Provider 前改为“客户信息整理”，或补官方公开来源 Provider。 |
| Evidence/Insight | 缺自动 synthesis、冲突与质量门槛 | 加最小草案服务，不更改 Evidence 核心表。 |
| Action | 无执行结果验证 | 增加 outcome/verification evidence 需单独迁移提案；72 小时内不做。 |
| 文档 | 状态文件跨日期互相矛盾 | 建一个单一 CURRENT_STATUS，历史报告只读。 |
| Demo 部署 | 本机容器版本落后 main | 重建并在 UI 显示 commit/version。 |

## C. 必须重做/隐藏

没有必须重做的核心基础设施。以下能力在验证前必须隐藏或降级文案：

1. 未真实验证的知乎 LIVE 不得显示“已验证可用”；展示“已接入，当前可用性待检测”。
2. 直答不得作为 CONFIRMED Evidence；没有引用时只能显示“AI 综合线索”。
3. Customer Intelligence 不得宣称完成外部企业背景调查。
4. 自动 Research Planning、自动冲突检测、自动决策不得出现在比赛能力清单。
5. 认证/租户未完成前不得公网开放带真实客户数据的实例。

## 最大技术债务

不是代码体量，而是**能力声明与运行证据不一致**：main 已快速合入大量功能，但本机部署、状态文档、真实知乎验证未同步。第二大债务是人工步骤尚未被一个受约束的 AI synthesis 层连接。

## 数据影响

- 前端状态统一和文案调整不影响数据库。
- 多产品匹配若沿用现有 `inquiry_product_matches`，可能需要增加 requirement 标识；应先写兼容迁移，保留现有记录。
- 直答证据类型调整可新增 metadata，不应改写历史 snapshot。
- Action outcome 若实施需新增字段/表；72 小时冲刺不建议做。

## 比赛阻塞项

1. 真实知乎 API 无成功证据或现场额度不可用。
2. 本机部署不是最新 main。
3. Nordlicht 流程中 Research→Insight→Action 仍需大量手工输入，演示节奏可能断裂。
4. 直答无引用时若被追问“证据在哪里”，容易失分。
5. 热榜 500/配额错误没有现场降级演练。

