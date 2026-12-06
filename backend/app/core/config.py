from functools import lru_cache
import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
IS_VERCEL = bool(os.environ.get("VERCEL"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SupplyMind AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "dev-only-secret-key-change-in-production-supplymind-ai"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    DATABASE_URL: str = "postgresql+psycopg2://supplymind:supplymind_dev_password@localhost:5432/supplymind_db"

    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1"
    OPEN_METEO_GEOCODING_URL: str = "https://geocoding-api.open-meteo.com/v1"
    WEATHER_CACHE_TTL_SECONDS: int = 900
    WEATHER_REFRESH_INTERVAL_SECONDS: int = 1800

    LLM_PROVIDER: str = "ollama"
    LLM_MODEL: str = "llama3.2"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    USE_CROSS_ENCODER_RERANK: bool = False

    UPLOAD_STORAGE_DIR: str = "/tmp/supplymind_uploads" if IS_VERCEL else str(BASE_DIR / "storage" / "uploads")
    MAX_UPLOAD_SIZE_MB: int = 15
    ML_ARTIFACTS_DIR: str = "/tmp/supplymind_ml_artifacts" if IS_VERCEL else str(BASE_DIR / "ml_artifacts")

    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 180

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        vercel_url = os.environ.get("VERCEL_URL")
        if vercel_url:
            origins.append(f"https://{vercel_url}")
        return list(dict.fromkeys(origins))


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.UPLOAD_STORAGE_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.ML_ARTIFACTS_DIR).mkdir(parents=True, exist_ok=True)
    return settings
