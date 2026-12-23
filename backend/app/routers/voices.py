from __future__ import annotations

import shutil
import tempfile
import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.audio_utils import (
    ALLOWED_EXTENSIONS,
    analyze_audio_quality,
    convert_to_wav_mono,
    probe_audio,
)
from app.config import settings
from app.database import get_db
from app.engines.registry import registry
from app.jobs import job_manager
from app.models import ConsentRecord, Job, User, VoiceModel
from app.schemas import JobResponse, VoiceRenameRequest, VoiceResponse
from app.security import (
    VOICE_CONSENT_STATEMENT,
    ensure_user_dir,
    get_client_ip,
    get_current_user,
    log_audit,
    read_private_file,
    safe_resolve_storage_file,
    sha256_hex,
    write_private_file,
)

router = APIRouter(prefix="/api/voices", tags=["Voices"])


def _validate_upload(file: UploadFile, content: bytes) -> str:
    filename = file.filename or "recording.wav"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format '{ext}'. Supported formats: MP3, WAV, M4A, FLAC.",
        )
    if len(content) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio file is empty.")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )
    return ext


@router.post("/analyze", tags=["Voices"])
async def analyze_voice_upload(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_user),
):
    """Run real acoustic quality & metadata analysis before starting voice cloning."""
    content = await file.read()
    ext = _validate_upload(file, content)

    with tempfile.TemporaryDirectory(prefix="vf_analyze_") as tmp:
        tmp_path = Path(tmp)
        src = tmp_path / f"input{ext}"
        wav = tmp_path / "mono.wav"
        src.write_bytes(content)
        try:
            meta = probe_audio(src)
            convert_to_wav_mono(src, wav, sample_rate=24000, highpass_hz=65)
            quality = analyze_audio_quality(wav)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    return {
        "filename": file.filename or f"recording{ext}",
        "metadata": meta,
        "quality": quality,
    }


