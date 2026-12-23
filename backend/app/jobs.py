from __future__ import annotations

import logging
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from app.audio_utils import (
    analyze_audio_quality,
    apply_postprocessing_and_export,
    convert_to_wav_mono,
    extract_voice_signature,
    trim_and_normalize_reference,
)
from app.config import settings
from app.database import SessionLocal
from app.engines.registry import registry
from app.models import AudioGeneration, Job, VoiceModel
from app.security import (
    encryption_enabled,
    read_private_file,
    safe_resolve_storage_file,
    write_private_file,
)
from app.text_utils import detect_language, normalize_text

logger = logging.getLogger("voxforge.jobs")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _update_job(
    job_id: str,
    *,
    status: Optional[str] = None,
    progress: Optional[float] = None,
    stage: Optional[str] = None,
    message: Optional[str] = None,
    result: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
    increment_attempts: bool = False,
):
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == job_id).first()
        if not job:
            return
        if status is not None:
            job.status = status
            if status == "running" and job.started_at is None:
                job.started_at = _utcnow()
            if status in ("completed", "failed", "cancelled"):
                job.completed_at = _utcnow()
        if progress is not None:
            job.progress = round(max(0.0, min(100.0, progress)), 1)
        if stage is not None:
            job.stage = stage
        if message is not None:
            job.message = message[:255]
        if result is not None:
            job.result = result
        if error_message is not None:
            job.error_message = error_message
        if increment_attempts:
            job.attempts = (job.attempts or 0) + 1
        job.updated_at = _utcnow()
        db.commit()
    except Exception:
        logger.exception("Failed updating job %s", job_id)
        db.rollback()
    finally:
        db.close()


