# Exporbit Module Maturity Matrix

基线：`origin/main` @ `6f3bb0a`。等级：`LIVE_VERIFIED`、`IMPLEMENTED_TESTED`、`PARTIAL`、`DEMO_ONLY`、`NOT_IMPLEMENTED`、`UNVERIFIED_EXTERNAL`。

| 模块 | 代码 | 自动测试 | 外部真实验证 | 前端闭环 | 成熟度 | 核心证据/说明 |
|---|---|---|---|---|---|---|
| Inquiry 文本创建/列表/详情 | 是 | 是 | 不适用 | 是 | LIVE_VERIFIED | `api/inquiries.py`、`test_inquiries.py` |
| 文件导入 PDF/图片/EML | 是 | 是 | 本地解析 | 是 | IMPLEMENTED_TESTED | `inquiry_file_import_service.py`、文档解析测试 |
| DeepSeek 结构化抽取 | 是 | 是 | 历史真实 API 30 样本 | 是 | LIVE_VERIFIED | `POC_02_V2_VALIDATION_REPORT.md` |
| Missing Information | 是 | 是 | 随抽取验证 | 是 | IMPLEMENTED_TESTED | `v2_schemas.py`、Snapshot |
| 人工字段保护/并发 | 是 | 是 | PG CI | 是 | LIVE_VERIFIED | origin/revision/audit，CI 283 passed |
| Customer Intelligence | 是 | 是 | 无外部客户源 | 是 | PARTIAL | 只从 Inquiry/Extraction 派生 |
| 产品档案 | 是 | 是 | 不适用 | 是 | IMPLEMENTED_TESTED | CRUD/CSV/PG |
| 五维产品匹配 | 是 | 是 | 规则测试 | 是 | PARTIAL | 多产品需求主要只取 `products[0]` |
| 跨询盘产品情报 | 是 | 是 | 不适用 | 部分 | IMPLEMENTED_TESTED | `product_intelligence_service.py` |
| Business Question | 是 | 是 | 不适用 | 是 | IMPLEMENTED_TESTED | 人工添加为主，无自动 planner |
| Research Run | 是 | 是 | Provider 取决于配置 | 是 | IMPLEMENTED_TESTED | 多 Provider 并发、部分成功 |
| 知乎站内搜索 | 是 | Mock HTTP 通过 | 未验证 | 是 | UNVERIFIED_EXTERNAL | `ZhihuSearchProvider` |
| 全网搜索 | 是 | Mock HTTP 通过 | 未验证 | 是 | UNVERIFIED_EXTERNAL | `ZhihuGlobalSearchProvider` |
| 知乎直答 | 是 | Mock HTTP 通过 | 未验证 | 是 | UNVERIFIED_EXTERNAL | 生成式结果，无底层引用 Evidence |
| 知乎热榜 | 是 | Mock HTTP 通过 | 未验证 | 是 | UNVERIFIED_EXTERNAL | 当前真实 500 问题未在审计中复现/确认解决 |
| 社区提问草稿 | 是 | Fake LLM/DB CI | DeepSeek 路径未单独实测 | 是 | IMPLEMENTED_TESTED | 仅 prompt 脱敏，无确定性 DLP 后检 |
| Discovery Candidate | 是 | 是 | 不适用 | 是 | LIVE_VERIFIED | 人工 ACCEPT 才晋升 Evidence |
| Evidence 快照/hash | 是 | 是 | PG CI | 是 | LIVE_VERIFIED | 外链失效不影响快照 |
| Evidence Verification | 部分 | hash 测试 | 无事实核验 | 部分 | PARTIAL | 校验完整性，不校验事实真伪 |
| 观点冲突检测 | 否 | 否 | 否 | 否 | NOT_IMPLEMENTED | 只有枚举/手工状态 |
| Insight | 是 | 是 | 不适用 | 是 | IMPLEMENTED_TESTED | 人工写入为主，证据关联真实 |
| Business Action | 是 | 是 | PG CI | 是 | IMPLEMENTED_TESTED | 关联 Insight、状态机、revision |
| 自动 Action 推荐 | 否 | 否 | 否 | 否 | NOT_IMPLEMENTED | 当前由用户创建 |
| Communication 生成 | 是 | Mock + DeepSeek基础能力 | 业务链真实生成未单独量化 | 是 | IMPLEMENTED_TESTED | 使用抽取/产品/证据/洞察上下文 |
| 回复版本/恢复/确认 | 是 | 是 | PG CI | 是 | LIVE_VERIFIED | 不可变版本、恢复后另存 |
| 自动发送 | 否 | — | — | 否 | NOT_IMPLEMENTED | 正确保持 MVP 边界 |
| Onboarding/意图首页 | 是 | UI 测试 | 不适用 | 是 | IMPLEMENTED_TESTED | onboarding 状态在 localStorage |
| Audit Log | 是 | 是 | PG CI | 无查询页 | PARTIAL | 写入完成，用户端查询未完成 |
| Auth/Tenant | 文档 | 否 | 否 | 否 | NOT_IMPLEMENTED | 不得公网暴露 |
| 全栈 Demo 部署 | 是 | CI/build | 本机有旧实例 | 是 | PARTIAL | 需将运行实例对齐 `6f3bb0a` |
| 备份/恢复/监控 | 否 | 否 | 否 | 否 | NOT_IMPLEMENTED | 比赛后生产化工作 |

## 成熟度摘要

- 数据基础和人工可控链路：成熟。
- 外部知乎能力：代码成熟度高于运行证据成熟度。
- AI 决策：结构化抽取和生成成熟，研究规划/核验/决策仍不成熟。
- 比赛演示：可展示，但必须先消除部署版本漂移并完成一次真实小样本验证。

