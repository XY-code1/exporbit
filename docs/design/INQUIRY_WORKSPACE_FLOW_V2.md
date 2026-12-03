# Inquiry Workspace Flow V2

> 状态：待审核；本轮不实施代码。

## 1. 页面目标

Inquiry Workspace 默认帮助业务员在一次浏览内回答：

1. 客户是谁？
2. 客户需要什么？
3. 企业能提供什么？
4. 当前有什么不确定？
5. 下一步应该做什么？

## 2. 页面层级

```text
Inquiry Workspace
├── Left Context
│   ├── New Inquiry
│   ├── Search / Status Filter
│   └── Recent Inquiries
├── Inquiry Header
│   ├── Customer + Subject
│   ├── Workflow Status
│   ├── Source / Updated Time
│   └── Primary Next Action
├── Inquiry Tabs
│   ├── Business Overview
│   ├── Customer Intelligence
│   ├── Product Matching
│   ├── Knowledge Research
│   └── Business Reply
└── Contextual Copilot
```

删除询盘内的 Product Catalog Tab；产品档案移动到 Business Knowledge。Product Matching 继续在询盘内读取产品档案。

## 3. Business Overview 信息顺序

### Level 1：业务结论

- 客户/公司、目标市场和询盘来源。
- 客户需求一句话摘要。
- 数量、规格、定制、认证、价格与交期关键字段。
- 当前总体状态：可推进 / 待补信息 / 分析失败。
- 唯一主操作：根据状态显示“运行分析”“审核 AI 结果”“补充信息”或“进入产品匹配”。

### Level 2：企业响应能力

- 产品候选数量与已确认产品。
- 产品类型、规格、MOQ、OEM/ODM、交期、认证六个维度摘要。
- 只展示最重要的 mismatch/unknown；详细矩阵进入 Product Matching。

### Level 3：不确定项和下一步

- 将 `NEEDS_CONFIRMATION`、`INSUFFICIENT_DATA`、`UNKNOWN` 聚合为待确认清单。
- 每个待确认项有责任对象：向客户询问 / 内部核实。
- 下一步来自已持久化 Action；没有 Action 时显示创建条件，不生成固定建议卡片。

## 4. 核心用户流程

### 4.1 新建询盘

```text
点击 New Inquiry
→ 选择粘贴 / 文件 / 手动录入
→ 校验原始输入
→ 创建 Inquiry
→ 显示真实分析任务状态
→ SUCCESS：进入审核结果
→ FAILED：保留 Inquiry 和输入，显示失败原因及重试
```

创建成功后不得进入空白表单。分析尚未开始时显示“询盘已保存，等待运行分析”；实际运行时显示后端请求状态。

### 4.2 审核需求理解

```text
打开 Business Overview
→ 查看 CONFIRMED / INFERRED / NEEDS_CONFIRMATION
→ 行内修改字段
→ 保存为 HUMAN
→ 重新计算页面摘要
→ 人工字段在 AI 重跑后保持优先
```

### 4.3 产品匹配

```text
Business Overview 点击“进入产品匹配”
→ 查看多个产品候选
→ 按规格 / MOQ / OEM/ODM / 交付 / 认证审核
→ 修改 MATCH / MISMATCH / UNKNOWN
→ 确认候选产品
→ 返回 Overview 更新“我们能提供什么”
```

### 4.4 研究与回复

```text
待确认项需要外部研究
→ Inquiry Knowledge Research 摘要
→ 打开完整 AI Research 工作区
→ Candidate 人工核验并形成 Evidence / Insight
→ 生成或确认 Action
→ 回到 Business Reply
→ 选择已确认 Evidence / Insight 生成草稿
→ 人工编辑并保存版本
```

## 5. 页面状态与主操作

| 页面状态 | 判断依据 | 中央主操作 | Copilot |
| --- | --- | --- | --- |
| 未分析 | 无 extraction record | 运行 AI 分析 | 待命，说明将处理什么 |
| 分析中 | hook `extracting` 或真实任务 RUNNING | 查看任务状态；禁用重复提交 | 执行状态 |
| 分析失败 | latest extraction FAILED | 查看原因并重试 | 失败结果 + 重试入口 |
| 待审核 | SUCCESS 且存在 inferred/needs confirmation | 审核字段 | 等待人工确认 |
| 待产品确认 | 有产品候选但未确认 | 进入 Product Matching | 等待人工确认 |
| 待研究 | 存在外部知识问题 | 打开研究摘要 | 待命或等待确认 |
| 待回复 | 必要字段已确认 | 打开 Business Reply | 待命 + 下一步 |

## 6. 五个内部 Tab

### Business Overview

业务摘要、能力摘要、关键缺口、下一步。避免再次展示完整提取历史；历史放入次级抽屉或折叠区。

### Customer Intelligence

企业背景、采购意图、匹配度、风险信号和来源。风险信号明确为待核实事项，不生成无依据评分。

### Product Matching

只负责本询盘与产品的多对多匹配和人工修正。不承担产品档案创建的完整工作台；资料缺口链接到 Business Knowledge。

### Knowledge Research

显示当前询盘的研究摘要：业务问题、最近 Research Run、待核验 Candidate 数、Evidence 数、Insight 数。完整执行和审核进入 AI Research。

### Business Reply

语言、语气、证据/洞察选择、编辑器、版本与最终确认。未确认价格、交期、认证、能力必须使用询问或条件表达。

## 7. 操作反馈

- 页面切换：150ms 淡入，不重置未保存输入。
- 行内编辑：原位置展开；成功后显示 HUMAN 与新 revision。
- API pending：按钮显示实际 pending，防止重复提交。
- 409：保留输入，提示重新加载/比较。
- 操作成功：局部成功提示；可撤销时提供真实撤销操作。
- 切换询盘：所有 hook 以 Inquiry ID 隔离，旧请求不得覆盖新询盘。

## 8. 验收要点（实施阶段）

- 左侧只有一套全局导航。
- Inquiry Detail 只显示五个内部 Tab。
- Overview 首屏明确回答五个业务问题。
- 页面只有一个主要 CTA。
- 询盘切换时中央与 Copilot 同步。
- 不出现 Product Catalog 与 Product Matching 混层。
- 所有状态能追溯到 API 或持久化记录。

