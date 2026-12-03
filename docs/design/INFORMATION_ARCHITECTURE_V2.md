# Exporbit Information Architecture V2

> 状态：待审核  
> 日期：2026-12-03  
> 本文只定义信息架构，不授权前端实施。

## 1. 审计结论

当前实现同时存在顶部 `workspace-nav` 和左侧 `nav-workspaces`，两者均包含 Inquiry Workspace、AI Research、Business Actions、Business Knowledge，造成两套全局主导航。

同时，`App.jsx` 将全局工作空间映射到询盘内部 `tab`：AI Research 与 Business Knowledge 都进入 `knowledge`，Business Actions 仅弹出提示并要求用户去 Copilot。这导致“全局工作空间”“询盘业务环节”“右侧助手模式”三种层级相互替代。

当前核心问题：

1. **位置不可判断**：全局导航与询盘 Tab 同时高亮，但表达不同层级。
2. **任务不可判断**：Knowledge 页面连续堆叠知乎入口、热榜、社区求助、业务问题、候选、证据、手工证据、洞察和 Evidence-to-Action，没有主任务焦点。
3. **结果不可预测**：Business Actions 全局入口不进入独立工作空间；Business Knowledge 与 AI Research 指向同页。
4. **Copilot 状态过于聚合**：只合并 extraction/research 的 loading/error，不能明确表示待命、执行、等待人工确认以及对应任务。
5. **来源提示重复**：Knowledge 与 ResearchPanel 分别展示来源边界，错误与状态卡片继续叠加。
6. **产品资料层级错误**：`Products` 当前是询盘内部 Tab，但它更适合 Business Knowledge；询盘内应保留 Product Matching。

## 2. IA 原则

1. 一个层级只有一套导航。
2. 全局工作空间回答“我在哪个业务空间”；询盘 Tab 回答“我在处理此询盘的哪个环节”。
3. 中央区域每次只突出一个主任务和一个主要操作。
4. Copilot 解释当前任务、真实状态、结果与下一步，不复制中央页面内容。
5. 状态由现有 API、hook 和持久化记录驱动；不根据前端计时器推演。
6. 知乎是 AI Research 的来源之一，不是一级工作空间。

## 3. 全局层级

```text
Exporbit
├── Inquiry Workspace
│   ├── Inquiry List / Import
│   └── Inquiry Detail
│       ├── Business Overview
│       ├── Customer Intelligence
│       ├── Product Matching
│       ├── Knowledge Research
│       └── Business Reply
├── AI Research
│   ├── Business Questions
│   ├── Research Plan / Runs
│   ├── Source Retrieval
│   ├── Candidate Review
│   ├── Evidence
│   └── Insights
├── Business Actions
│   ├── Pending Confirmation
│   ├── In Progress
│   ├── Completed
│   └── Dismissed / Revoked
└── Business Knowledge
    ├── Product Catalog
    ├── Customer Knowledge
    └── Reusable Materials
```

## 4. Shell 层级

### 4.1 顶部栏

只包含：

- Exporbit 品牌与产品名。
- 全局搜索入口；首版可只搜索询盘和产品。
- 通知入口；没有通知服务时显示静态入口，不伪造数量。
- 当前账户入口。

顶部栏不再承担工作空间导航，不显示 Inquiry Workspace、AI Research、Business Actions、Business Knowledge。

### 4.2 左侧导航

分成两个稳定区域：

```text
工作空间
  Inquiry Workspace
  AI Research
  Business Actions
  Business Knowledge

当前工作空间上下文
  Inquiry Workspace：最近询盘 + 新建询盘
  AI Research：当前询盘 + 最近研究任务
  Business Actions：状态筛选 + 当前询盘筛选
  Business Knowledge：产品 / 客户 / 资料分类
```

一级工作空间始终只有一个选中态。第二区域随一级空间改变，不重复一级导航。

### 4.3 中央工作区

