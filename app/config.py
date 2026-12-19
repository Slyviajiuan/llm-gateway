"""启动期配置：Pydantic Settings，缺关键配置直接 fail-fast。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="GW_",
        extra="ignore",
        case_sensitive=False,
    )

    # 服务
    debug: bool = False
    host: str = "0.0.0.0"
    port: int = 8000

    # 上游 / Mock
    mock_upstream: bool = True
    mock_latency_ms: int = 200
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    vllm_base_url: str = "http://localhost:8001/v1"

    # 缓存
    cache_backend: str = "memory"
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = 300
    semantic_cache_enabled: bool = True
    semantic_threshold: float = 0.95

    # 限流
    rate_limit_backend: str = "memory"
    rate_limit_rpm: int = 120
    rate_limit_burst: int = 20

    # 熔断
    breaker_failure_threshold: int = 5
    breaker_recovery_timeout_seconds: int = 30
    breaker_half_open_max_calls: int = 2

    # 计费 / 存储
    db_backend: str = "memory"
    database_url: str = "sqlite+aiosqlite:///./gateway.db"

    # 鉴权
    api_keys: str = "sk-test-123,sk-test-456"

    # 可观测
    log_level: str = "INFO"
    tracing_enabled: bool = True

    # 配置文件路径
    models_config: str = "configs/models.yaml"
    routing_config: str = "configs/routing.yaml"

    @model_validator(mode="after")
    def check_production_keys(self) -> "Settings":
        if not self.mock_upstream:
            if not self.openai_api_key and not self.anthropic_api_key:
                raise ValueError(
                    "真实上游模式必须配置 GW_OPENAI_API_KEY 或 GW_ANTHROPIC_API_KEY，"
                    "或使用 GW_MOCK_UPSTREAM=true"
                )
        return self

    @property
    def valid_api_keys(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}

    @property
    def models_path(self) -> Path:
        return ROOT / self.models_config

    @property
    def routing_path(self) -> Path:
        return ROOT / self.routing_config


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
