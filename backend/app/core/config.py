"""Application configuration and startup validation."""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
_PLACEHOLDER_PREFIXES = ("your_", "replace_", "changeme", "example_")


def is_real_secret(value: str | None) -> bool:
    """Return True only when a secret is non-empty and not an obvious placeholder."""
    if not value:
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    lowered = cleaned.lower()
    return not any(lowered.startswith(prefix) for prefix in _PLACEHOLDER_PREFIXES)


class Settings(BaseSettings):
    """Environment-driven application settings."""

    model_config = SettingsConfigDict(
        env_file=(str(_BACKEND_ENV_FILE), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "proofstack-ai-backend"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    execution_mode: Literal["demo", "live"] = "demo"
    log_level: str = "INFO"

    cors_allowed_origins: str = Field(default="http://localhost:3000")
    database_url: str | None = Field(default=None)
    dev_database_url: str = "sqlite:///./data/proofstack_dev.db"
    dev_workspace_id: str = "dev-workspace"

    upload_storage_dir: str = "./data/uploads"
    max_upload_size_bytes: int = 10 * 1024 * 1024

    llm_provider: Literal["none", "gemini", "openai", "anthropic"] = "none"
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_fallback_model: str | None = "gemini-2.5-flash"
    gemini_api_key: str | None = Field(default=None, repr=False)
    openai_api_key: str | None = Field(default=None, repr=False)
    anthropic_api_key: str | None = Field(default=None, repr=False)

    irys_integration_mode: Literal["unconfigured", "python_pkg", "mcp_stdio", "cli"] = "unconfigured"
    irys_blackboard_dir: str = "./.blackboard"
    irys_mcp_server_path: str | None = None

    # Irys Datachain Upload & Verification (backend-only signer)
    irys_enabled: bool = False
    irys_network: Literal["devnet", "mainnet"] = "devnet"
    irys_token: str = "ethereum"
    irys_rpc_url: str | None = Field(default=None, repr=False)
    irys_signer_private_key: str | None = Field(default=None, repr=False)
    irys_gateway_url: str = "https://gateway.irys.xyz"
    irys_upload_max_bytes: int = 1024 * 1024
    irys_upload_timeout_seconds: float = 30.0
    irys_verify_readback: bool = True
    irys_allow_mainnet: bool = False
    irys_use_mock: bool = False

    # Phase 5.1 Authentication & Guest Isolation
    auth_secret_key: str | None = Field(default=None, repr=False)
    auth_token_ttl_minutes: int = 120
    guest_session_ttl_minutes: int = 240
    guest_max_sessions: int = 10
    guest_max_sources: int = 25
    auth_issuer: str = "proofstack-ai"
    auth_audience: str = "proofstack-api"

    # Phase 5.1 Persistent Object Storage
    storage_backend: Literal["local", "s3"] = "local"
    s3_bucket_name: str | None = None
    s3_region: str = "auto"
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = Field(default=None, repr=False)
    s3_secret_access_key: str | None = Field(default=None, repr=False)

    # Phase 5.1 Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = 60
    rate_limit_guest_per_window: int = 15
    rate_limit_auth_per_window: int = 30
    rate_limit_mutation_per_window: int = 60

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        origins = [o.strip() for o in value.split(",") if o.strip()]
        if not origins:
            raise ValueError("CORS_ALLOWED_ORIGINS must contain at least one valid origin.")
        for origin in origins:
            if origin == "*":
                raise ValueError("Wildcard '*' is not permitted in CORS_ALLOWED_ORIGINS.")
            parsed = urlparse(origin)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError(f"Invalid CORS origin: {origin}")
        return ",".join(origins)

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def effective_database_url(self) -> str:
        """Return configured PostgreSQL URL, or local SQLite dev DB when unset."""
        if self.database_url and self.database_url.strip():
            return self.database_url.strip()
        return self.dev_database_url

    def irys_signer_configured(self) -> bool:
        return is_real_secret(self.irys_signer_private_key)

    def active_llm_key_configured(self) -> bool:
        if self.llm_provider == "gemini":
            return is_real_secret(self.gemini_api_key)
        if self.llm_provider == "openai":
            return is_real_secret(self.openai_api_key)
        if self.llm_provider == "anthropic":
            return is_real_secret(self.anthropic_api_key)
        return any(
            is_real_secret(k)
            for k in (self.gemini_api_key, self.openai_api_key, self.anthropic_api_key)
        )

    def validate_runtime(self) -> tuple[bool, list[str]]:
        """Validate cross-field configuration rules without exposing secrets."""
        issues: list[str] = []
        if self.execution_mode == "live" and not self.active_llm_key_configured():
            issues.append(
                "EXECUTION_MODE=live requires a valid LLM provider API key."
            )
        if self.database_url:
            parsed = urlparse(self.database_url)
            if not parsed.scheme.startswith("postgresql"):
                issues.append(
                    "DATABASE_URL must use a PostgreSQL-compatible scheme (postgresql+psycopg:// or postgresql://)."
                )
        if self.app_env == "production":
            if not self.database_url or not self.database_url.strip():
                issues.append(
                    "APP_ENV=production requires a persistent PostgreSQL DATABASE_URL."
                )
            if not is_real_secret(self.auth_secret_key) or len((self.auth_secret_key or "").strip()) < 16:
                issues.append(
                    "APP_ENV=production requires AUTH_SECRET_KEY (at least 16 characters)."
                )
            if self.storage_backend != "s3":
                issues.append(
                    "APP_ENV=production requires STORAGE_BACKEND=s3 (ephemeral local disk is unsafe in production)."
                )
            elif not (
                self.s3_bucket_name
                and is_real_secret(self.s3_access_key_id)
                and is_real_secret(self.s3_secret_access_key)
            ):
                issues.append(
                    "STORAGE_BACKEND=s3 requires S3_BUCKET_NAME, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY."
                )
            elif self.s3_endpoint_url and self.s3_endpoint_url.strip():
                ep = self.s3_endpoint_url.strip()
                ep_parsed = urlparse(ep)
                if (
                    any(ch.isspace() for ch in ep)
                    or ep_parsed.scheme.lower() != "https"
                    or not ep_parsed.hostname
                    or ep_parsed.username is not None
                    or ep_parsed.password is not None
                ):
                    issues.append(
                        "S3_ENDPOINT_URL must be a valid https:// URL without whitespace or embedded credentials."
                    )
            if any("localhost" in o or "127.0.0.1" in o for o in self.cors_origins_list):
                issues.append(
                    "APP_ENV=production should not include localhost in CORS_ALLOWED_ORIGINS."
                )
        return len(issues) == 0, issues


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