class BackgroundJobManager:
    """ThreadPool-based persistent job runner with real DB status & startup recovery.

    When CELERY_BROKER_URL is configured, production deployments can switch
    submission to the Celery worker in app/workers/celery_app.py.
    """

    def __init__(self, max_workers: int = 1):
        self._executor = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="voxforge-job")
        self._lock = threading.Lock()
        self._active_ids: set[str] = set()

    def submit_clone_voice(self, job_id: str):
        with self._lock:
            if job_id in self._active_ids:
                return
            self._active_ids.add(job_id)
        self._executor.submit(self._run_safe, job_id, self._execute_clone_voice)

    def submit_synthesize(self, job_id: str):
        with self._lock:
            if job_id in self._active_ids:
                return
            self._active_ids.add(job_id)
        self._executor.submit(self._run_safe, job_id, self._execute_synthesize)

    def recover_interrupted_jobs(self):
        """Mark interrupted jobs on startup and re-queue retryable ones."""
        db = SessionLocal()
        try:
            stale = db.query(Job).filter(Job.status.in_(["queued", "running"])).all()
            for job in stale:
                if job.attempts < job.max_attempts:
                    job.status = "queued"
                    job.stage = "recovering"
                    job.message = "Recovered after server restart; resuming..."
                    db.commit()
                    if job.job_type == "clone_voice":
                        self.submit_clone_voice(job.id)
                    elif job.job_type == "synthesize_speech":
                        self.submit_synthesize(job.id)
                else:
                    job.status = "failed"
                    job.stage = "failed"
                    job.error_message = "Job interrupted by restart and exceeded max retries."
                    job.completed_at = _utcnow()
                    db.commit()
        except Exception:
            logger.exception("Error recovering jobs")
        finally:
            db.close()

    def shutdown(self):
        self._executor.shutdown(wait=False, cancel_futures=False)

    def _run_safe(self, job_id: str, fn: Callable[[str], None]):
        try:
            fn(job_id)
        except Exception as exc:
            logger.error("Job %s failed: %s\n%s", job_id, exc, traceback.format_exc())
            _update_job(
                job_id,
                status="failed",
                stage="failed",
                message="Processing failed",
                error_message=str(exc),
            )
            self._mark_entity_failed(job_id, str(exc))
        finally:
            with self._lock:
                self._active_ids.discard(job_id)

    def _mark_entity_failed(self, job_id: str, err: str):
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            if not job or not job.entity_id:
                return
            if job.job_type == "clone_voice":
                v = db.query(VoiceModel).filter(VoiceModel.id == job.entity_id).first()
                if v:
                    v.status = "failed"
                    v.error_message = err
                    db.commit()
            elif job.job_type == "synthesize_speech":
                g = db.query(AudioGeneration).filter(AudioGeneration.id == job.entity_id).first()
                if g:
                    g.status = "failed"
                    g.error_message = err
                    db.commit()
        finally:
            db.close()

    def _execute_clone_voice(self, job_id: str):
        _update_job(
            job_id,
            status="running",
            progress=5,
            stage="initializing",
            message="Starting voice cloning pipeline...",
            increment_attempts=True,
        )

        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            if not job:
                return
            voice = db.query(VoiceModel).filter(VoiceModel.id == job.entity_id).first()
            if not voice:
                raise RuntimeError("Voice record no longer exists.")
            voice.status = "processing"
            voice.error_message = None
            db.commit()

            user_id = voice.user_id
            voice_id = voice.id
            engine_id = voice.engine_id
            raw_path = safe_resolve_storage_file(voice.raw_audio_path, user_id)
            if not raw_path or not raw_path.exists():
                raise RuntimeError("Uploaded voice recording could not be found.")
            is_enc = bool(voice.is_encrypted)
            user_ref_text = (voice.reference_text or "").strip()
            lang_hint = voice.language or "auto"
        finally:
            db.close()

        # Prepare temp workspace
        work_dir = settings.data_path / "tmp" / f"clone_{voice_id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        temp_raw = work_dir / f"raw{raw_path.suffix}"
        temp_mono = work_dir / "mono_24k.wav"
        temp_ref = work_dir / "ref_clean.wav"
        temp_emb = work_dir / "voice_profile.json"

        try:
            # 1. Decrypt raw audio to temp if needed
            _update_job(job_id, progress=12, stage="validating_audio", message="Validating uploaded audio recording...")
            temp_raw.write_bytes(read_private_file(raw_path, is_encrypted=is_enc))

            # 2. Convert to clean 24 kHz mono WAV
            _update_job(job_id, progress=24, stage="preprocessing", message="Preprocessing audio to 24 kHz mono studio WAV...")
            convert_to_wav_mono(temp_raw, temp_mono, sample_rate=24000, highpass_hz=65)

            # 3. Acoustic quality analysis
            _update_job(job_id, progress=36, stage="analyzing_quality", message="Analyzing SNR, noise floor, clipping, and clarity...")
            quality = analyze_audio_quality(temp_mono)
            if not quality.get("can_clone", False):
                issues_str = " ".join(quality.get("issues", ["Audio quality is insufficient."]))
                raise ValueError(f"Audio rejected by quality validator: {issues_str}")

            # 4. Silence trimming & normalization
            _update_job(job_id, progress=48, stage="normalizing", message="Trimming silence and extracting cleanest reference segment...")
            ref_dur = trim_and_normalize_reference(temp_mono, temp_ref, max_duration_sec=10.5, target_rms=0.1)

            # 5. Extract speaker acoustic signature
            _update_job(job_id, progress=56, stage="extracting_signature", message="Extracting acoustic speaker signature...")
            signature = extract_voice_signature(temp_ref)

            # 6. Run real AI engine voice profile creation (includes local Whisper transcription if needed!)
            def _progress(pct: float, stage: str, msg: str):
                mapped = 56.0 + (pct / 100.0) * 34.0
                _update_job(job_id, progress=mapped, stage=stage, message=msg)

            engine = registry.get(engine_id)
            profile = engine.prepare_voice(
                raw_audio_path=temp_ref,
                processed_wav_path=temp_ref,
                embedding_path=temp_emb,
                reference_text=user_ref_text,
                language=lang_hint,
                on_progress=_progress,
            )

            # 7. Persist private artifacts (processed WAV, preview WAV, profile JSON)
            _update_job(job_id, progress=92, stage="saving_model", message="Saving personalized voice model to private storage...")
            voice_dir = settings.storage_path / "users" / user_id / "voices" / voice_id
            voice_dir.mkdir(parents=True, exist_ok=True)
            proc_dst = voice_dir / "reference.wav"
            prev_dst = voice_dir / "preview.wav"
            emb_dst = voice_dir / "profile.json"

            ref_bytes = temp_ref.read_bytes()
            enc_flag = write_private_file(proc_dst, ref_bytes)
            write_private_file(prev_dst, ref_bytes)
            if temp_emb.exists():
                write_private_file(emb_dst, temp_emb.read_bytes())

            rel_proc = str(proc_dst.relative_to(settings.storage_path))
            rel_prev = str(prev_dst.relative_to(settings.storage_path))
            rel_emb = str(emb_dst.relative_to(settings.storage_path)) if temp_emb.exists() else None

            ref_text_final = (profile.get("reference_text") or user_ref_text).strip()
            ref_source = profile.get("reference_text_source") or ("user" if user_ref_text else "auto")
            detected_lang = profile.get("detected_language") or (
                detect_language(ref_text_final) if ref_text_final else (lang_hint if lang_hint != "auto" else "en")
            )

            db = SessionLocal()
            try:
                v = db.query(VoiceModel).filter(VoiceModel.id == voice_id).first()
                if v:
                    v.status = "ready"
                    v.error_message = None
                    v.processed_audio_path = rel_proc
                    v.preview_audio_path = rel_prev
                    v.embedding_path = rel_emb
                    v.reference_text = ref_text_final
                    v.reference_text_source = ref_source
                    v.duration_sec = ref_dur
                    v.sample_rate = 24000
                    v.channels = 1
                    v.quality_score = float(quality.get("score", 0.0))
                    v.quality_report = quality
                    v.voice_signature = signature
                    v.language = lang_hint if lang_hint != "auto" else detected_lang
                    v.is_encrypted = enc_flag or v.is_encrypted
                    db.commit()
            finally:
                db.close()

            _update_job(
                job_id,
                status="completed",
                progress=100,
                stage="completed",
                message="Voice model created and ready for speech generation.",
                result={
                    "voice_id": voice_id,
                    "quality_score": quality.get("score"),
                    "reference_text": ref_text_final,
                    "duration_sec": ref_dur,
                    "language": detected_lang,
                },
            )
        finally:
            # Clean up temp files
            try:
                import shutil
                shutil.rmtree(work_dir, ignore_errors=True)
            except Exception:
                pass

    def _execute_synthesize(self, job_id: str):
        t0 = time.perf_counter()
        _update_job(
            job_id,
            status="running",
            progress=5,
            stage="preparing_text",
            message="Preparing and normalizing text...",
            increment_attempts=True,
        )

        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            if not job:
                return
            gen = db.query(AudioGeneration).filter(AudioGeneration.id == job.entity_id).first()
            if not gen:
                raise RuntimeError("Generation record no longer exists.")
            voice = db.query(VoiceModel).filter(VoiceModel.id == gen.voice_id).first()
            if not voice or voice.status != "ready":
                raise RuntimeError("Selected voice model is unavailable or not ready.")

            gen.status = "processing"
            gen.error_message = None
            db.commit()

            user_id = gen.user_id
            gen_id = gen.id
            engine_id = gen.engine_id
            text = gen.text
            language = gen.language
            speed = gen.speed
            pitch = gen.pitch_semitones
            stability = gen.stability
            emotion = gen.emotion
            nfe_step = gen.nfe_step
            export_format = gen.export_format
            seed = (job.payload or {}).get("seed")

            ref_path_stored = safe_resolve_storage_file(voice.processed_audio_path, user_id)
            if not ref_path_stored or not ref_path_stored.exists():
                raise RuntimeError("Cloned voice reference audio is missing.")
            ref_encrypted = bool(voice.is_encrypted)
            ref_text = voice.reference_text or ""
        finally:
            db.close()

        work_dir = settings.data_path / "tmp" / f"tts_{gen_id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        temp_ref = work_dir / "ref.wav"
        temp_raw_out = work_dir / "raw_out.wav"
        temp_final_wav = work_dir / "final.wav"
        temp_final_mp3 = work_dir / "final.mp3"

        try:
            temp_ref.write_bytes(read_private_file(ref_path_stored, is_encrypted=ref_encrypted))
            eff_lang = detect_language(text) if language == "auto" else language
            norm_text = normalize_text(text, language=eff_lang)

            def _progress(pct: float, stage: str, msg: str):
                mapped = 10.0 + (pct / 100.0) * 72.0
                _update_job(job_id, progress=mapped, stage=stage, message=msg)

            engine = registry.get(engine_id)
            engine.synthesize(
                text=norm_text,
                reference_wav_path=temp_ref,
                reference_text=ref_text,
                output_wav_path=temp_raw_out,
                language=eff_lang,
                speed=speed,
                stability=stability,
                emotion=emotion,
                nfe_step=nfe_step,
                seed=seed,
                on_progress=_progress,
            )

            _update_job(job_id, progress=85, stage="postprocessing", message="Applying pitch/style DSP and exporting WAV + MP3...")
            duration_sec, mp3_size = apply_postprocessing_and_export(
                src_wav=temp_raw_out,
                dst_wav=temp_final_wav,
                dst_mp3=temp_final_mp3,
                pitch_semitones=pitch,
                emotion=emotion,
            )

            out_dir = settings.storage_path / "users" / user_id / "generations" / gen_id
            out_dir.mkdir(parents=True, exist_ok=True)
            wav_dst = out_dir / "audio.wav"
            mp3_dst = out_dir / "audio.mp3"

            wav_bytes = temp_final_wav.read_bytes()
            mp3_bytes = temp_final_mp3.read_bytes()
            enc_flag = write_private_file(wav_dst, wav_bytes)
            write_private_file(mp3_dst, mp3_bytes)

            rel_wav = str(wav_dst.relative_to(settings.storage_path))
            rel_mp3 = str(mp3_dst.relative_to(settings.storage_path))
            elapsed = round(time.perf_counter() - t0, 2)
            out_size = mp3_size if export_format == "mp3" else len(wav_bytes)

            db = SessionLocal()
            try:
                g = db.query(AudioGeneration).filter(AudioGeneration.id == gen_id).first()
                if g:
                    g.normalized_text = norm_text
                    g.language = eff_lang
                    g.audio_path_wav = rel_wav
                    g.audio_path_mp3 = rel_mp3
                    g.duration_sec = duration_sec
                    g.file_size_bytes = out_size
                    g.generation_time_sec = elapsed
                    g.status = "ready"
                    g.error_message = None
                    g.is_encrypted = enc_flag
                    db.commit()
            finally:
                db.close()

            _update_job(
                job_id,
                status="completed",
                progress=100,
                stage="completed",
                message=f"Speech generated ({duration_sec:.1f}s audio in {elapsed:.1f}s).",
                result={
                    "generation_id": gen_id,
                    "duration_sec": duration_sec,
                    "generation_time_sec": elapsed,
                    "export_format": export_format,
                },
            )
        finally:
            try:
                import shutil
                shutil.rmtree(work_dir, ignore_errors=True)
            except Exception:
                pass


job_manager = BackgroundJobManager(max_workers=settings.JOB_WORKERS)
