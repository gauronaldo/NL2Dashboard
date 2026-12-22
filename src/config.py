from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "AI20K Agent"
    app_env: Literal["development", "production", "test"] = "development"
    app_port: int = Field(default=8000, ge=1, le=65535)
    app_host: str = "0.0.0.0"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    cors_origins: str = "http://localhost:3000"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_sender: str = ""
    public_app_url: str = ""

    # LLM — cascade router: mỗi task type một model (bài học cost-management:
    # không đốt model mạnh cho việc classify). Judge PHẢI khác model generator
    # để tránh self-preference bias (bài học team 002 — eval judge riêng).
    llm_provider: Literal["openai", "beeknoee"] = "openai"
    openai_api_key: str = ""
    beeknoee_api_key: str = ""
    beeknoee_base_url: str = "https://platform.beeknoee.com/api/v1"
    model_name: str = "gpt-4o"  # legacy alias cho model_generate
    model_classify: str = "gpt-4o-mini"
    model_generate: str = "gpt-4o"
    model_judge: str = "gpt-4o-mini"
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)

    @property
    def llm_api_key(self) -> str:
        return self.beeknoee_api_key if self.llm_provider == "beeknoee" else self.openai_api_key

    # Runtime tracing: explicit modern flag takes precedence over the legacy flag.
    langsmith_tracing: bool | None = None
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_endpoint: str = "https://api.smith.langchain.com"
    langchain_project: str = "ai20k-agent"

    @property
    def tracing_enabled(self) -> bool:
        return self.langchain_tracing_v2 if self.langsmith_tracing is None else self.langsmith_tracing

    # Agent loop — escape hatch chống loop vô hạn (bài học team 011:
    # luôn phải có một đường tới END dù LLM cứ đòi gọi tool mãi)
    agent_max_iterations: int = Field(default=8, ge=1, le=50)

    # Database
    database_url: str = "sqlite:///./data/app.db"
    workspace_db_path: str = "./data/workspace.sqlite3"
    warehouse_dsn: str = "postgresql://dashboard_reader:local_reader@127.0.0.1:15432/dashboard"
    warehouse_connect_timeout: int = Field(default=10, ge=1, le=30)
    warehouse_max_cost: float = Field(default=50000, gt=0)
    warehouse_timeout_ms: int = Field(default=5000, gt=0)
    source_encryption_key: str = ""
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Vector Store
    chroma_persist_dir: str = "./data/chroma"


@lru_cache
def get_settings() -> Settings:
    return Settings()
