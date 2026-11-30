# 阶段 2（Product &amp; Customer Intelligence）实施记录

- 日期：2026-11-30
- 范围：`docs/DEVELOPMENT_ROADMAP.md` 阶段 2 —— 产品档案最小字段、五维匹配与人工确认、客户背景与风险信号边界
- 口径：只记录已运行、可复核的结果；未运行的内容不因本文档视为可用

## 1. 起点审计（重要）

阶段 2 并非从零开始。上游 PR #1（`887412d`）已经实现了 Product 侧相当完整的部分，本轮先审计再增量，避免重复造模：

| 已有能力 | 位置 | 结论 |
|---|---|---|
| `products` / `inquiry_product_matches` 表 | 迁移 `0006` | 已可用 |
| 五维定义（规格/MOQ/OEM-ODM/交付/认证） | `product/schemas.py:16` `DIMENSIONS` | 已可用 |
| 三态约束 MATCH/MISMATCH/UNKNOWN | 表级 CheckConstraint + 类型 | 已可用 |
| 保守启发式（缺失值不判 MATCH） | `product_service.py:96` `evaluate_dimensions` | 实现正确 |
| 人工维度编辑 + revision/409 | `product_service.py:364` | 已可用 |
| 人工维度不被覆盖 | 维度内记录 `origin` | 已可用 |
| 产品/匹配 API | `api/products.py` | 已可用 |
| 9 项测试 | `tests/test_products_api.py` | 已通过 |

**因此本轮没有重建产品模型**，只补两个真实缺口（见第 2 节）。

真正的空白在 **Customer Intelligence**：`customers` 表只有 `legal_name` 会被写入，`website` / `country_code` / `profile` 从未填充，没有来源状态、没有风险信号、没有 API。全仓搜索 `risk` 在 `backend/app` 下零命中。

## 2. 本轮交付

### 2.1 Product 侧：补齐两个缺口

1. **匹配会过期。** 维度只在 `add_match` 时计算一次，之后 AI 重新抽取不会刷新。
   新增 `POST /inquiries/{id}/product-matches/{match_id}/reevaluate`，用最新成功抽取重算 AI 维度，并保留 `origin=HUMAN` 的维度。

2. **验收标准未被镀死。** `docs/INQUIRY_WORKSPACE_SPEC.md` D.10 要求"每维只出现三种状态""UNKNOWN 不被自动当作 MATCH"，上游没有专门用例。
   新增 `tests/test_product_matching_dimensions.py`（8 项）显式覆盖。

### 2.2 Customer 侧：新建

| 迁移 | 表 | 说明 |
|---|---|---|
| `20261130_0009` | `customer_profiles` | 按询盘维度保存背景字段、评估状态、同名候选 |
| 同上 | `customer_risk_signals` | 枚举式风险信号，**无分值列** |

同时扩展 `audit_logs` 的动作白名单（新增 4 个客户类动作）。

API：

```
GET    /inquiries/{id}/customer-profile
POST   /inquiries/{id}/customer-profile/investigate
PATCH  /inquiries/{id}/customer-profile           (If-Match 必填)
POST   /inquiries/{id}/customer-profile/risk-signals
PATCH  /inquiries/{id}/customer-profile/risk-signals/{signal_id}
```

## 3. 关键设计取舍

### 3.1 风险不量化

规格 E.1 明确"不制造风险评分"，产品决策第 10 条要求"缺少证据不生成精确风险分数"。因此：

- `customer_risk_signals` **没有 score / probability / confidence 列**。
- 每个信号由 `category`（枚举）+ `severity`（INFO / ATTENTION / HIGH_ATTENTION 三个注意力等级）+ `summary`（可核对的事实陈述）+ `source_category` 构成。
- severity 是排序用的注意力等级，不是概率，也不参与任何加权计算。

测试 `test_no_risk_score_field_is_ever_exposed` 会扫描序列化响应，禁止 `score` / `probability` / `risk_level` 等字段名出现。

### 3.2 "无结果"不等于"无风险"

规格 E.5 的这条要求容易在实现中被悄悄违反。处理方式是把"评估是否执行"和"客户是否有风险"拆成两件事：

| `risk_assessment` | 含义 |
|---|---|
| `UNASSESSED` | 尚未评估（默认值，也是无抽取数据时的结果） |
| `SIGNALS_FOUND` | 本次调查发现信号 |
| `NO_SIGNALS_FOUND` | 本次调查未发现信号 —— UI 必须同时说明这不等于没有风险 |

UI 文案在 `CustomerIntelligence.jsx` 与 `assessmentText()` 中被固定，并有测试断言该措辞存在。

### 3.3 客户自述不是已核实事实

抽取结果里客户提供的公司名/国家常被标为 `CONFIRMED`。`derive_profile_fields` 一律降级为 `NEEDS_CONFIRMATION` 并标注 `source_category=CUSTOMER_INQUIRY` —— 买方自报名称不构成第三方证明（`docs/PROVIDER_DESIGN.md:63`）。

### 3.4 人工判断在重跑后仍然有效

- 字段：`origin=HUMAN` 且有值的字段永不覆盖。
- 风险信号：重跑只删除 `origin=AI` 且 `acknowledgement=OPEN` 的信号。人工新建的、以及已被人工确认（ACKNOWLEDGED）的信号全部保留 —— 否则"我看过了"这个判断会被下次重跑抹掉。

### 3.5 同名主体待选

`entity_candidates` 与 `selected_candidate` 支撑规格 E.8"同名主体并列等待选择"。选定后才把结果回写到 `customers`（这是 `website` / `country_code` 第一次被真正填充的地方）。

## 4. 实测结果

| 项目 | 结果 |
|---|---|
| 迁移链 | `0001 → 0009`，head `20261130_0009` |
| 迁移可回滚 | `0009 → 0008 → 0009` 双向验证通过 |
| 后端全量（严格模式） | **223 passed / 0 skipped** |
| 其中本轮新增 | `test_customer_intelligence.py`（17）、`test_product_matching_dimensions.py`（8） |
| 原型 `test:ui` | **27 passed**（含新增 6 项客户情报用例） |
| 原型 `test:extractions` | 9 passed |
| 原型 `test:sites` | 4 passed |
| 原型 `npm run build` | 成功 |

## 5. 已知限制

- 客户调查目前只消费**本系统已有的抽取结果**，没有接入任何外部企业信息来源（企查查、邓白氏等均为未连接的 connector）。因此 `business_description`、`company_size`、`years_active` 三个字段在无外部来源时恒为 `INSUFFICIENT_DATA`，这是如实反映而非缺陷。
- `derive_risk_signals` 是规则式边界检查（缺字段、意图不明、邮箱域名与官网不一致），不是模型推断。规则少而可解释，是有意为之。
- 无面向用户的审计查询端点，客户类审计只能通过数据库读取。
- 前端仍是 `prototype/`（JSX），未做技术栈迁移。
- 相邻能力（跨询盘趋势、自动观点冲突、产品资料自动补全）按路线图属 P1，本轮未做。

## 6. 不在本轮范围

知乎 LIVE（维持 NO-GO）、Communication 生成质量、生产部署、多用户与租户隔离、微服务、Redis/Celery、LangGraph。
