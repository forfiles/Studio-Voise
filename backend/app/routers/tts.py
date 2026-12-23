from __future__ import annotations

import re
import shutil
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.engines.registry import registry
from app.jobs import job_manager
from app.models import AudioGeneration, Job, User, VoiceModel
from app.schemas import AudioGenerationResponse, JobResponse, TTSGenerateRequest
from app.security import (
    get_client_ip,
    get_current_user,
    log_audit,
    read_private_file,
    safe_resolve_storage_file,
)

router = APIRouter(prefix="/api/tts", tags=["Text-to-Speech"])


@router.post("/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_speech(
    payload: TTSGenerateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    text = payload.text.strip()
    if not text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please enter text to synthesize.")
    if len(text) > settings.MAX_TTS_CHARS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Text exceeds maximum length of {settings.MAX_TTS_CHARS} characters.",
        )

    voice = (
        db.query(VoiceModel)
        .filter(VoiceModel.id == payload.voice_id, VoiceModel.user_id == user.id)
        .first()
    )
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected voice model not found.")
    if voice.status != "ready":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected voice model is not ready yet.")

    chosen_engine = payload.engine_id or voice.engine_id or settings.DEFAULT_ENGINE
    try:
        eng = registry.get(chosen_engine)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    st = eng.status()
    if not st["available"]:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=st["status_message"])

    gen_id = str(uuid.uuid4())
    gen = AudioGeneration(
        id=gen_id,
        user_id=user.id,
        voice_id=voice.id,
        voice_name_snapshot=voice.name,
        engine_id=chosen_engine,
        text=text,
        language=payload.language,
        speed=payload.speed,
        pitch_semitones=payload.pitch_semitones,
        stability=payload.stability,
        emotion=payload.emotion,
        nfe_step=payload.nfe_step,
        export_format=payload.export_format,
        character_count=len(text),
        status="pending",
    )
    db.add(gen)
    db.flush()

    job = Job(
        user_id=user.id,
        job_type="synthesize_speech",
        entity_id=gen.id,
        status="queued",
        progress=0,
        stage="queued",
        message="Queued for speech synthesis...",
        payload={"seed": payload.seed, "engine_id": chosen_engine},
    )
    db.add(job)

    log_audit(
        db,
        "tts.generate_requested",
        user_id=user.id,
        resource_type="audio_generation",
        resource_id=gen.id,
        details={"voice_id": voice.id, "chars": len(text), "format": payload.export_format},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(gen)
    db.refresh(job)

    job_manager.submit_synthesize(job.id)
    return {
        "generation": AudioGenerationResponse.model_validate(gen),
        "job": JobResponse.model_validate(job),
    }


@router.get("/history", response_model=List[AudioGenerationResponse])
def list_history(
    q: Optional[str] = Query(default=None),
    voice_id: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(AudioGeneration).filter(AudioGeneration.user_id == user.id)
    if voice_id:
        query = query.filter(AudioGeneration.voice_id == voice_id)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            (AudioGeneration.text.ilike(like)) | (AudioGeneration.voice_name_snapshot.ilike(like))
        )
    rows = query.order_by(AudioGeneration.created_at.desc()).limit(limit).all()
    return [AudioGenerationResponse.model_validate(r) for r in rows]


@router.get("/{generation_id}", response_model=AudioGenerationResponse)
def get_generation(generation_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    gen = (
        db.query(AudioGeneration)
        .filter(AudioGeneration.id == generation_id, AudioGeneration.user_id == user.id)
        .first()
    )
    if not gen:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio generation not found.")
    return AudioGenerationResponse.model_validate(gen)


@router.get("/{generation_id}/audio")
def get_audio_file(
    generation_id: str,
    fmt: Optional[str] = Query(default=None, pattern="^(mp3|wav)$"),
    download: bool = Query(default=False),
    request: Request = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gen = (
        db.query(AudioGeneration)
        .filter(AudioGeneration.id == generation_id, AudioGeneration.user_id == user.id)
        .first()
    )
    if not gen:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio generation not found.")
    if gen.status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Audio is not ready yet.")

    chosen_fmt = fmt or gen.export_format or "mp3"
    rel_path = gen.audio_path_wav if chosen_fmt == "wav" else gen.audio_path_mp3
    p = safe_resolve_storage_file(rel_path, user.id)
    if not p or not p.exists():
        # fallback to other format if present
        alt = gen.audio_path_mp3 if chosen_fmt == "wav" else gen.audio_path_wav
        p = safe_resolve_storage_file(alt, user.id)
        chosen_fmt = "mp3" if chosen_fmt == "wav" else "wav"
    if not p or not p.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio file not found on disk.")

    data = read_private_file(p, is_encrypted=bool(gen.is_encrypted))
    media_type = "audio/wav" if chosen_fmt == "wav" else "audio/mpeg"
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", (gen.voice_name_snapshot or "voice")).strip("_") or "voice"
    filename = f"voxforge_{safe_name}_{gen.id[:8]}.{chosen_fmt}"

    headers = {"Cache-Control": "private, max-age=300", "Accept-Ranges": "bytes"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        if request is not None:
            log_audit(
                db,
                "tts.audio_downloaded",
                user_id=user.id,
                resource_type="audio_generation",
                resource_id=gen.id,
                details={"format": chosen_fmt},
                ip_address=get_client_ip(request),
            )
            db.commit()

    return Response(content=data, media_type=media_type, headers=headers)


@router.delete("/{generation_id}")
def delete_generation(
    generation_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    gen = (
        db.query(AudioGeneration)
        .filter(AudioGeneration.id == generation_id, AudioGeneration.user_id == user.id)
        .first()
    )
    if not gen:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio generation not found.")

    gen_dir = settings.storage_path / "users" / user.id / "generations" / gen.id
    if gen_dir.exists():
        shutil.rmtree(gen_dir, ignore_errors=True)

    log_audit(
        db,
        "tts.audio_deleted",
        user_id=user.id,
        resource_type="audio_generation",
        resource_id=gen.id,
        ip_address=get_client_ip(request),
    )
    db.delete(gen)
    db.commit()
    return {"message": "Audio file permanently deleted."}
