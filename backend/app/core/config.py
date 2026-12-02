from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://exporbit:exporbit_dev@localhost:5432/exporbit"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    file_storage_path: Path = BACKEND_DIR / "uploads"

    # DeepSeek provider (server-side only; key comes from backend/.env and is never returned by the API)
    deepseek_api_key: str | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    deepseek_timeout_seconds: float = 60.0
    deepseek_max_retries: int = 2

    # Zhihu open platform (server-side only; never returned by the API or logged).
    # Apply at https://developer.zhihu.com/profile -> Access Secret.
    zhihu_access_secret: str | None = None
    zhihu_base_url: str = "https://developer.zhihu.com"
    zhihu_timeout_seconds: float = 30.0
    zhihu_max_retries: int = 2
    zhihu_zhida_model: str = "zhida-agent"

    # 演示数据：启动时预置一条完整故事线（比赛评审用）。默认关闭。
    seed_demo_data: bool = False
    # 前端静态目录（Docker 镜像里是 /app/frontend）。为空则用 backend/frontend。
    frontend_static_dir: str | None = None

    # Purpose-scoped extraction defaults (overridable via env)
    extraction_temperature: float = 0.0
    extraction_max_tokens: int = 1500

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
