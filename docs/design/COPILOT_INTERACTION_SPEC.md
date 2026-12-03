# AI Copilot Interaction Specification

## 1. 定位

Copilot 是随当前询盘变化的上下文助手，不是一个独立聊天产品。Sprint 1 只提供上下文观察、真实状态展示、建议入口和现有业务行动；没有后端对话 API 时不生成伪回复。

## 2. 信息结构

### 副驾驶

- 当前询盘：客户、主题、Inquiry ID，来源标记为 `DATABASE`。
- 工作上下文：最近提取状态、最近研究状态、Evidence 数量、Insight 数量。
- 建议操作：核对字段、继续研究、准备商务回复，全部导航到真实已有页面。
- 对话区：允许记录临时草稿；发送按钮禁用并明确说明“对话 API 尚未接入”。

### 业务行动

直接嵌入既有 `ActionsPanel`：读取真实 Action、创建 Action、状态转换、冲突恢复、Evidence 与 Reply 入口均保持原有 API 行为。

## 3. 状态

| 状态 | 触发来源 | 展示 |
| --- | --- | --- |
| Loading | extraction/research hook 的真实 pending | “正在同步实际任务状态” |
| Empty | 没有有效 Inquiry | 选择询盘提示 |
| Error | extraction/research hook error | 原始可读错误，不伪装完成 |
| Success | 后端记录状态为 SUCCESS | 绿色文字标签 |
| Partial / Pending | 后端真实状态 | 黄色或中性文字标签 |
| Unavailable | Provider/请求返回不可用 | 红色错误反馈 |

`LIVE`、`MOCK`、`UNAVAILABLE` 继续由研究结果和 Provider outcome 提供；Copilot 不自行推断或提升状态。

## 4. 交互

- 收起：面板变为 46px rail；再次点击恢复。
- 调宽：拖动左侧手柄，限制 320–520px；拖动期间无动画。
- 询盘切换：清空本地输入草稿并立即使用新 Inquiry 的 hook 状态。
- 导航：建议入口仅切换已有 tab，不重复创建业务页面。
- 对话：本 Sprint 不发送、不调用定时器、不伪造成功。

## 5. 后续边界

任务时间线、可恢复 Agent 执行、Provider 重试属于 Sprint 2；Research 深层证据浏览属于 Sprint 3。Sprint 1 不提前实现。

