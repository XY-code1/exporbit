# Zhihu Integration Audit

基线：`origin/main` @ `6f3bb0a`。本审计未使用 Access Secret，未消耗真实 API 配额。

## 1. 能力分级

| 能力 | A 代码 | B 自动测试 | C 模拟 HTTP | D 真实账号/API | E 前端业务流 |
|---|---:|---:|---:|---:|---:|
| 站内搜索 | 是 | 是 | 是 | **未验证** | 是 |
| 全网搜索 | 是 | 是 | 是 | **未验证** | 是 |
| 知乎直答 | 是 | 是 | 是 | **未验证** | 是 |
| 热榜 | 是 | 是 | 是 | **未验证** | 是 |
| 社区提问草稿 | 是 | 是 | Fake LLM | DeepSeek 专项未验证 | 是 |
| 多结果搜索 | 是 | 是 | 是 | **未验证** | 是 |
| Candidate 持久化 | 是 | 是 | Provider fixture | 不依赖外部 | 是 |
| Candidate → Evidence | 是 | 是 | 不适用 | 不适用 | 是 |

本地专项测试结果：13 passed，4 个 DB API 用例因审计 worktree 无可达测试库跳过；最新 GitHub CI 在 PostgreSQL 严格模式为 283 passed/0 skipped。

## 2. 代码事实

- `backend/app/providers/knowledge/zhihu.py:45-47` 定义站内、全网、直答路径。
- `zhihu.py:147-196` 支持 `fetch_many`，站内返回最多 5 条；`research_service.py:230-245` 会优先调用它。
- `research_service.py:198` 使用 `asyncio.gather` 隔离并行 Provider；失败写入 provider outcome，可形成 PARTIAL_SUCCESS。
- `research_service.py:422-473` 要求用户接受 candidate 后才创建 Evidence。
- `zhihu.py:316-326` 的直答结果 `canonical_url=None`，只保存综合文本和模型名，不能独立追到直答使用的原始资料。
- `zhihu_hot.py:50-99` 对 429/5xx/连接失败有重试和错误映射；`api/knowledge.py:19-27` 将 Provider 错误映射为 503。
- `zhihu_question_service.py:23-30` 用 prompt 强制脱敏；但输出后没有确定性的邮箱、公司名、数量等 DLP 校验。

## 3. 关键问题回答

### 知乎 API 是否真正可用？

**未验证。** 有官方形态适配代码、配置项、mock tests 和前端入口，但仓库没有可复核的真实请求结果、时间、quota、响应 hash 或录屏。本次遵守约束没有调用真实 API。

### 热榜 500 是否解决？

**代码能受控处理 500，但真实问题是否解决未验证。** 500 会有限重试后映射为 503，不会伪装成功；没有真实环境成功样本可证明服务端问题消失。

### 多结果搜索是否正常？

MockTransport 已验证一源多结果及候选元数据；真实 API 返回多结果未验证。

### 搜索结果是否进入 Evidence？

不会自动进入。搜索结果先进入 `discovery_candidates`，人工 ACCEPT 后完整快照/hash 晋升为 Evidence。这是正确的 Human-in-the-loop 设计。

### 搜索结果是否参与业务分析？

Evidence 可被人工选入 Insight 和 Communication 上下文；系统没有自动 synthesis 把搜索结果转成 Insight，因此是“可参与”，不是“自动参与”。

### 直答引用是否独立？

否。直答只有生成内容，没有底层引用列表和 canonical URL。它最多应作为 `NEEDS_CONFIRMATION` 的生成式线索，不能当官方事实。

### 社区提问是否由缺口生成？

是。服务读取最新成功 Extraction 的 missing fields/clarification questions，并排除知乎 Evidence 的重复引用。用户可查看、复制、跳转发布；当前前端未提供草稿正文的内联编辑框，用户可复制后编辑，但“站内审核修改”不完整。

### Provider 关闭后核心流程是否继续？

是。研究 Provider 有逐源结果和部分成功；Inquiry、Product、Action、Communication 不以知乎为硬依赖。前端关闭 LIVE 时可切到 DEMO。

## 4. 安全与配额

- Secret 只从服务端设置读取，未发现前端泄露路径。
- `health()` 不主动消耗搜索额度。
- 没有业务级缓存、每日预算计数、熔断器或后台 quota 面板；热榜每次打开可能重复消耗额度。
- Retry 对 Retry-After 的支持在搜索 Provider 有限，热榜只使用指数退避。
- 建议比赛演示只做固定小样本、预检查 quota，并保留 DEMO 降级。

## 5. 必须修复/验证的顺序

1. 用真实账号各执行一次站内、全网、直答、热榜，记录脱敏响应、状态、延迟、quota 前后变化。
2. 让直答返回/解析引用，或明确降级为“未核实 AI 综合线索”，禁止 CONFIRMED。
3. 为提问草稿增加输出后确定性脱敏检查；命中客户名/邮箱/数量则拒绝返回并提示人工处理。
4. 热榜加短 TTL 缓存，避免页面刷新重复耗额。
5. 修正文档矛盾：历史 NO-GO 保留为历史，但当前状态文档不能同时声称“未实现”和“LIVE”。

