from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_DIR = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = _BACKEND_DIR.parent


def _resolve_env_files() -> tuple[str, ...]:
    candidates = [_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"]
    return tuple(str(p) for p in candidates if p.exists())


class Settings(BaseSettings):
    APP_NAME: str = "Agentic AI-Based IoT System for Sustainable Crop Planning and Resource Optimization"
    APP_VERSION: str = "1.0.0"

    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/agentic_agri"

    JWT_SECRET_KEY: str = "dev-agentic-agri-secret-key-change-in-prod"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    ESP32_DEVICE_TOKEN: str = "esp32-agri-node-01-secret"
    PUMP_SAFETY_CODE: str = "CONFIRM-IRRIGATE"

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT_SECONDS: int = 45

    WEATHER_PROVIDER: str = "open-meteo"
    OPENWEATHERMAP_API_KEY: str = ""
    DEFAULT_LATITUDE: float = 12.2958
    DEFAULT_LONGITUDE: float = 76.6394
    DEFAULT_CITY: str = "Mysuru"

    ENABLE_IOT_SIMULATOR: bool = True
    SIMULATOR_INTERVAL_SECONDS: int = 15
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()
