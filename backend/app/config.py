from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]

_VALID_ENVIRONMENTS = {"development", "dev", "test", "staging", "production", "prod"}
_WEAK_JWT_PATTERNS = (
    "change-this",
    "change-me",
    "travelmind-local-dev-secret",
    "replace-me",
    "your-secret",
    "changeme",
)
_WEAK_JWT_EXACT = {"secret", "default", "dev-secret", "local-secret", "jwt-secret"}
_WEAK_PG_USERS = {"", "postgres", "travelmind", "admin", "root"}
_WEAK_PG_PASSWORDS = {"", "postgres", "travelmind", "password", "admin", "123456", "changeme"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = "development"
    database_url: str = f"sqlite:///{(ROOT_DIR / 'backend' / 'travelmind.db').as_posix()}"
    auto_create_tables: bool = False
    db_pool_pre_ping: bool = True
    db_pool_size: int = Field(default=5, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_recycle: int = Field(default=1800, ge=60, le=86400)
    db_pool_timeout: int = Field(default=30, ge=1, le=300)
    db_connect_timeout: int = Field(default=5, ge=1, le=60)
    db_ssl_mode: str = ""  # Optional for RDS/managed PG, e.g. 'require', 'verify-full'
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    app_base_url: str = "http://localhost:5173"

    openrouter_api_key: str = ""
    openrouter_model: str = "nvidia/nemotron-3.5-lightning:free"
    openrouter_fallback_models: str = "openrouter/free"

    duffel_api_token: str = ""
    google_maps_api_key: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    origin_verify_secret: str = ""  # Optional shared secret between CloudFront (X-Origin-Verify) and backend

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        env = self.environment.strip().lower() or "development"
        if env not in _VALID_ENVIRONMENTS:
            raise ValueError(f"Unsupported ENVIRONMENT '{self.environment}'.")
        self.environment = env

        secret = self.jwt_secret_key.strip()
        secret_lower = secret.lower()
        if not secret:
            raise ValueError("JWT_SECRET_KEY must be explicitly configured.")
        if len(secret) < 32 or len(set(secret)) < 8:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters with sufficient entropy.")
        if secret_lower in _WEAK_JWT_EXACT or any(p in secret_lower for p in _WEAK_JWT_PATTERNS):
            raise ValueError("JWT_SECRET_KEY cannot use a default or placeholder value.")
        self.jwt_secret_key = secret

        origins = self.cors_origin_list
        if "*" in origins:
            raise ValueError("CORS_ORIGINS cannot include wildcard '*' when allow_credentials=True.")
        if self.is_production:
            if not origins:
                raise ValueError("CORS_ORIGINS must specify at least one allowed origin in production.")
            for origin in origins:
                if not (origin.startswith("https://") or origin.startswith("http://")):
                    raise ValueError(f"Invalid CORS origin '{origin}' in production.")

            parsed_db = urlparse(self.database_url)
            if parsed_db.scheme.split("+")[0] not in {"postgresql", "postgres"}:
                raise ValueError("Production DATABASE_URL must use PostgreSQL.")
            pg_user = (parsed_db.username or "").strip().lower()
            pg_pass = (parsed_db.password or "").strip()
            if (
                pg_user in _WEAK_PG_USERS
                or pg_pass.lower() in _WEAK_PG_PASSWORDS
                or len(pg_pass) < 12
                or pg_user == pg_pass.lower()
            ):
                raise ValueError(
                    "Production PostgreSQL credentials must not use default or weak username/password values."
                )

        return self

    @property
    def is_production(self) -> bool:
        return self.environment in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def fallback_model_list(self) -> list[str]:
        models = [self.openrouter_model.strip()] if self.openrouter_model.strip() else []
        for item in self.openrouter_fallback_models.split(","):
            name = item.strip()
            if name and name not in models:
                models.append(name)
        return models

    @property
    def is_ai_demo_mode(self) -> bool:
        return not bool(self.openrouter_api_key.strip())

    @property
    def is_duffel_demo_mode(self) -> bool:
        return not self.duffel_api_token.strip().startswith("duffel_test_")

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.smtp_host.strip() and self.smtp_from_email.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
