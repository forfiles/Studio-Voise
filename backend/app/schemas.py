from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# === Auth ===
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    preferred_language: str = Field(default="en", pattern="^(en|ar)$")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16)
    new_password: str = Field(..., min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    preferred_language: Optional[str] = Field(default=None, pattern="^(en|ar)$")


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    preferred_language: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse


# === Voices ===
class VoiceRenameRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=500)
    language: Optional[str] = Field(default=None, pattern="^(auto|en|ar|multilingual)$")
    reference_text: Optional[str] = Field(default=None, max_length=1000)


class VoiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    engine_id: str
    language: str
    status: str
    error_message: Optional[str] = None
    reference_text: str
    reference_text_source: str
    original_filename: str
    audio_format: str
    file_size_bytes: int
    duration_sec: float
    sample_rate: int
    channels: int
    quality_score: float
    quality_report: Dict[str, Any]
    voice_signature: Dict[str, Any]
    is_encrypted: bool
    created_at: datetime
    updated_at: datetime


# === TTS ===
class TTSGenerateRequest(BaseModel):
    voice_id: str
    text: str = Field(..., min_length=1, max_length=5000)
    language: str = Field(default="auto", pattern="^(auto|en|ar)$")
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    pitch_semitones: float = Field(default=0.0, ge=-6.0, le=6.0)
    stability: float = Field(default=0.6, ge=0.0, le=1.0)
    emotion: str = Field(
        default="neutral",
        pattern="^(neutral|calm|warm|energetic|authoritative|narrative)$",
    )
    nfe_step: int = Field(default=16, ge=8, le=32)
    export_format: str = Field(default="mp3", pattern="^(mp3|wav)$")
    engine_id: Optional[str] = None
    seed: Optional[int] = None


class AudioGenerationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    voice_id: Optional[str] = None
    voice_name_snapshot: str
    engine_id: str
    text: str
    language: str
    speed: float
    pitch_semitones: float
    stability: float
    emotion: str
    nfe_step: int
    export_format: str
    duration_sec: float
    file_size_bytes: int
    character_count: int
    generation_time_sec: float
    status: str
    error_message: Optional[str] = None
    created_at: datetime


# === Jobs ===
class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_type: str
    entity_id: Optional[str] = None
    status: str
    progress: float
    stage: str
    message: str
    result: Dict[str, Any]
    error_message: Optional[str] = None
    attempts: int
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    updated_at: datetime


# === Dashboard ===
class DashboardResponse(BaseModel):
    total_voices: int
    ready_voices: int
    total_generations: int
    total_characters: int
    total_audio_duration_sec: float
    storage_used_bytes: int
    active_engine: Dict[str, Any]
    recent_voices: List[VoiceResponse]
    recent_generations: List[AudioGenerationResponse]
    recent_jobs: List[JobResponse]
