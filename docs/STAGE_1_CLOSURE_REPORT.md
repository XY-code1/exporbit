# Exporbit 阶段 1（Inquiry Foundation）收口报告

- 日期：2026-11-30
- 范围：`docs/NEXT_SPRINT_PLAN.md` Workstream A（A1–A6）与阶段 1 补充任务
- 结论：**阶段 1 技术任务已完成，测试全绿**
- 口径：本报告只记录已实际运行、可复核的结果。未运行的内容不因本文档视为可用。

## 1. 任务完成情况

| 任务 | 状态 | 关键实现 |
|---|---|---|
| A1 测试口径 | 完成 | `REQUIRE_TEST_DB=1` 严格模式；CI 以 `postgres:16-alpine` 运行并在出现 skipped 时失败 |
| A2 人工编辑保护 | 完成 | `domains/extraction/projection.py` 按 `origin` 而非 `status` 保护；接入真实抽取路径 |
| A3 审计日志 | 完成 | 迁移 `0008`、`domains/audit/`；与业务同事务写入 |
| A4 字段级编辑与并发 | 完成 | `PATCH /inquiries/{id}` 支持 `extracted_fields`；`If-Match`/428/409；前端 `FieldEditor` |
| A5 文件失败重试 | 完成 | `POST /inquiry-files/{id}/reparse`、`GET /inquiries/failed-files` |
| A6 端到端测试 | 完成 | `tests/test_end_to_end_flow.py` 覆盖完整链路 |
| Snapshot 服务端聚合 | 完成 | `GET /inquiries/{id}/snapshot` |
| 询盘列表游标分页 | 完成 | keyset 游标 + `id` 兜底；畸形游标返回 422 |
| 前后端统一上传限制 | 完成 | `GET /inquiries/upload-limits` |
| Evidence 编辑/删除、Insight 更新 | 完成 | 快照不可变；被引用证据拒绝删除；洞察更新带 revision 保护 |

## 2. 实测结果

| 项目 | 结果 |
|---|---|
| 迁移链 | `0001 → 0008`，head `20261130_0008`，在全新库上升级成功 |
| 后端全量（严格模式，已迁移库） | **198 passed / 0 skipped** |
| 原型 `test:ui` | **21 passed** |
| 原型 `test:extractions` | **9 passed** |
| 原型 `test:sites` | **4 passed** |
| 原型 `npm run build` | 成功 |

新增后端测试文件：`test_audit_log.py`（6）、`test_inquiry_field_edit.py`（8）、`test_file_reparse.py`（6）、`test_inquiry_pagination.py`（6）、`test_evidence_writes.py`（7）、`test_end_to_end_flow.py`（3）。

## 3. 关键设计取舍

### 3.1 审计必须与业务同事务

`AuditRecorder` 刻意不提供 `commit()`：事务由调用方持有，因此业务写入与审计行要么都落库、要么都回滚。`test_audit_log.py` 中有一条用例显式回滚后断言审计行不存在，防止"业务成功但审计丢失"。

`audit_logs.inquiry_id` 使用 `ON DELETE SET NULL` 而非 `CASCADE`：审计应当比被审计对象活得更久，删除询盘不得抹掉其历史。

### 3.2 人工字段保护以 `origin` 为准

模型本身会输出 `CONFIRMED`，若按 `status` 判断保护，AI 首轮写入即会把字段永久冻结。因此持久化字段记录 `origin`（`AI` / `HUMAN`），只有 `HUMAN` 且有值的字段不可被 AI 覆盖。

### 3.3 证据快照不可编辑

`PATCH /evidence/{id}` 只允许修改 `title`、`credibility_status`、`usage_note`、`availability_status`。`captured_text` 与 `content_hash` 是"来源究竟说了什么"的证明，一旦可改，`snapshot_verified` 就失去意义。需要更新内容时应重新采集。

### 3.4 删除被引用证据直接拒绝

`insight_evidence` 外键为 `ON DELETE RESTRICT`。删除被洞察引用的证据会破坏溯源链，因此返回 409 并列出阻塞的洞察 ID，而不是静默失败或级联删除。

### 3.5 重试语义区分"动作失败"与"内容不可解析"

- 无 blob（如 `FILE_TOO_LARGE`）→ 409 `FILE_NOT_RETRYABLE`，因为没有可重试的原始数据。
- 已成功 → 409 `FILE_ALREADY_PARSED`。
- 有 blob 但内容仍解析失败 → 200 + `parse_status=FAILED` + 具体错误码。重试动作完成了，失败原因在内容本身。

原始文件与 `sha256` 在重试过程中从不重写。

### 3.6 分页需要 `id` 兜底

`updated_at` 不唯一。仅按时间戳分页时，同一时刻的多行会在翻页时被跳过或重复。排序键与游标都包含 `id`，并有专门用例把全部行的 `updated_at` 改成同一值来验证。

## 4. 已知限制

- `actor_id` 目前是固定的本地用户（`local-user` / `ai`），因为尚无认证子系统。接入租户与登录后应替换为真实主体。
- Snapshot 的产品维度仅投影 `products[0]`；多产品完整信息仍在不可变的 `inquiry_extractions` 记录中。
- 审计只有写入与按询盘读取，尚无面向用户的审计查询端点。
- CI 工作流尚未由 GitHub runner 实际执行过。
- 前端仍是 `prototype/`（JSX，非 TypeScript），与 `README` 第 7 章宣称的 React+TS+Tailwind+shadcn 技术栈仍有差距；本轮未做前端重构。

## 5. 不在本轮范围

知乎 LIVE 接入（维持 NO-GO）、Product Intelligence 业务能力、微服务、Redis/Celery、LangGraph、前端技术栈迁移、生产部署与监控。