@router.post("/clone", status_code=status.HTTP_202_ACCEPTED)
async def clone_voice(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form(..., min_length=1, max_length=120),
    description: str = Form(default="", max_length=500),
    language: str = Form(default="auto"),
    reference_text: str = Form(default=""),
    engine_id: Optional[str] = Form(default=None),
    consent_accepted: bool = Form(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not consent_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit consent and authorization attestation is required before cloning a voice.",
        )

    if language not in ("auto", "en", "ar", "multilingual"):
        language = "auto"

    chosen_engine = engine_id or settings.DEFAULT_ENGINE
    try:
        eng = registry.get(chosen_engine)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if not eng.supports_voice_cloning:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Engine '{eng.display_name}' does not support zero-shot voice cloning.",
        )
    st = eng.status()
    if not st["available"]:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=st["status_message"])

    content = await file.read()
    ext = _validate_upload(file, content)

    # Probe file integrity quickly before queuing job
    with tempfile.TemporaryDirectory(prefix="vf_probe_") as tmp:
        probe_path = Path(tmp) / f"in{ext}"
        probe_path.write_bytes(content)
        try:
            meta = probe_audio(probe_path)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    voice_id = str(uuid.uuid4())
    voice_dir = ensure_user_dir(user.id, "voices", voice_id)
    raw_path = voice_dir / f"original{ext}"
    is_enc = write_private_file(raw_path, content)
    rel_raw = str(raw_path.relative_to(settings.storage_path))

    voice = VoiceModel(
        id=voice_id,
        user_id=user.id,
        name=name.strip(),
        description=description.strip(),
        engine_id=chosen_engine,
        language=language,
        status="pending",
        reference_text=reference_text.strip(),
        reference_text_source="user" if reference_text.strip() else "auto",
        raw_audio_path=rel_raw,
        original_filename=(file.filename or f"recording{ext}")[:255],
        audio_format=ext.lstrip("."),
        file_size_bytes=len(content),
        duration_sec=float(meta.get("duration_sec", 0.0)),
        sample_rate=int(meta.get("sample_rate", 0) or 24000),
        channels=int(meta.get("channels", 1) or 1),
        is_encrypted=is_enc,
    )
    db.add(voice)
    db.flush()

    consent = ConsentRecord(
        user_id=user.id,
        voice_id=voice.id,
        attestation_text=VOICE_CONSENT_STATEMENT,
        attestation_hash=sha256_hex(VOICE_CONSENT_STATEMENT),
        accepted=True,
        ip_address=get_client_ip(request),
        user_agent=(request.headers.get("user-agent") or "")[:255],
    )
    db.add(consent)

    job = Job(
        user_id=user.id,
        job_type="clone_voice",
        entity_id=voice.id,
        status="queued",
        progress=0,
        stage="queued",
        message="Queued for voice processing...",
        payload={"engine_id": chosen_engine},
    )
    db.add(job)

    log_audit(
        db,
        "voice.clone_requested",
        user_id=user.id,
        resource_type="voice",
        resource_id=voice.id,
        details={"name": voice.name, "format": voice.audio_format, "engine": chosen_engine},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(voice)
    db.refresh(job)

    job_manager.submit_clone_voice(job.id)

    return {
        "voice": VoiceResponse.model_validate(voice),
        "job": JobResponse.model_validate(job),
    }


@router.get("", response_model=List[VoiceResponse])
def list_voices(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    voices = (
        db.query(VoiceModel)
        .filter(VoiceModel.user_id == user.id)
        .order_by(VoiceModel.created_at.desc())
        .all()
    )
    return [VoiceResponse.model_validate(v) for v in voices]


@router.get("/{voice_id}", response_model=VoiceResponse)
def get_voice(voice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    voice = db.query(VoiceModel).filter(VoiceModel.id == voice_id, VoiceModel.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice model not found.")
    return VoiceResponse.model_validate(voice)


@router.get("/{voice_id}/preview")
def preview_voice(voice_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    voice = db.query(VoiceModel).filter(VoiceModel.id == voice_id, VoiceModel.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice model not found.")

    path_str = voice.preview_audio_path or voice.processed_audio_path or voice.raw_audio_path
    p = safe_resolve_storage_file(path_str, user.id)
    if not p or not p.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview audio not found.")

    data = read_private_file(p, is_encrypted=bool(voice.is_encrypted))
    ext = p.suffix.lower()
    media_type = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".flac": "audio/flac",
        ".webm": "audio/webm",
        ".ogg": "audio/ogg",
    }.get(ext, "audio/wav")

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Cache-Control": "private, max-age=300",
            "Accept-Ranges": "bytes",
        },
    )


@router.patch("/{voice_id}", response_model=VoiceResponse)
def rename_voice(
    voice_id: str,
    payload: VoiceRenameRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voice = db.query(VoiceModel).filter(VoiceModel.id == voice_id, VoiceModel.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice model not found.")
    voice.name = payload.name.strip()
    if payload.description is not None:
        voice.description = payload.description.strip()
    if payload.language is not None:
        voice.language = payload.language
    if payload.reference_text is not None:
        voice.reference_text = payload.reference_text.strip()
        voice.reference_text_source = "user"
    log_audit(db, "voice.updated", user_id=user.id, resource_type="voice", resource_id=voice.id, ip_address=get_client_ip(request))
    db.commit()
    db.refresh(voice)
    return VoiceResponse.model_validate(voice)


@router.delete("/{voice_id}")
def delete_voice(
    voice_id: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    voice = db.query(VoiceModel).filter(VoiceModel.id == voice_id, VoiceModel.user_id == user.id).first()
    if not voice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Voice model not found.")

    voice_dir = settings.storage_path / "users" / user.id / "voices" / voice.id
    if voice_dir.exists():
        shutil.rmtree(voice_dir, ignore_errors=True)

    log_audit(
        db,
        "voice.permanently_deleted",
        user_id=user.id,
        resource_type="voice",
        resource_id=voice.id,
        details={"name": voice.name},
        ip_address=get_client_ip(request),
    )
    db.delete(voice)
    db.commit()
    return {"message": "Voice model and original recordings permanently deleted."}
