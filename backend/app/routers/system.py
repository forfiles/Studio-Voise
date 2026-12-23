from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.audio_utils import ffmpeg_available
from app.config import settings
from app.database import get_db
from app.engines.registry import registry
from app.models import AuditLog, User
from app.security import VOICE_CONSENT_STATEMENT, encryption_enabled, get_current_user

router = APIRouter(prefix="/api/system", tags=["System"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "self_hosted": True,
        "external_ai_apis": False,
        "default_engine": settings.DEFAULT_ENGINE,
    }


@router.get("/engines")
def system_engines(_user: User = Depends(get_current_user)):
    return {
        "default_engine": settings.DEFAULT_ENGINE,
        "hardware": registry.hardware_info(),
        "ffmpeg_available": ffmpeg_available(),
        "storage_encryption": encryption_enabled(),
        "database_backend": "postgresql" if settings.resolved_database_url.startswith("postgresql") else "sqlite",
        "task_queue": "celery-redis" if settings.CELERY_BROKER_URL else "threadpool-persistent",
        "consent_statement": VOICE_CONSENT_STATEMENT,
        "max_upload_mb": settings.MAX_UPLOAD_MB,
        "max_tts_chars": settings.MAX_TTS_CHARS,
        "engines": registry.list_engines(),
    }


@router.get("/audit-logs")
def audit_logs(
    limit: int = Query(default=40, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == user.id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "details": r.details,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
