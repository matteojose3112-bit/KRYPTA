from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "KRYPTA"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"
    database_url: str = "sqlite:///./krypta.db"
    jwt_secret: str = "development-only-change-this-secret-before-deploying"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 720
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""
    hubspot_redirect_uri: str = "http://localhost:8000/api/v1/integrations/hubspot/callback"
    hubspot_scopes: str = "crm.objects.contacts.read crm.objects.contacts.write crm.objects.deals.read crm.objects.deals.write"
    hubspot_token_encryption_key: str = ""
    web_app_url: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file="../../.env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() == "production":
            if self.jwt_secret == "development-only-change-this-secret-before-deploying" or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a unique random value of at least 32 characters in production")
            if self.hubspot_client_secret and not self.hubspot_token_encryption_key:
                raise ValueError("HUBSPOT_TOKEN_ENCRYPTION_KEY is required when HubSpot credentials are configured")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
