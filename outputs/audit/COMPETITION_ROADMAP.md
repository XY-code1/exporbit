# Exporbit Competition Roadmap

目标：以一条真实、可复现、可降级的 `Inquiry → Research → Evidence → Decision → Action → Verify` 演示链冲击知乎 S3 AI × 出海赛道奖项。

## Phase 0：审计与决策（完成）

- 目标：确认不整体重构，区分真实/Mock/未验证。
- 产物：本目录七份报告。
- 验收：所有结论有 commit、路径、测试或“未验证”标记。

## Phase 1：知乎真实调用与链路稳定

- P0：站内、全网、直答、热榜各 1–2 个小样本真实验证。
- P0：记录状态、延迟、结果数、quota 前后值、错误码；保存脱敏证据，不入库 Secret。
- P0：真实结果走 Candidate → ACCEPT → Evidence → Drawer。
- P0：验证关闭/额度耗尽时 Inquiry、产品和回复继续运行。
- P1：热榜短 TTL 缓存；直答引用/降级标识；草稿 DLP 后检。
- 验收：现场可重复成功；失败时 10 秒内切换 DEMO，UI 不误报 LIVE。

风险：额度、账号权限、接口字段变化。测试方式：受控单次真实调用 + Mock 回归，不做批量请求。

## Phase 2：自动业务问题与 Research Planning

- 从 Extraction 的 `missing_fields`、认证、交付、目标市场生成最多 3 个问题草案。
- 用户可修改/删除后启动研究。
- 每个问题记录 `origin=AI`、依据字段和 prompt/model run。
- 不增加 Agent 框架；普通 service + Pydantic schema。
- 验收：Nordlicht 自动产生 CE/RoHS、德国市场、最早交期三个以内问题；不包含客户敏感信息。

## Phase 3：Evidence → Decision → Action

- 只消费 ACCEPTED Evidence。
- 生成 Insight 草案，附 Evidence IDs、支持/冲突/缺口。
- 社区观点不能升级成官方事实；证据不足时返回 NEEDS_CONFIRMATION。
- 从 Insight 生成 Action 草案，限制为向客户询问、内部核实或暂缓。
- 验收：每条 Action 可回溯到 Insight 和 Evidence；删除/断链受阻；人工修改优先。

## Phase 4：比赛界面与演示升级

- 首页突出“处理新询盘 / 研究市场 / 跟进客户”。
- Snapshot 只显示关键结论和缺口。
- Research 以问题→候选→证据呈现，隐藏开发术语。
- Evidence Drawer 清晰显示知乎社区、全网、内部资料、客户原文。
- Action Panel 显示依据和确认状态。
- UI 展示 build commit、LIVE/DEMO 状态和 Provider 故障提示。
- 验收：评委无需解释即可区分事实、观点、推断和待确认。

## Phase 5：端到端、材料与现场保障

- 冻结演示数据和脚本。
- 重新构建 `origin/main` 容器，完成浏览器真实操作录屏。
- 跑 CI、迁移、备份快照和密钥检查。
- 准备 5 分钟主流程、2 分钟精简流程、离线降级流程。
- 产出架构图、数据边界、知乎价值、商业价值和能力声明。

## 72 小时冲刺

### 0–12 小时：冻结与真实验证

1. 对齐本机部署到 `6f3bb0a`。
2. 检查 Secret/quota；四类知乎能力各做最少真实调用。
3. 修复阻塞性 500/字段解析；不扩功能。
4. 固化一组可公开展示的脱敏结果。

### 12–32 小时：补最小 AI 决策链

1. 实现 Research Question 草案生成。
2. 实现基于 ACCEPTED Evidence 的 Insight 草案。
3. 实现 Action 草案，复用现有 Action API。
4. 保持人工确认，不做自动执行。

### 32–50 小时：演示 UI 收口

1. 移除问题双状态。
2. 补事实/社区观点/AI推断/待确认视觉标签。
3. 直答无引用时明确降级。
4. 为 Provider 失败、额度不足准备可理解的状态。

### 50–64 小时：完整验收

1. 从空库重建迁移和 demo seed。
2. Nordlicht 全流程操作两遍。
3. LIVE、DEMO、无知乎三种路径各验证一次。
4. 检查刷新、重启、版本恢复和 409。

### 64–72 小时：材料与演练

1. 录制备份视频。
2. 演练 5 分钟讲稿三遍。
3. 准备评委问答：知乎价值、真实性、幻觉控制、商业模式。
4. 冻结代码，只修 P0 演示阻塞。

## 72 小时内明确放弃

- Auth/tenant 完整实现。
- TypeScript/Tailwind/shadcn 全迁移。
- 多 Agent/LangGraph、向量数据库、Redis/Celery。
- 自动发邮件。
- 完整客户外部尽调。
- 多产品匹配模型重构。
- 通用冲突检测平台和生产监控体系。

## 保留并重点展示

- 真实询盘导入与结构化抽取。
- 知乎站内/全网知识作为业务证据候选。
- Evidence 快照/hash/来源状态。
- 人工确认闸门和 AI 不覆盖人工值。
- Evidence→Insight→Action→Reply 的可追溯链。
- 知乎不可用时核心流程继续。

