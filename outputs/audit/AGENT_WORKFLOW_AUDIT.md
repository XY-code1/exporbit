# AI Agent Workflow Audit

## 1. 总结

Exporbit 目前是**结构化 AI 能力 + Provider 检索 + 人工确认工作流**，不是自主多 Agent 系统。这个定位对比赛更可信，也符合“不为展示 Agent 而引入 LangGraph”的架构约束。

## 2. 环节审计

| 环节 | 实现方式 | Schema/状态 | 来源可追溯 | 判断 |
|---|---|---|---|---|
| Inquiry Parsing | PDF/图片/EML parser/OCR | 解析结果模型 | 文件/页/附件定位 | 已实现 |
| Requirement Extraction | DeepSeek structured output | Pydantic V2 + 四状态 | 原文 evidence excerpt | 已实现 |
| Missing Detection | LLM schema | missing_fields/questions | 可回原始询盘 | 已实现 |
| Research Planning | 用户问题 + 默认 UI 文案 | BusinessQuestion model | 有 audit | **无自动 planner** |
| Knowledge Retrieval | Knowledge Provider | SourceDocument | provider/url/time | 已实现，外部未验证 |
| Evidence Aggregation | candidate 人工晋升 | Evidence schema | snapshot/hash | 已实现 |
| Evidence Verification | hash + 人工可信状态 | 五状态 | 有 | **只验证完整性，不验证事实** |
| Conflict Detection | 无分析器 | 仅枚举 | 无 | 未实现 |
| Business Insight | 用户创建/编辑 | Insight 状态 | evidence_links | 已实现但非自动 |
| Action Recommendation | 用户创建 Action | 状态机/priority/object | insight_id | 数据闭环实现，自动推荐未实现 |
| Reply Generation | DeepSeek structured output | ReplyDraft schema | 可选 evidence/insight/product | 已实现 |
| Human Review | 字段、candidate、action、reply | revision/If-Match | audit | 已实现 |

## 3. 闭环真实性

### Inquiry → Research

Inquiry 抽取可以产生缺口和澄清问题；但缺口不会自动持久化为 Business Questions。`prototype/src/App.jsx:30` 还有默认问题，服务端 Research Questions 需要用户添加。

### Research → Evidence

真实。Provider 输出进入 Candidate，人工接受后才成为 Evidence，并保留原文、hash、来源模式与 DEMO 标记。

### Evidence → Decision

部分真实。Insight 可以关联多个 Evidence，但 statement 主要由用户输入，系统没有基于证据自动生成带引用的结论，也没有自动识别冲突。

### Decision → Action

结构真实。Action 必须关联同询盘 Insight，有状态机、优先级、owner、revision 和 audit。建议内容仍由用户创建，不是 AI 推荐。

### Action → Verify

只有完成状态和审计，没有执行结果、验证证据或 outcome 字段。不能声称已形成“行动效果验证”闭环。

## 4. 幻觉控制

优势：

- 字段级 CONFIRMED/INFERRED/NEEDS_CONFIRMATION/INSUFFICIENT_DATA。
- 证据候选不自动晋升。
- DEMO 数据有机器约束。
- Communication prompt 禁止承诺未确认价格/交期/认证。
- 人工字段不会被 AI 静默覆盖。

缺口：

- 没有 Evidence claim extraction 和互相矛盾检测。
- 没有“官方来源高于社区观点”的机器决策规则。
- Insight/Action 没有最小证据数量/质量阈值。
- 直答是生成式文本，底层引用缺失。
- 提问草稿脱敏只依赖提示词。

## 5. 推荐的最小 Agent 化

不引入 LangGraph。增加三个目的明确、可测试的 Application Service：

1. `ResearchPlanningService`：输入 Extraction + 人工字段，输出最多 3 个带原因的 BusinessQuestion 草案。
2. `InsightSynthesisService`：只消费用户已接受的 Evidence，输出 statement、status、supporting evidence IDs、conflicts、missing evidence。
3. `ActionDraftService`：只从已确认 Insight 生成 Action 草案，未确认商业能力只能生成 CUSTOMER_INQUIRY/INTERNAL_VERIFY。

三者均只生成草案，必须人工确认；每次调用保存 model run、prompt version、input hash 与 evidence IDs。

