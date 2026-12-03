# AI Research Flow V2

> 状态：待审核；本轮不实施代码。

## 1. 页面目标

AI Research 不是知乎入口集合，而是完成一条可审计的业务研究任务：

```text
Business Question
→ Research Plan
→ Source Retrieval
→ Candidate Evidence
→ Human Review
→ Evidence
→ Insight
→ Action
```

知乎、海外公开资料、企业资料和客户询盘只是来源类型。

## 2. 页面层级

```text
AI Research
├── Research Context Header
│   ├── Current Inquiry
│   ├── Business Objective
│   ├── Current Stage
│   └── Primary Action
├── Stage Navigation / Progress
│   ├── 1 Business Question
│   ├── 2 Research Plan
│   ├── 3 Source Retrieval
│   ├── 4 Candidate Review
│   ├── 5 Insight
│   └── 6 Action Handoff
├── Active Stage Canvas
└── Evidence Detail Drawer
```

进度表示已持久化阶段和记录数量，不显示 AI 推理百分比。

## 3. 阶段定义

### 3.1 Business Question

目的：说明为什么研究，以及研究结果影响哪个业务决策。

展示：

- 问题正文。
- 来源：用户创建 / AI 建议。
- 关联 Inquiry。
- 业务影响类型：采购、报价、认证、交付、客户沟通。
- 状态与 revision。

主操作：选择一个问题并“制定研究计划”。现有后端没有 Research Planner 时，首版计划等同于选择 Provider 和确认检索问题，明确标为人工配置，而非伪装自动规划。

### 3.2 Research Plan

展示：

- 当前查询词。
- 选择的 Provider。
- 每个来源用途，例如知乎社区经验、全球公开信息、企业内部资料。
- 数据边界和预期产物 Candidate。

主操作：“开始研究”。只触发真实 `POST /research-runs`。

### 3.3 Source Retrieval

展示真实 Research Run：

- RUNNING / SUCCESS / PARTIAL_SUCCESS / FAILED。
- 每个 Provider outcome：SUCCEEDED / FAILED / SKIPPED。
- Provider mode：LIVE / MOCK / UNAVAILABLE。
- 耗时、错误码、候选数量（后端有值时）。

来源警告在此统一显示一次；不在候选区再次显示整块警告。

### 3.4 Candidate Review

候选列表按业务相关性组织，不按 Provider 分成孤立页面。

每条 Candidate 展示：

- 标题与摘要。
- 来源类别、Provider mode、采集时间。
- 原始链接与内容 Hash。
- 关联业务问题。
- ACCEPTED / REJECTED / PENDING。

主操作：采纳为 Evidence 或拒绝。采纳前打开详情抽屉核验原文、来源链接、时间、快照和人工审核状态。

### 3.5 Insight

Insight 必须至少关联一条 Evidence。展示：

- 业务结论。
- CONFIRMED / INFERRED / NEEDS_CONFIRMATION / INSUFFICIENT_DATA。
- 支持或冲突 Evidence。
- 影响的业务维度。
- 人工确认状态。

主操作：“确认洞察并创建行动”或“退回候选审核”。首版不自动生成未经确认的 Action。

### 3.6 Action Handoff

展示从当前 Insight 产生的真实 Action：

- 行动内容、原因、关联 Insight/Evidence。
- 对象：向客户询问 / 内部核实 / 暂缓。
- 当前状态。

主操作：进入 Business Actions。AI Research 不复制完整 Action 管理页面。

## 4. 页面首屏

首屏只展示：

1. 当前 Inquiry 与研究目标。
2. 当前阶段与最近 Run 状态。
3. 阶段进度。
4. 当前阶段所需的唯一主操作。

知乎热榜、社区求助和 Provider 开关不得占据默认首屏。它们可以作为“探索工具”放入次级区域，并且只有在与当前 Business Question 相关时出现。

## 5. Evidence 详情抽屉

抽屉字段：

- 标题、来源类别、Provider 名称与 mode。
- canonical URL。
- captured_at。
- 原文快照/摘要。
- content_hash 与 snapshot_verified。
- 关联 Business Question、Research Run、Inquiry。
- 人工审核状态和审核操作。

抽屉关闭后保留列表滚动位置与筛选条件。

## 6. Copilot 状态映射

| 研究状态 | Copilot 状态 | 展示 |
| --- | --- | --- |
| 无选中问题 | 待命 | 选择问题或新建问题 |
| Research Run RUNNING | 执行 | 当前问题、Provider outcomes、真实状态 |
| PARTIAL_SUCCESS | 等待人工确认 | 成功来源、失败来源、可审核 Candidate |
| Candidate PENDING | 等待人工确认 | 待审核数量、打开下一条 |
| Run FAILED | 执行结果失败 | 错误码、可用来源、重试操作 |
| Evidence 已保存但无 Insight | 待命 | 基于 Evidence 记录 Insight |
| Insight 待确认 | 等待人工确认 | 结论、依据、确认/退回 |

Copilot 不显示独立聊天输入，除非已有真实对话 API。没有 API 时只保留任务操作和解释。

## 7. 空、错误和不可用

- 无问题：引导创建与业务决策相关的问题。
- 无 Candidate：区分“尚未运行”“运行成功但空结果”“来源不可用”。
- Provider unavailable：保留其他 Provider 结果；显示具体错误码。
- MOCK：每条候选和 Run outcome 均标记 MOCK，不能进入 LIVE 报告。
- 知乎不可用：不阻断全球搜索、企业资料和询盘原文形成的研究链。

## 8. 验收要点（实施阶段）

- 页面按六阶段组织，而非按功能卡片堆叠。
- 当前阶段和下一步始终明确。
- Candidate 与 Evidence 视觉和数据状态严格区分。
- 来源边界只出现一次，单条记录保留标签。
- Evidence 抽屉可追溯到原始来源和 Hash。
- 知乎关闭或不可用时核心研究流程继续。
- 所有执行状态来自 Research Run 和 Provider outcomes。

