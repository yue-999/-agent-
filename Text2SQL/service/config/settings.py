from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    mysql_url: str = Field(..., env="MYSQL_URL")
    deepseek_api_key: str = Field(..., env="DEEPSEEK_API_KEY")
    deepseek_model: str = Field(default="deepseek-chat", env="DEEPSEEK_MODEL")
    deepseek_base_url: str = Field(default="https://api.deepseek.com/v1", env="DEEPSEEK_BASE_URL")
    result_max_rows: int = Field(default=200, env="RESULT_MAX_ROWS")
    request_timeout: float = Field(default=30.0, env="LLM_REQUEST_TIMEOUT")

    class Config:
        env_file = Path(__file__).resolve().parent.parent / ".env"
        env_file_encoding = "utf-8"


@lru_cache(maxsize=1)
def get_settings() -> "Settings":
    return Settings()
