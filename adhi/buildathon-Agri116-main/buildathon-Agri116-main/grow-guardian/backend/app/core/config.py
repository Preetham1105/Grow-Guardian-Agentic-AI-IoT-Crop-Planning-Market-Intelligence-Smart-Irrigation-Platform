from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


_BACKEND_DIR = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = _BACKEND_DIR.parent


def _resolve_env_files() -> tuple[str, ...]:
    candidates = [_PROJECT_ROOT / ".env", _BACKEND_DIR / ".env"]
    return tuple(str(p) for p in candidates if p.exists())


class Settings(BaseSettings):
    APP_NAME: str = "Grow Guardian — Agentic AI IoT Smart Agriculture Platform"
    APP_VERSION: str = "2.0.0"

    FIREBASE_DATABASE_URL: str = "https://smart-polyhouse-dc97b-default-rtdb.asia-southeast1.firebasedatabase.app"
    FIREBASE_API_KEY: str = "AIzaSyA0v6MgduPFUY1wOdDmvXkklP8ocWVnreE"
    FIREBASE_AUTH_TOKEN: str = ""

    DATA_GOV_API_KEY: str = ""
    AGMARKNET_RESOURCE_ID: str = "9ef84268-d588-465a-a308-a864a43d0070"
    DEFAULT_MARKET_STATE: str = "Karnataka"
    DEFAULT_MARKET_NAME: str = "Mandya"

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT_SECONDS: int = 45

    ESP32_DEVICE_TOKEN: str = "grow-guardian-esp32-secret"
    PUMP_SAFETY_CODE: str = "CONFIRM-PUMP"
    DEFAULT_MAX_PUMP_RUNTIME_MINUTES: int = 25
    ESP32_DISCONNECT_TIMEOUT_SECONDS: int = 45

    ENABLE_IOT_SIMULATOR: bool = True
    SIMULATOR_INTERVAL_SECONDS: int = 12
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    model_config = SettingsConfigDict(
        env_file=_resolve_env_files(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


settings = Settings()
