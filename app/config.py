"""Configuration from environment variables (or a local .env file)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "weathervault"

    meteo_url: str = "https://api.open-meteo.com/v1/forecast"
    meteo_timeout_s: float = 5.0      # never call a remote service without a timeout
    meteo_max_attempts: int = 4
    meteo_backoff_s: float = 0.5      # doubled after every failed attempt

    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
