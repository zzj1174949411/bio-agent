from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BIOAGENT_", env_file=".env", extra="ignore")

    llm_provider: Literal["deepseek", "ollama"] = "deepseek"
    deepseek_api_key: SecretStr | None = None
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-v4-flash"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:8b"
    api_base_url: str = "http://localhost:8000"
    runs_dir: Path = Path("runs")
    data_dir: Path = Path("data")
    checkpoint_db: Path = Path("checkpoints.sqlite")
    workbench_db: Path = Path("data/workbench.sqlite")
    harness_v2: bool = True
    knowledge_dir: Path | None = None
    knowledge_models_dir: Path = Path("data/knowledge-models")
    knowledge_embedding_models_dir: Path = Path("data/embedding-models")
    knowledge_parse_timeout_seconds: float = Field(default=600, gt=0, allow_inf_nan=False)
    knowledge_memory_bytes: int = Field(default=4 * 1024**3, gt=0)
    skill_root: Path = Path(".bioagent/skills")
    deploy_mode: Literal["local", "server"] = "local"
    local_allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
    allowed_hosts: tuple[str, ...] = ()
    local_dev_origin: str | None = None
    redis_url: str | None = None
    worker_concurrency: int = Field(default=1, ge=1, le=4)
    session_ttl_seconds: int = Field(default=8 * 3600, gt=0)
    cookie_secure: bool = False
    trust_proxy_headers: bool = False
    bootstrap_admin_username: str | None = None
    bootstrap_admin_password: SecretStr | None = None
    rscript: str = "Rscript"

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def parse_allowed_hosts(cls, value: object) -> tuple[str, ...]:
        if value is None or value == "":
            return ()
        if isinstance(value, str):
            return tuple(part.strip() for part in value.split(",") if part.strip())
        if isinstance(value, (list, tuple)):
            return tuple(str(part).strip() for part in value if str(part).strip())
        raise ValueError("allowed_hosts must be a comma-separated string or sequence of hostnames")

    @property
    def effective_allowed_hosts(self) -> tuple[str, ...]:
        if self.deploy_mode == "server":
            merged: list[str] = list(self.local_allowed_hosts)
            for host in self.allowed_hosts:
                if host not in merged:
                    merged.append(host)
            return tuple(merged)
        return self.local_allowed_hosts

    # GEO resource limits are server policy, never values supplied by a model or URL.
    geo_max_file_bytes: int = 100 * 1024 * 1024
    geo_max_total_bytes: int = 300 * 1024 * 1024
    geo_max_expanded_bytes: int = 200 * 1024 * 1024
    geo_max_archive_files: int = 1
    geo_connect_timeout_seconds: float = 10.0
    geo_read_timeout_seconds: float = 30.0
    geo_download_timeout_seconds: float = 300.0
    geo_disk_reserve_bytes: int = 400 * 1024 * 1024
    geo_requests_per_second: float = 2.0
    geo_max_retries: int = 2
    geo_max_redirects: int = 3

    @field_validator("local_dev_origin")
    @classmethod
    def local_vite_origin(cls, value: str | None) -> str | None:
        if value is None:
            return None
        url = urlsplit(value)
        if (
            url.scheme != "http"
            or url.hostname not in {"localhost", "127.0.0.1", "::1"}
            or url.port != 5173
            or url.path
            or url.query
            or url.fragment
            or url.username is not None
            or value != f"http://{url.netloc}"
        ):
            raise ValueError("local_dev_origin must be an exact local Vite origin on port 5173")
        return value
