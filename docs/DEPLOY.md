# Exporbit 部署与演示（比赛用）

目标：一个**公网可访问、可操作**的 Demo，打开就能看到一条完整故事线。

## 1. 一键本地全栈（Docker）

```bash
# 在仓库根目录，把密钥放进 .env（不要提交）
cp .env.example .env
# 编辑 .env：DEEPSEEK_API_KEY=...  ZHIHU_ACCESS_SECRET=...

docker compose up --build
```

- 前端与 API 同源：**http://localhost:8010**
- postgres 在内部网络，不对外暴露端口
- `SEED_DEMO_DATA=true`（默认）会在启动时写入一条固定演示询盘
- 迁移在启动时自动执行（`alembic upgrade head`）

验证：

```bash
curl http://127.0.0.1:8010/health          # {"status":"ok","database":"connected"}
curl -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8010/   # 200（前端页面）
```

## 2. 发到公网

镜像已经是「前端 + API + 迁移」一体，任何能跑 Docker 的平台都可以。

**方案 A：Render / Railway（最省事）**
- 新建 Web Service → 选择本仓库 → Dockerfile 路径填 `backend/Dockerfile`
- 环境变量：`DATABASE_URL`（用平台自带的 Postgres）、`DEEPSEEK_API_KEY`、`ZHIHU_ACCESS_SECRET`、`SEED_DEMO_DATA=true`
- 端口：`8010`

**方案 B：VPS / 腾讯轻量（湾区网络友好）**
```bash
scp 或直接 git clone 到服务器
docker compose up -d --build
# 反代/安全组放行 8010，或加一层 Caddy/nginx 上 HTTPS
```

**方案 C：单容器 + 托管 Postgres**（本地起库、云上跑应用）
```bash
docker build -f backend/Dockerfile -t exporbit .
docker run -d -p 8010:8010 \
  -e DATABASE_URL=postgresql+psycopg://user:pass@host:5432/exporbit \
  -e DEEPSEEK_API_KEY=... -e ZHIHU_ACCESS_SECRET=... \
  -e SEED_DEMO_DATA=true exporbit
```

## 3. 演示数据

`SEED_DEMO_DATA=true` 或 `python -m scripts.seed_demo` 会写入（幂等）：

一封德国 Nordlicht GmbH 的 ANC 耳机询盘 → 结构化提取 → 一条知乎证据（标注为演示内容）→ 洞察 → 建议行动。

打开页面后：业务概览看提取 → 知识研究跑一次研究（可切到真实知乎源）→ 证据抽屉看溯源 → 商务回复生成草稿 → 右侧「下一步」看行动。

> 演示用的证据标题含「合成示例，演示用」，不冒充实时结果；真实演示请打开「知乎实时搜索（LIVE）」开关并配好 Access Secret。

## 4. 比赛合规检查（提交前）

- [ ] `DEEPSEEK_API_KEY` / `ZHIHU_ACCESS_SECRET` 只在服务端环境变量，**不在**仓库、前端产物、日志、截图、视频里
- [ ] `.env` 已被 `.gitignore` / `.dockerignore` 排除
- [ ] 公网地址可直接打开并完成核心流程
- [ ] 接口失败 / 额度耗尽 / 空数据有真实提示（Provider 隔离 + 稳定错误码）
- [ ] 演示数据有明确标注，不把 Mock 当实时

## 5. 常见问题

| 现象 | 处理 |
|---|---|
| 前端打开白屏 | 看容器日志是否有 `frontend` 目录；确认构建时 `VITE_API_BASE_URL=/api/v1` |
| 迁移失败 | 确认 `DATABASE_URL` 指向的库可连，且 `alembic upgrade head` 能跑通 |
| 研究里知乎来源报 `PROVIDER_AUTH_FAILED` | `ZHIHU_ACCESS_SECRET` 没配或失效 |
| 研究里知乎来源报 `PROVIDER_RATE_LIMITED` | 额度耗尽；`zhihu-cli quota` 查余额，或改用 DEMO 源 |
