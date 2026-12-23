from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, index=True, nullable=False)
    full_name = Column(String(160), nullable=False)
    password_hash = Column(String(255), nullable=False)
    preferred_language = Column(String(8), default="en", nullable=False)
    token_version = Column(Integer, default=1, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    voices = relationship("VoiceModel", back_populates="owner", cascade="all, delete-orphan")
    generations = relationship("AudioGeneration", back_populates="owner", cascade="all, delete-orphan")
    jobs = relationship("Job", back_populates="owner", cascade="all, delete-orphan")


class VoiceModel(Base):
    __tablename__ = "voice_models"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    name = Column(String(120), nullable=False)
    description = Column(Text, default="", nullable=False)
    engine_id = Column(String(64), default="silma-tts", nullable=False)
    language = Column(String(16), default="auto", nullable=False)  # auto | en | ar | multilingual
    status = Column(String(24), default="pending", index=True, nullable=False)  # pending | processing | ready | failed
    error_message = Column(Text, nullable=True)

    reference_text = Column(Text, default="", nullable=False)
    reference_text_source = Column(String(32), default="auto", nullable=False)  # user | auto | none

    raw_audio_path = Column(String(512), nullable=True)
    processed_audio_path = Column(String(512), nullable=True)
    preview_audio_path = Column(String(512), nullable=True)
    embedding_path = Column(String(512), nullable=True)

    original_filename = Column(String(255), default="", nullable=False)
    audio_format = Column(String(16), default="wav", nullable=False)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    duration_sec = Column(Float, default=0.0, nullable=False)
    sample_rate = Column(Integer, default=24000, nullable=False)
    channels = Column(Integer, default=1, nullable=False)

    quality_score = Column(Float, default=0.0, nullable=False)
    quality_report = Column(JSON, default=dict, nullable=False)
    voice_signature = Column(JSON, default=dict, nullable=False)
    is_encrypted = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    owner = relationship("User", back_populates="voices")


class AudioGeneration(Base):
    __tablename__ = "audio_generations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    voice_id = Column(String(36), ForeignKey("voice_models.id", ondelete="SET NULL"), index=True, nullable=True)
    voice_name_snapshot = Column(String(120), default="", nullable=False)
    engine_id = Column(String(64), default="silma-tts", nullable=False)

    text = Column(Text, nullable=False)
    normalized_text = Column(Text, default="", nullable=False)
    language = Column(String(16), default="auto", nullable=False)

    speed = Column(Float, default=1.0, nullable=False)
    pitch_semitones = Column(Float, default=0.0, nullable=False)
    stability = Column(Float, default=0.6, nullable=False)  # 0..1 mapped to CFG strength
    emotion = Column(String(32), default="neutral", nullable=False)
    nfe_step = Column(Integer, default=16, nullable=False)

    export_format = Column(String(8), default="mp3", nullable=False)
    audio_path_wav = Column(String(512), nullable=True)
    audio_path_mp3 = Column(String(512), nullable=True)

    duration_sec = Column(Float, default=0.0, nullable=False)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    character_count = Column(Integer, default=0, nullable=False)
    generation_time_sec = Column(Float, default=0.0, nullable=False)

    status = Column(String(24), default="pending", index=True, nullable=False)  # pending | processing | ready | failed
    error_message = Column(Text, nullable=True)
    is_encrypted = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    owner = relationship("User", back_populates="generations")


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    job_type = Column(String(48), index=True, nullable=False)  # clone_voice | synthesize_speech
    entity_id = Column(String(36), index=True, nullable=True)
    status = Column(String(24), default="queued", index=True, nullable=False)  # queued | running | completed | failed | cancelled
    progress = Column(Float, default=0.0, nullable=False)
    stage = Column(String(64), default="queued", nullable=False)
    message = Column(String(255), default="", nullable=False)
    payload = Column(JSON, default=dict, nullable=False)
    result = Column(JSON, default=dict, nullable=False)
    error_message = Column(Text, nullable=True)
    attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=2, nullable=False)

    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    owner = relationship("User", back_populates="jobs")


class ConsentRecord(Base):
    __tablename__ = "consent_records"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    voice_id = Column(String(36), ForeignKey("voice_models.id", ondelete="SET NULL"), nullable=True)
    attestation_text = Column(Text, nullable=False)
    attestation_hash = Column(String(64), nullable=False)
    accepted = Column(Boolean, default=True, nullable=False)
    ip_address = Column(String(64), default="", nullable=False)
    user_agent = Column(String(255), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True)
    action = Column(String(64), index=True, nullable=False)
    resource_type = Column(String(48), default="", nullable=False)
    resource_id = Column(String(64), default="", nullable=False)
    details = Column(JSON, default=dict, nullable=False)
    ip_address = Column(String(64), default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    token_hash = Column(String(64), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    id = Column(String(36), primary_key=True, default=_uuid)
    jti = Column(String(64), unique=True, index=True, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
