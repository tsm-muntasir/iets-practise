"""Application settings, loaded from environment variables (and .env in development only).

Secrets are `SecretStr` so they are not printed by accident. Production-like environments
refuse to start with unsafe values (see `_check_environment`).
"""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AppEnv = Literal["development", "test", "staging", "production"]
DEV_SECRET_MARKER = "change-me"  # noqa: S105  (a marker used to detect unsafe config, not a secret)
CURRENT_TERMS_VERSION = "2026-12-draft"
MINIMUM_AGE = 16


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: AppEnv = "development"
    app_name: str = "SpeakMaster AI"
    log_level: str = "INFO"
    json_logs: bool = True

    # Data stores
    database_url: str = "postgresql+asyncpg://speakmaster:speakmaster@localhost:5432/speakmaster"
    redis_url: str = "redis://localhost:6379/0"

    # URLs and CORS
    frontend_url: str = "http://localhost:5173"
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    trusted_proxy_count: int = 0  # number of reverse proxies in front of the app (Nginx = 1)

    # Authentication
    # Development default only. Staging and production refuse to start with it (see _check_environment).
    secret_key: SecretStr = SecretStr(f"{DEV_SECRET_MARKER}-dev-only-secret-key-0123456789abcdef")  # noqa: S105
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    email_token_hours: int = 24
    reset_token_minutes: int = 60
    cookie_secure: bool = False
    cookie_domain: str | None = None
    refresh_cookie_name: str = "sm_refresh"

    # Google OAuth (authorization code flow with PKCE)
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_redirect_uri: str | None = None

    # Support inbox for the contact form. Leave empty to switch the contact form off.
    support_email: str | None = None
    # Days between a deletion request and the permanent deletion. Provisional, pending legal review.
    deletion_grace_days: int = 14
    # Payments are not available yet. Pricing pages read this to say so honestly.
    payments_enabled: bool = False
    stripe_secret_key: SecretStr | None = None
    stripe_webhook_secret: SecretStr | None = None
    # Days a learner keeps their plan after a failed renewal payment. Provisional.
    payment_grace_days: int = 5

    # Email
    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "SpeakMaster AI <no-reply@localhost>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = True

    # Rate limits: (attempts, window seconds)
    rl_login_ip: tuple[int, int] = (30, 600)
    rl_login_account: tuple[int, int] = (6, 900)
    rl_register_ip: tuple[int, int] = (10, 3600)
    rl_email_flow_ip: tuple[int, int] = (10, 3600)
    rl_email_flow_account: tuple[int, int] = (3, 3600)
    rl_api_user: tuple[int, int] = (300, 60)
    rl_account_actions: tuple[int, int] = (5, 3600)  # password change, deletion request
    rl_export_user: tuple[int, int] = (3, 3600)
    rl_contact_ip: tuple[int, int] = (5, 3600)
    rl_webhook_ip: tuple[int, int] = (600, 60)  # per sender address; the signature is the real check
    rl_tutor_speech: tuple[int, int] = (120, 3600)  # tutor replies read aloud, per learner

    # Provider selection (see docs/PROVIDERS.md). "none" disables a capability.
    llm_provider: str = "none"
    # Optional second provider, tried only when the first is unavailable. "none" disables it.
    llm_fallback_provider: str = "none"
    stt_provider: str = "none"
    tts_provider: str = "none"
    pronunciation_provider: str = "none"
    openai_api_key: SecretStr | None = None
    openai_model_fast: str | None = None
    openai_model_quality: str | None = None
    openai_tts_model: str | None = None
    openai_tts_voice: str | None = None
    deepgram_api_key: SecretStr | None = None
    deepgram_model: str | None = None
    azure_speech_key: SecretStr | None = None
    azure_speech_region: str | None = None
    ai_max_retries: int = 2
    ai_timeout_seconds: float = 30.0

    # Recording storage (see docs/DEPLOYMENT.md). "local" keeps files on a mounted volume of this machine,
    # which needs backups and suits one server. "s3" works with Amazon S3 or any S3-compatible service.
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: str = "./.storage"
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    # Largest audio upload accepted for one answer. A 2 minute browser recording is well under 2 MB.
    max_audio_bytes: int = 25_000_000

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> object:
        """Accept a comma-separated list or a JSON array."""
        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                return json.loads(text)
            return [item.strip() for item in text.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _check_environment(self) -> "Settings":
        if self.app_env in ("staging", "production"):
            problems: list[str] = []
            secret = self.secret_key.get_secret_value()
            if DEV_SECRET_MARKER in secret or len(secret) < 32:
                problems.append("SECRET_KEY must be a random value of at least 32 characters")
            if not self.cookie_secure:
                problems.append("COOKIE_SECURE must be true")
            if self.email_backend == "console":
                problems.append("EMAIL_BACKEND=console would write reset links to logs")
            if "*" in self.cors_origins:
                problems.append("CORS_ORIGINS must not contain '*'")
            if not self.frontend_url.startswith("https://"):
                problems.append("FRONTEND_URL must use https")
            if any(
                p == "dev-fallback"
                for p in (
                    self.llm_provider,
                    self.llm_fallback_provider,
                    self.stt_provider,
                    self.tts_provider,
                    self.pronunciation_provider,
                )
            ):
                problems.append("dev-fallback providers are not allowed")
            if problems:
                raise ValueError(f"Unsafe {self.app_env} configuration: " + "; ".join(problems))
        return self

    @property
    def is_production_like(self) -> bool:
        return self.app_env in ("staging", "production")

    def provider_settings(self) -> dict[str, str | None]:
        """Flat mapping used by app.core.provider_status. Values are used only to test presence."""

        def secret(value: SecretStr | None) -> str | None:
            return value.get_secret_value() if value else None

        return {
            "LLM_PROVIDER": self.llm_provider,
            "LLM_FALLBACK_PROVIDER": self.llm_fallback_provider,
            "STT_PROVIDER": self.stt_provider,
            "TTS_PROVIDER": self.tts_provider,
            "PRONUNCIATION_PROVIDER": self.pronunciation_provider,
            "OPENAI_API_KEY": secret(self.openai_api_key),
            "OPENAI_MODEL_FAST": self.openai_model_fast,
            "OPENAI_MODEL_QUALITY": self.openai_model_quality,
            "OPENAI_TTS_MODEL": self.openai_tts_model,
            "OPENAI_TTS_VOICE": self.openai_tts_voice,
            "DEEPGRAM_API_KEY": secret(self.deepgram_api_key),
            "DEEPGRAM_MODEL": self.deepgram_model,
            "AZURE_SPEECH_KEY": secret(self.azure_speech_key),
            "AZURE_SPEECH_REGION": self.azure_speech_region,
        }


@lru_cache
def get_settings() -> Settings:
    return Settings()
