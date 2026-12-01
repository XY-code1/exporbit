"""手动预置演示数据。

用法（在 backend 目录）：
    python -m scripts.seed_demo

也可以用环境变量 SEED_DEMO_DATA=true 让后端启动时自动执行。
"""
import app.main  # noqa: F401  注册全部 SQLAlchemy 模型（FK 解析需要）
from app.bootstrap_demo import run
from app.infrastructure.database import SessionLocal

if __name__ == "__main__":
    run(SessionLocal)
