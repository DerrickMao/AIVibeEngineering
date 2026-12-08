from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """运行配置，全部来自环境变量（前缀 PMS_）或 .env 文件。"""

    model_config = SettingsConfigDict(env_prefix="PMS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://pms:pms@localhost:5432/pms"
    # Fernet 密钥，用来加密数据源里的 API Key。丢失后已保存的密钥无法解密。
    secret_key: str
    # 开发时前端跑在别的端口才需要，逗号分隔在环境变量里写成 JSON 数组
    cors_origins: list[str] = []
    # 测试连接的超时（秒）
    test_timeout_sec: float = 20.0


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