中央区域包含：

1. 面包屑或工作空间标题。
2. 当前业务对象：询盘、研究任务、行动或知识条目。
3. 当前页面的主操作。
4. 页面内容。

Inquiry Detail 才显示五个内部 Tab；AI Research、Business Actions、Business Knowledge 不显示询盘详情 Tab。

### 4.4 AI Copilot

Copilot 始终属于当前上下文，不是第五个工作空间。

三种主状态：

| 状态 | 进入条件 | 必须展示 |
| --- | --- | --- |
| 待命 | 没有真实 pending 任务，也没有待审核结果 | 当前对象、可执行下一步 |
| 执行 | extraction/research 等真实请求或后端任务为 loading/running | 当前任务、Provider、开始时间/已有状态、取消或返回入口（仅后端支持时） |
| 等待人工确认 | Candidate、Insight、匹配项或回复存在待确认记录 | 待确认对象、依据、确认/拒绝/打开详情 |

失败是执行状态的结果，不是第四种常驻模式。失败时展示错误码/原因、已保留的数据和可执行恢复动作。

## 5. 路由与选中规则

建议前端状态模型：

```text
workspace = inquiry | research | actions | knowledge
inquiryId = optional UUID
inquirySection = overview | customer | matching | research | reply
selectedResearchRunId = optional UUID
selectedActionStatus = optional status
knowledgeSection = products | customers | materials
```

规则：

- 选择左侧 Inquiry Workspace：进入询盘列表或最后访问的询盘。
- 选择 AI Research：保留当前 `inquiryId` 作为过滤上下文，但退出询盘内部 Tab。
- 从 Inquiry Detail 点击 Knowledge Research：仍位于 Inquiry Workspace，显示该询盘的研究摘要；“进入完整研究工作区”才切换 AI Research。
- 选择 Business Actions：进入独立行动列表，不打开 Copilot mode 代替页面。
- 选择 Business Knowledge：默认进入 Product Catalog；不再指向 Knowledge Research。
- Copilot 的按钮只导航到明确目标，并在按钮文案中说明结果，例如“打开 3 条待核验候选”。

## 6. 页面职责边界

| 页面 | 负责 | 不负责 |
| --- | --- | --- |
| Inquiry Workspace | 理解客户需求、企业能力、缺口、下一步 | 展示完整 Provider 管理或全量研究记录 |
| AI Research | 执行业务问题驱动的研究链并审核 Candidate/Evidence | 产品档案维护、商务回复编辑 |
| Business Actions | 管理由真实 Insight 产生的行动及状态 | 重新创建研究证据链 |
| Business Knowledge | 管理企业可复用知识资产 | 当前询盘的临时分析过程 |
| Copilot | 解释当前上下文和真实状态，给出可执行入口 | 成为另一个完整 Actions/Research 页面 |

## 7. 真实性与来源规则

- Provider mode、is_demo、run status、candidate state、evidence snapshot/hash 全部直接使用后端返回值。
- 不从“知乎开关已开启”推断为 LIVE；必须以 Provider outcome 为准。
- 来源边界只在研究工作区顶部统一展示一次；每条 Candidate/Evidence 保留自身来源标签。
- 空状态说明缺少的业务前置条件，不显示不相关 Provider 错误。

## 8. 待审核决策

1. 全局搜索首版是否只覆盖 Inquiry 与 Product。
2. Business Actions 是否需要 `IN_PROGRESS` / `COMPLETED` 后端状态；当前代码只确认已有 `PENDING`、`NEEDS_REVIEW`、`CONFIRMED`、`DISMISSED`。
3. Business Knowledge 首版是否只交付 Product Catalog，Customer Knowledge 与 Reusable Materials 标记为后续。
4. Inquiry 内的 Knowledge Research 是摘要页还是复用 AI Research 的嵌入视图；建议采用摘要页，避免两套完整研究页面。

