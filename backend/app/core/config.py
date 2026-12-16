from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Supports running from the repo root (Docker) or from backend/ (local dev).
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    environment: str = "development"
    demo_mode: bool = False

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/fitness_coach"

    jwt_secret: str = "dev-only-insecure-secret-change-me-before-any-real-deployment"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    cors_allow_origins: list[str] = ["*"]


settings = Settings()
