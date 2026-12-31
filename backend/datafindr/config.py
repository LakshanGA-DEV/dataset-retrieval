"""Runtime configuration. Every value can be set with a DATAFINDR_* environment variable."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PACKAGE_DIR = Path(__file__).parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DATAFINDR_", env_file=".env", extra="ignore")

    environment: Literal["development", "production", "test"] = "development"
    database_url: str = "sqlite:///./datafindr.db"
    log_level: str = "INFO"
    static_dir: Path | None = None
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    secure_cookies: bool = False
    # Demonstration mode swaps every remote provider for bundled fixtures and labels the whole UI.
    demo_mode: bool = False

    # Limits
    rate_limit_per_minute: int = 240
    search_limit_per_minute: int = 20
    max_upload_bytes: int = 10 * 1024 * 1024
    worker_concurrency: int = 3
    job_timeout_seconds: int = 300
    job_max_attempts: int = 3

    # Provider HTTP behaviour
    http_timeout_seconds: float = 20.0
    http_max_retries: int = 2
    provider_max_concurrency: int = 4
    provider_result_limit: int = 25
    provider_search_timeout_seconds: float = 60.0
    cache_ttl_seconds: int = 6 * 3600
    catalog_ttl_seconds: int = 24 * 3600
    breaker_failure_threshold: int = 4
    breaker_reset_seconds: float = 60.0

    # Inspection limits
    inspect_max_download_bytes: int = 50 * 1024 * 1024
    inspect_max_expanded_bytes: int = 250 * 1024 * 1024
    inspect_max_ratio: int = 100
    inspect_max_rows: int = 500_000
    inspect_max_columns: int = 2_000
    inspect_memory_bytes: int = 2 * 1024 * 1024 * 1024
    inspect_timeout_seconds: int = 90
    # Hosts files may be downloaded from. A leading dot matches any subdomain.
    download_hosts: Annotated[list[str], NoDecode] = [
        "huggingface.co",
        ".huggingface.co",
        ".hf.co",
        "archive.ics.uci.edu",
        "www.openml.org",
        "openml.org",
        "data.openml.org",
        "zenodo.org",
        "api.worldbank.org",
        "raw.githubusercontent.com",
        "media.githubusercontent.com",
        ".gov",
    ]

    # Retention
    search_retention_days: int = 90
    workspace_retention_days: int = 180

    # Optional language model used to interpret projects (any OpenAI-compatible endpoint)
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    llm_timeout_seconds: float = 30.0
    # Optional static embedding model, needs the "semantic" extra
    embedding_model: str | None = None

    # Provider credentials: the standard names each provider documents also work.
    kaggle_username: str | None = Field(None, validation_alias="KAGGLE_USERNAME")
    kaggle_key: SecretStr | None = Field(None, validation_alias="KAGGLE_KEY")
    kaggle_api_token: SecretStr | None = Field(None, validation_alias="KAGGLE_API_TOKEN")
    hf_token: SecretStr | None = Field(None, validation_alias="HF_TOKEN")
    datagov_api_key: SecretStr | None = Field(None, validation_alias="DATAGOV_API_KEY")

    @field_validator("cors_origins", "download_hosts", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator(
        "llm_base_url",
        "llm_api_key",
        "llm_model",
        "embedding_model",
        "static_dir",
        "kaggle_username",
        "kaggle_key",
        "kaggle_api_token",
        "hf_token",
        "datagov_api_key",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        return None if value == "" else value

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_base_url and self.llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
