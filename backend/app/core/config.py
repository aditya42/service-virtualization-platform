from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Service Virtualization Platform"
    api_prefix: str = "/api"
    database_url: str = "postgresql+psycopg://svp:svp@postgres:5432/svp"
    cors_origins: str = "http://localhost:5173"
    request_timeout_seconds: float = 3.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [value.strip() for value in self.cors_origins.split(",") if value.strip()]


settings = Settings()
