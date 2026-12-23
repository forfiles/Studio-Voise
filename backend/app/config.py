from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_or_create_secret(data_dir: Path) -> str:
    data_dir.mkdir(parents=True, exist_ok=True)
    secret_file = data_dir / ".jwt_secret"
    if secret_file.exists():
        val = secret_file.read_text(encoding="utf-8").strip()
        if len(val) >= 32:
            return val
    val = secrets.token_urlsafe(48)
    try:
        secret_file.write_text(val, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
    except OSError:
        pass
    return val


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "VoxForge AI"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'app.db').as_posix()}"

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    STORAGE_ENCRYPTION_KEY: str = ""
    DEV_EXPOSE_RESET_TOKEN: bool = True

    STORAGE_ROOT: str = str(BACKEND_DIR / "data" / "storage")
    MODELS_ROOT: str = str(BACKEND_DIR / "models")
    MAX_UPLOAD_MB: int = 50
    MAX_TTS_CHARS: int = 5000

    DEFAULT_ENGINE: str = "silma-tts"
    AI_DEVICE: str = "auto"  # auto | cuda | cpu
    WHISPER_MODEL_SIZE: str = "tiny"
    SILMA_ENABLE_AUTO_TRANSCRIBE: bool = True
    SILMA_MAX_CHUNK_CHARS: int = 140
    ALLOW_NONCOMMERCIAL_MODELS: bool = False

    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""
    JOB_WORKERS: int = 1

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_ROOT)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def models_path(self) -> Path:
        p = Path(self.MODELS_ROOT)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def data_path(self) -> Path:
        p = BACKEND_DIR / "data"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_database_url(self) -> str:
        url = self.DATABASE_URL
        if url.startswith("sqlite:///./"):
            rel = url[len("sqlite:///./") :]
            abs_db = (BACKEND_DIR / rel).resolve()
            abs_db.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{abs_db.as_posix()}"
        if url.startswith("sqlite:///"):
            raw = url[len("sqlite:///") :]
            Path(raw).parent.mkdir(parents=True, exist_ok=True)
        return url

    @property
    def jwt_secret(self) -> str:
        if self.JWT_SECRET_KEY and "CHANGE_ME" not in self.JWT_SECRET_KEY:
            return self.JWT_SECRET_KEY
        return _load_or_create_secret(self.data_path)

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024


settings = Settings()
