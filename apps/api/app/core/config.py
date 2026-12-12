from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "KRYPTA"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    database_url: str = "sqlite:///./krypta.db"
    jwt_secret: str = "development-only-change-this-secret-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    require_email_verification: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""
    hubspot_redirect_uri: str = "http://localhost:8000/api/v1/integrations/hubspot/callback"
    hubspot_scopes: str = "crm.objects.contacts.read crm.objects.deals.read"
    hubspot_token_encryption_key: str = ""
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/v1/integrations/gmail/callback"
    gmail_scopes: str = "openid email https://www.googleapis.com/auth/gmail.send"
    gmail_token_encryption_key: str = ""
    web_app_url: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file="../../.env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value):
        if isinstance(value, str) and value.startswith(("postgres://", "postgresql://")):
            return value.replace("postgres://", "postgresql+psycopg://", 1).replace(
                "postgresql://", "postgresql+psycopg://", 1
            )
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() == "production":
            if self.jwt_secret == "development-only-change-this-secret-before-deploying" or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a unique random value of at least 32 characters in production")
            if self.access_token_minutes > 30:
                raise ValueError("ACCESS_TOKEN_MINUTES must be 30 or less in production")
            if not self.require_email_verification:
                raise ValueError("REQUIRE_EMAIL_VERIFICATION must be enabled in production")
            if not self.smtp_host or not self.smtp_from_email:
                raise ValueError("SMTP_HOST and SMTP_FROM_EMAIL are required in production for account verification and recovery")
            if not self.smtp_use_tls:
                raise ValueError("SMTP_USE_TLS must be enabled in production")
            if "*" in self.allowed_origins:
                raise ValueError("CORS_ORIGINS cannot contain wildcard origins when credentials are enabled")
            if any(not origin.lower().startswith("https://") for origin in self.allowed_origins):
                raise ValueError("Every production CORS_ORIGINS entry must use HTTPS")
            if not self.web_app_url.lower().startswith("https://"):
                raise ValueError("WEB_APP_URL must use HTTPS in production")
            if self.hubspot_client_secret and not self.hubspot_token_encryption_key:
                raise ValueError("HUBSPOT_TOKEN_ENCRYPTION_KEY is required when HubSpot credentials are configured")
            if self.gmail_client_secret and not self.gmail_token_encryption_key:
                raise ValueError("GMAIL_TOKEN_ENCRYPTION_KEY is required when Gmail credentials are configured")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
