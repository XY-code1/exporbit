# 知乎 LIVE Provider 决策（S3 黑客松）

- 日期：2026-12-01
- 状态：**GO（LIVE）**，取代 2026-11-18 的 NO-GO
- 取代：`docs/ZHIHU_PROVIDER_DECISION.md`（该文件保留为历史记录）
- 触发事件：知乎黑客松 S3 · 湾区共创季（`https://hackathon-s3.event.zhihu.com/`）提供官方开放能力

## 1. 为什么改判

原 NO-GO 的依据是「没有已确认的授权渠道」「公开稳定的获取方式未验证」「条款/限流/字段无运行证据」。这些前提**已经改变**：

| 原判定依据 | 现在 |
|---|---|
| 无官方 API / 授权 | 知乎数据开放平台（`https://developer.zhihu.com/`）提供 Access Secret + HTTP API |
| 无字段/限流/失败模式证据 | 官方协议文档与 CLI（`zhihu-cli` v0.7.5）给出字段、错误码、额度与限制 |
| 无引用/保留条款 | 平台条款与「提交前检查」明确：不得入库密钥、不得批量爬取、需保留来源链接 |

**授权范围**：Access Secret 由参赛账号在[个人中心](https://developer.zhihu.com/profile)申请，仅服务端使用。

## 2. 接入的能力

按「单源故障隔离」原则，新增两个真实 Provider：

| Provider code | 接口 | 来源类别 | 用途 |
|---|---|---|---|
| `zhihu_live` | `GET /api/v1/content/zhihu_search` | `ZHIHU` | 社区经验、买家习惯、合规讨论 |
| `global_search` | `GET /api/v1/content/global_search` | `OVERSEAS` | 海外公开资料、官方合规信息 |

两者共用 Bearer 鉴权（`Authorization` + `X-Request-Timestamp`）、统一错误映射与指数退避重试，规范化为既有 `KnowledgeProvider` / `SourceDocument` 契约，输出进入 **discovery candidate → 人工确认 → evidence** 的既有闸门。

未接入（保持 PLANNED）：知乎直答（`zhihu_direct_answer`）、热榜、问题发现。它们已在 Provider 注册表登记为未实现，不会执行。

## 3. 仍然生效的边界

- DEMO 与 LIVE 继续用机器字段 `is_demo` + `provider_mode` 区分，UI 明示。
- Access Secret 只在服务端 `.env`，**绝不**进入日志、错误信息、前端响应或仓库。
- Provider 失败只影响该源，研究记为 `PARTIAL_SUCCESS`，不伪装成整体成功。
- 搜索无结果记为 `PROVIDER_NOT_FOUND`，不伪造内容。
- 不做批量爬取、不绕过访问控制。
- 额度按自然日计；`health()` 不发探测请求以避免无谓消耗。

## 4. 代码位置

- 适配器：`backend/app/providers/knowledge/zhihu.py`
- 配置：`ZHIHU_ACCESS_SECRET` / `ZHIHU_BASE_URL` / `ZHIHU_TIMEOUT_SECONDS` / `ZHIHU_MAX_RETRIES`
- 注册表：`fixtures.py`（`zhihu_live`、`global_search` 为 LIVE；`zhihu_direct_answer` 为 PLANNED）
- 研究路由：`RESEARCH_PROVIDERS`（`research_service.py`）
- 测试：`tests/test_zhihu_live_provider.py`（离线 mock，不消耗额度）

## 5. 合规检查对照（赛事「提交前检查」）

| 检查项 | 状态 |
|---|---|
| 密钥不出现在源码/前端/日志/截图/视频 | ✅ 仅 `backend/.env`，`.env.example` 为占位 |
| 接口失败/额度耗尽/空数据有真实提示 | ✅ Provider 隔离 + 稳定错误码 + 前端展示 |
| 使用官方开放能力并说明其作用 | ✅ 本文件 + 计划书待写 |
| 不批量爬取、不绕过访问控制 | ✅ 仅调用官方搜索接口 |

## 6. 未决 / 风险

- Access Secret 需要账号在个人中心申请；未配置时 `zhihu_live` 会以 `PROVIDER_AUTH_FAILED` 显式失败（不静默降级）。
- 免费额度有限，演示前需确认余额（`zhihu-cli quota`）。
- 赛事作品提交后，若继续对外提供服务，需自行承担额度与合规责任。
