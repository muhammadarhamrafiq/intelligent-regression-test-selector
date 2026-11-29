import os
from functools import lru_cache
from typing import Literal
from pydantic import computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    APP_NAME: str = "Intelligent Regression Test Selector"
    VERSION: str = "0.1.0"
    API_V1_STR: str = "/app/v1"

    ENVIRONMENT: Literal["local", "test", "production"] 

    DB_HOST: str
    DB_PORT: str
    DB_NAME: str

    DB_USER: str
    DB_PASSWORD: str

    @computed_field
    @property
    def DATABASE_URL(self) -> str:
        return (
            f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
        )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

@lru_cache
def get_settings() -> Settings:
    raw_files = os.getenv("ENV_FILES", ".env")
    env_files = tuple(f.strip() for f in raw_files.split(',') if f.strip())
    return  Settings(_env_file=env_files)

settings = get_settings()