from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite+aiosqlite:///yearline.db"
    llm_mode: Literal["fake", "gemini"] = "fake"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_fast_model: str = "gemini-3.1-flash-lite"
    gemini_strong_model: str = "gemini-3.5-flash"
    origins: list[str] = [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    secure_cookie: bool = False
    render_external_url: str | None = None
    gemini_hourly_call_limit: int = Field(default=0, ge=0)
    ttl_hours: int = Field(default=24, ge=1)
    token_budget: int = Field(default=250000, ge=1)
    requests_per_minute: int = Field(default=120, ge=1)
    max_records: int = Field(default=2000, ge=1, le=10000)


class Problem(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.status = status
