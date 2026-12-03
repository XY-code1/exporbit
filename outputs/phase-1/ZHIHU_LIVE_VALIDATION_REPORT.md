# Exporbit Phase 1 — 知乎真实 API 验证与数据闭环报告

> 验证日期：2026-12-02（Asia/Shanghai）  
> 工作区：`tradepilot-inquiry-workspace-interaction-design-tradepilot`  
> 结论：**BLOCKED / 未通过 Phase 1 验收，不可进入 Phase 2**

## 1. 环境与版本

| 项目 | 结果 |
| --- | --- |
| Git 分支 | `main` |
| 本机提交 | `6f3bb0a` |
| `origin/main` | `6f3bb0a`，本机已 fast-forward 对齐 |
| 运行后端 | `exporbit-run-backend-1`，Docker healthy，端口 `8010` |
| 运行数据库 | PostgreSQL 16 Alpine，Docker healthy |
| 独立测试数据库 | PostgreSQL 16 Alpine，迁移至 `20261202_0014` |
| 未提交内容保护 | 原有未跟踪文件全部保留；未删除、覆盖或纳入本次修改 |

实施前已读取：

- `outputs/audit/ZHIHU_INTEGRATION_AUDIT.md`
- `outputs/audit/REFACTOR_DECISION.md`
- `docs/PROVIDER_DESIGN.md`

`docs/RELIABILITY_DESIGN.md` 在本机与 `origin/main` 均不存在，因此本次没有把它假装成已读取文档。

## 2. 已定位的实现入口

| 层级 | 文件/入口 |
| --- | --- |
| 知乎站内搜索、全网搜索、直答 Provider | `backend/app/providers/knowledge/zhihu.py` |
| 知乎热榜 Provider | `backend/app/providers/knowledge/zhihu_hot.py` |
| Research Application Service | `backend/app/application/research_service.py` |
| 推荐问题 Service | `backend/app/application/zhihu_question_service.py` |
| 后端 API | `backend/app/api/knowledge.py` |
| 前端 API client | `prototype/src/api/zhihu.js` |
| 前端知识研究入口 | `prototype/src/components/Knowledge.jsx`、`prototype/src/components/ResearchPanel.jsx` |

现有代码已经覆盖四项能力的入口；本次未重新实现 Provider。

## 3. 配置检查与真实调用决策

对以下配置位置只检查“是否存在”，没有打印 Secret 值：

- `backend/.env`
- `exporbit-run/.env`
- `exporbit-run/backend/.env`
- 运行中后端容器的 Settings

结果：`ZHIHU_ACCESS_SECRET` **未配置**。Base URL 已配置，当前超时为 30 秒、重试次数为 2。

依据任务限制，授权不完整时必须停止真实调用。因此本次没有向知乎外部 API 发出请求，也没有记录或伪造配额。

| 能力 | 真实调用次数 | 状态 | 原因 |
| --- | ---: | --- | --- |
| 知乎站内搜索 | 0 | `BLOCKED_NOT_CONFIGURED` | Access Secret 缺失 |
| 全网搜索 | 0 | `BLOCKED_NOT_CONFIGURED` | Access Secret 缺失 |
| 知乎直答 | 0 | `BLOCKED_NOT_CONFIGURED` | Access Secret 缺失 |
| 知乎热榜 | 0 | `BLOCKED_NOT_CONFIGURED` | Access Secret 缺失 |

> 知乎直答的生成文本没有被当作知乎原始回答或 Evidence 原始内容。

## 4. 配置失败路径的真实验证与最小修复

在不触发外部请求的前提下，对本机运行服务执行了一次配置失败验证：

- 请求：`GET http://localhost:8010/api/v1/zhihu/hot-list?limit=1`
- 预期：受控的 Provider 不可用响应
- 实际：HTTP 500
- 根因：`backend/app/api/knowledge.py` 捕获 `KnowledgeProviderError` 后访问不存在的 `exc.message`，再次抛出 `AttributeError`

本次只做了与知乎接入失败处理直接相关的最小修复：

- 使用 `str(exc)` 保留原异常消息，并继续传递错误码和脱敏 details；
- 增加 API 层回归测试，验证 Provider 认证错误映射为 HTTP 503，而不是 500。

