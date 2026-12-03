# Exporbit Design System 2.0

## 1. 设计目标

Design System 2.0 服务于“AI 跨境商务副驾驶”定位。界面需要让业务员看见当前业务上下文、AI/Provider 的真实状态、证据边界和可执行入口，而不是营造不可验证的 AI 工作动画。

视觉关键词：国际化 B2B SaaS、浅色工作区、深蓝品牌、紧凑但可扫读、克制动效。

## 2. Token

### 2.1 色彩

| Token | 值 | 用途 |
| --- | --- | --- |
| `--brand-950` | `#0B1739` | 深色上下文区域 |
| `--brand-900` | `#112454` | 品牌主色 |
| `--brand-600` | `#2860CF` | 主按钮、焦点操作 |
| `--brand-100` | `#E8F0FF` | 选中态 |
| `--surface-canvas` | `#F3F6FB` | 工作台背景 |
| `--surface-panel` | `#FFFFFF` | 面板 |
| `--text-strong` | `#14203B` | 主信息 |
| `--text-muted` | `#718096` | 辅助信息 |
| `--border-default` | `#DCE3EF` | 默认分隔线 |
| `--success` | `#16825D` | 成功、LIVE |
| `--warning` | `#B9690B` | 待确认、部分成功 |
| `--danger` | `#BD3F4B` | 失败、不可用 |

状态色只表达状态，不表达风险评分。`LIVE`、`MOCK`、`UNAVAILABLE` 必须使用文字标签，不能只依赖颜色。

### 2.2 字体

- 拉丁文字：Inter；中文：Noto Sans SC；系统字体为离线回退。
- 页面标题 24–28px / 700；模块标题 16–20px / 600；正文 12–14px / 400–500；元信息 9–11px / 500。
- 表格和 ID 使用等宽数字特性；正文行高 1.5–1.7。

### 2.3 间距、圆角、阴影

- 4px 基础单位；常用间距 8 / 12 / 16 / 20 / 24 / 32。
- 圆角：8px 控件、12px 卡片、16px 大容器。
- 阴影只用于浮层、活动询盘和 Copilot；普通卡片依赖边框建立层级。

### 2.4 图标

- 继续使用项目已有 `@phosphor-icons/react`，默认 regular，AI/品牌节点可使用 duotone。
- 图标必须配合文本或可访问名称；不使用 Emoji 代替业务图标。

## 3. 交互状态

- Hover：浅蓝背景或边框强化，不移动布局。
- Focus：3px 蓝色焦点环，键盘可见。
- Selected：品牌浅色底 + 深蓝文字。
- Loading：仅由真实请求状态触发旋转图标。
- Error：错误原因 + 恢复入口；不静默降级。
- Disabled：降低对比度并说明尚未接入或前置条件。
- Human edited：保留 `HUMAN` / `CONFIRMED` 标记，不被 AI 重跑覆盖。

## 4. 动效

- 标准时长 160–220ms，曲线 `cubic-bezier(.2,.8,.2,1)`。
- Copilot 展开、收起和宽度变化使用 220ms；拖动过程中关闭 transition。
- 不使用循环装饰动效；旋转只用于真实 pending 状态。
- 遵循 `prefers-reduced-motion`（后续全局完善项，不阻塞 Sprint 1）。

## 5. 响应式

- ≥1260px：三工作区并列，Copilot 320–520px 可调。
- 981–1259px：压缩导航和内容间距。
- 721–980px：Copilot 变为右侧覆盖面板。
- ≤720px：隐藏询盘侧栏，主工作空间变为底部导航；Copilot 保持可收起覆盖层。

