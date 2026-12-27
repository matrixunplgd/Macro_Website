from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./fxmi.db"
    frontend_url: str = "http://localhost:3000"
    cookie_secure: bool = False  # set to true behind HTTPS
    session_days: int = 14

    # Email verification is only enforced when SMTP is configured.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@localhost"

    telegram_bot_token: str = ""

    manual_validation: bool = False  # True: new setups wait for an admin
    collect_interval_minutes: int = 60

    # Optional explanatory AI (OpenAI-compatible server, e.g. a local Ollama).
    llm_base_url: str = ""
    llm_model: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
