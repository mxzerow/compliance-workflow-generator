from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    llm_provider: str = "anthropic"
    llm_api_key: str
    llm_model: str = ""
    internal_callback_secret: str
    clarification_timeout_hours: int = 48
    job_timeout_minutes: int = 30
    max_concurrent_jobs: int = 1
    data_dir: str = "./data"
    backend_port: int = 3001

    model_config = {"env_file": ".env", "case_sensitive": False}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
