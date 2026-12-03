# Workspace Shell Specification

## 1. 信息架构

顶部主工作空间：

1. **Inquiry Workspace**：询盘概览、客户情报、产品资料和匹配。
2. **AI Research**：进入当前询盘的知识研究。
3. **Business Actions**：打开右侧 Copilot 的业务行动模式，复用现有 Action API。
4. **Business Knowledge**：本 Sprint 复用当前询盘知识研究入口，不新增重复业务能力。

询盘切换仍由左栏负责；中央区域继续复用已有页面组件和 API hooks。

## 2. 桌面布局

- Header：64px；品牌、四工作空间、环境标识。
- Inquiry Navigation：272px，独立纵向滚动。
- Main Workspace：弹性宽度、最小宽度 0、独立滚动。
- AI Copilot：默认 376px，可在 320–520px 范围拖动；可折叠为 46px rail。

整个 shell 固定在视口内，各工作区独立滚动，避免页面级水平溢出。

## 3. 导航行为

- Inquiry Workspace → `snapshot`。
- AI Research / Business Knowledge → `knowledge`。
- Business Actions → 提示用户并保留当前内容，行动功能位于 Copilot 的“业务行动”标签。
- 切换询盘沿用真实 `GET inquiry detail` 流程，并将 Copilot 上下文同步至当前 Inquiry ID。

## 4. 保留能力

不改动 FastAPI、PostgreSQL、知乎 Provider、数据模型或既有 API。导入、提取、研究、证据、Action 和 Reply 继续使用现有实现；此次仅重组 shell 和视觉层级。

## 5. 响应式与可访问性

- 1024px 仍保持无水平滚动；≤980px Copilot 固定覆盖；≤720px 使用底部工作空间导航。
- 所有图标按钮有 `aria-label`；主导航有语义标签；键盘焦点可见。
- 调整宽度使用 Pointer Events；宽度与折叠状态保存在本机 localStorage。