未修改数据库表、架构或无关 UI。

## 5. Evidence 数据链验证

目标链路：真实来源 → 原始快照/Hash → Candidate → 人工审核 → Evidence → Inquiry / AnalysisRun。

| 环节 | 本次状态 | 说明 |
| --- | --- | --- |
| 真实知乎来源链接、标题、摘要、获取时间 | 未执行 | 无合法授权，不能取得真实结果 |
| `LIVE` 状态、原始快照、Hash | 未执行 | 不用 Mock 冒充 LIVE |
| Candidate 创建 | 未执行 | 没有真实父来源 |
| 用户审核 | 未执行 | 没有真实 Candidate |
| Evidence 保存 | 未执行 | 没有通过人工审核的真实 Candidate |
| Inquiry / AnalysisRun 关联与追溯 | 未执行 | 数据链未起始 |

现有代码和自动化测试可证明 Candidate/Evidence 机制存在，但这不能替代本阶段要求的真实数据验收，因此不计为通过。

## 6. 失败处理与状态边界

| 场景 | 现有自动化覆盖 | 本次真实外部验证 | 结论 |
| --- | --- | --- | --- |
| API 超时 | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| 配额不足 / 限流 | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| 空结果 | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| HTTP 4xx | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| HTTP 5xx | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| 无效响应 | 有 Provider 测试 | 未执行 | 仅代码/测试覆盖 |
| Provider 未配置 | 有；本次新增 API 映射测试 | 本机配置失败路径已验证 | 修复后返回受控 503 |

`LIVE`、`MOCK`、`UNAVAILABLE` 必须继续严格区分。本次没有把 Mock 结果提升为 LIVE，也没有用 Mock 替代验收。

另发现运行数据库与当前代码存在部署漂移：当前代码将 `zhihu_direct_answer` 定义为 LIVE/enabled，但运行数据库中的既有 Provider Registry 仍为 PLANNED/disabled。现有 seed 逻辑不会更新已存在记录。该问题未在本次扩大修复范围；在恢复真实验证前需要通过受控配置/迁移策略校准。

## 7. 测试结果

| 测试 | 结果 |
| --- | --- |
| 后端 PostgreSQL 严格测试 | **284 passed**，2 warnings，164.92s |
| 前端 extraction tests | **9 passed** |
| 前端 Vitest | **51 passed**（9 files） |
| 前端生产构建 | **通过**，Vite 4602 modules transformed |
| Sites Worker | **4 passed** |
| 最新 GitHub CI（基线提交 `6f3bb0a`） | 成功；基线后端 283 passed、前端 51 passed、Sites 4 passed |

后端测试在独立 PostgreSQL 测试库执行，未使用内存数据库代替。

## 8. 验收结论

| 验收项 | 结果 |
| --- | --- |
| 至少一项真实知乎搜索成功 | **FAIL / BLOCKED** |
| 至少一条真实结果进入 Candidate | **FAIL / BLOCKED** |
| 人工确认后保存为 Evidence | **FAIL / BLOCKED** |
| Evidence 可追溯到原始知乎来源 | **FAIL / BLOCKED** |
| 失败状态正确展示 | **PARTIAL**：配置失败后端映射已修复；真实外部失败未验证 |
| 现有测试全部通过 | **PASS** |
| 完整真实调用记录和报告 | **FAIL**：无授权，因此没有合法真实调用记录 |

**Phase 1 未通过，不建议进入 Phase 2。**

## 9. 遗留问题与恢复路径

1. 在本机/部署环境安全配置合法的 `ZHIHU_ACCESS_SECRET`；不要把 Secret 写入仓库或聊天。
2. 重启后端并确认 Settings 只报告 `secret_configured=true`，不输出 Secret。
3. 校准 Provider Registry 中 `zhihu_direct_answer` 的运行状态与当前代码定义。
4. 按站内搜索、全网搜索、直答、热榜各最多一次执行受控真实调用，记录状态、耗时、错误码与可用配额。
5. 从真实搜索结果完成 Candidate → 人工审核 → Evidence → Inquiry / AnalysisRun 的端到端追溯。
6. 重新执行全部测试并更新本报告，只有七项验收全部满足后再建议进入 Phase 2。

