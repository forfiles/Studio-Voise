from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.engines.registry import registry
from app.models import AudioGeneration, Job, User, VoiceModel
from app.schemas import AudioGenerationResponse, DashboardResponse, JobResponse, VoiceResponse
from app.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("", response_model=DashboardResponse)
def get_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_voices = db.query(func.count(VoiceModel.id)).filter(VoiceModel.user_id == user.id).scalar() or 0
    ready_voices = (
        db.query(func.count(VoiceModel.id))
        .filter(VoiceModel.user_id == user.id, VoiceModel.status == "ready")
        .scalar()
        or 0
    )
    total_generations = (
        db.query(func.count(AudioGeneration.id))
        .filter(AudioGeneration.user_id == user.id, AudioGeneration.status == "ready")
        .scalar()
        or 0
    )
    total_characters = (
        db.query(func.coalesce(func.sum(AudioGeneration.character_count), 0))
        .filter(AudioGeneration.user_id == user.id, AudioGeneration.status == "ready")
        .scalar()
        or 0
    )
    total_dur = (
        db.query(func.coalesce(func.sum(AudioGeneration.duration_sec), 0.0))
        .filter(AudioGeneration.user_id == user.id, AudioGeneration.status == "ready")
        .scalar()
        or 0.0
    )
    voice_bytes = (
        db.query(func.coalesce(func.sum(VoiceModel.file_size_bytes), 0))
        .filter(VoiceModel.user_id == user.id)
        .scalar()
        or 0
    )
    gen_bytes = (
        db.query(func.coalesce(func.sum(AudioGeneration.file_size_bytes), 0))
        .filter(AudioGeneration.user_id == user.id)
        .scalar()
        or 0
    )

    recent_voices = (
        db.query(VoiceModel)
        .filter(VoiceModel.user_id == user.id)
        .order_by(VoiceModel.created_at.desc())
        .limit(6)
        .all()
    )
    recent_gens = (
        db.query(AudioGeneration)
        .filter(AudioGeneration.user_id == user.id)
        .order_by(AudioGeneration.created_at.desc())
        .limit(6)
        .all()
    )
    recent_jobs = (
        db.query(Job)
        .filter(Job.user_id == user.id)
        .order_by(Job.created_at.desc())
        .limit(8)
        .all()
    )

    active_eng = registry.get_default().metadata()

    return DashboardResponse(
        total_voices=int(total_voices),
        ready_voices=int(ready_voices),
        total_generations=int(total_generations),
        total_characters=int(total_characters),
        total_audio_duration_sec=round(float(total_dur), 2),
        storage_used_bytes=int(voice_bytes + gen_bytes),
        active_engine=active_eng,
        recent_voices=[VoiceResponse.model_validate(v) for v in recent_voices],
        recent_generations=[AudioGenerationResponse.model_validate(g) for g in recent_gens],
        recent_jobs=[JobResponse.model_validate(j) for j in recent_jobs],
    )
