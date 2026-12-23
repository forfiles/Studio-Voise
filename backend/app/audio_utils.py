from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import scipy.signal as signal
import soundfile as sf

ALLOWED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".webm", ".ogg"}
PUBLIC_FORMATS = {"mp3", "wav", "m4a", "flac"}
TARGET_SR = 24000


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def ffprobe_available() -> bool:
    return shutil.which("ffprobe") is not None


def _run_cmd(args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    return proc


def probe_audio(file_path: Path) -> Dict[str, Any]:
    """Inspect real audio file metadata using ffprobe (with soundfile fallback)."""
    if ffprobe_available():
        proc = _run_cmd(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(file_path),
            ],
            timeout=30,
        )
        if proc.returncode == 0 and proc.stdout:
            try:
                data = json.loads(proc.stdout.decode("utf-8", "ignore"))
                streams = [s for s in data.get("streams", []) if s.get("codec_type") == "audio"]
                fmt = data.get("format", {})
                if streams:
                    s = streams[0]
                    dur = float(fmt.get("duration") or s.get("duration") or 0.0)
                    sr = int(s.get("sample_rate") or 0)
                    ch = int(s.get("channels") or 1)
                    codec = s.get("codec_name") or ""
                    size = int(fmt.get("size") or file_path.stat().st_size)
                    return {
                        "duration_sec": round(dur, 3),
                        "sample_rate": sr,
                        "channels": ch,
                        "codec": codec,
                        "format": file_path.suffix.lstrip(".").lower() or "wav",
                        "file_size_bytes": size,
                    }
            except Exception:
                pass

    # Fallback for WAV/FLAC via soundfile
    try:
        info = sf.info(str(file_path))
        return {
            "duration_sec": round(float(info.duration), 3),
            "sample_rate": int(info.samplerate),
            "channels": int(info.channels),
            "codec": info.subtype,
            "format": file_path.suffix.lstrip(".").lower() or info.format.lower(),
            "file_size_bytes": file_path.stat().st_size,
        }
    except Exception as exc:
        raise ValueError(f"Unsupported or corrupted audio file: {exc}") from exc


def convert_to_wav_mono(src: Path, dst: Path, sample_rate: int = TARGET_SR, highpass_hz: int = 65) -> None:
    """Convert any supported audio format to clean mono PCM WAV via FFmpeg."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if ffmpeg_available():
        af = f"highpass=f={highpass_hz}" if highpass_hz > 0 else "anull"
        proc = _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src),
                "-vn",
                "-ac",
                "1",
                "-ar",
                str(sample_rate),
                "-af",
                af,
                "-c:a",
                "pcm_s16le",
                str(dst),
            ],
            timeout=120,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "ignore").strip()
            raise ValueError(f"Audio conversion failed: {err or 'ffmpeg error'}")
        return

    # Pure Python fallback for WAV/FLAC
    wav, sr = sf.read(str(src), dtype="float32", always_2d=True)
    mono = wav.mean(axis=1)
    if sr != sample_rate:
        new_len = int(len(mono) * sample_rate / sr)
        mono = signal.resample(mono, new_len).astype(np.float32)
    sf.write(str(dst), mono, sample_rate, subtype="PCM_16")


def _dbfs(val: float) -> float:
    return 20.0 * math.log10(max(val, 1e-7))


def analyze_audio_quality(wav_path: Path) -> Dict[str, Any]:
    """Analyze real acoustic quality, noise floor, SNR, clipping, silence & recommendations."""
    wav, sr = sf.read(str(wav_path), dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    n_samples = len(wav)
    duration = n_samples / float(sr) if sr else 0.0

    if n_samples < int(sr * 0.5):
        return {
            "score": 10.0,
            "grade": "poor",
            "can_clone": False,
            "duration_sec": round(duration, 2),
            "sample_rate": sr,
            "rms_dbfs": -60.0,
            "peak_dbfs": -60.0,
            "noise_floor_dbfs": -60.0,
            "snr_db": 0.0,
            "clipping_pct": 0.0,
            "silence_pct": 100.0,
            "spectral_flatness": 1.0,
            "has_background_noise": False,
            "issues": ["Recording is too short (minimum 2 seconds required)."],
            "recommendations": ["Record at least 6 to 15 seconds of clear, natural speech."],
        }

    peak = float(np.max(np.abs(wav)))
    rms = float(np.sqrt(np.mean(wav ** 2)))
    clipping_pct = float(np.mean(np.abs(wav) >= 0.985) * 100.0)

    # Frame-level energy (25ms frames)
    frame_len = max(int(sr * 0.025), 128)
    n_frames = n_samples // frame_len
    frames = wav[: n_frames * frame_len].reshape(n_frames, frame_len)
    frame_rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)

    noise_floor = float(np.percentile(frame_rms, 12))
    speech_level = float(np.percentile(frame_rms, 88))
    snr_db = max(0.0, _dbfs(speech_level) - _dbfs(noise_floor))

    silence_thresh = max(0.004, speech_level * 0.08)
    silence_pct = float(np.mean(frame_rms < silence_thresh) * 100.0)

    # Spectral flatness (closer to 1 = white noise / hiss)
    _, _, zxx = signal.stft(wav, fs=sr, nperseg=min(1024, n_samples))
    mag = np.abs(zxx) + 1e-10
    geo_mean = np.exp(np.mean(np.log(mag), axis=0))
    arith_mean = np.mean(mag, axis=0)
    flatness = float(np.mean(geo_mean / arith_mean))

    rms_dbfs = round(_dbfs(rms), 1)
    peak_dbfs = round(_dbfs(peak), 1)
    noise_dbfs = round(_dbfs(noise_floor), 1)

    issues = []
    recs = []
    score = 100.0

    # Duration checks
    if duration < 2.0:
        score -= 60
        issues.append("Recording is shorter than 2 seconds.")
        recs.append("Provide 6–15 seconds of continuous speech for accurate voice timbre capture.")
    elif duration < 5.0:
        score -= 18
        issues.append("Short sample detected (under 5 seconds).")
        recs.append("Aim for 6–15 seconds of natural speech for higher cloning fidelity.")
    elif duration > 90.0:
        score -= 5
        recs.append("Long recording detected; the cleanest 10-second segment will be extracted automatically.")

    # Volume checks
    if rms_dbfs < -35.0:
        score -= 22
        issues.append("Recording volume is very low.")
        recs.append("Speak closer to the microphone or increase input gain.")
    elif rms_dbfs < -28.0:
        score -= 8
        recs.append("Slightly louder speech will improve voice clarity.")

    # Clipping checks
    if clipping_pct > 1.0:
        score -= 25
        issues.append(f"Heavy clipping/distortion detected ({clipping_pct:.2f}%).")
        recs.append("Move slightly farther from the microphone or lower input volume.")
    elif clipping_pct > 0.15:
        score -= 10
        issues.append(f"Mild audio clipping detected ({clipping_pct:.2f}%).")
        recs.append("Reduce microphone gain slightly to prevent peaks.")

    # Noise / SNR checks
    has_bg_noise = False
    if snr_db < 14.0 or (noise_dbfs > -38.0 and snr_db < 22.0):
        has_bg_noise = True
        score -= 28
        issues.append(f"Significant background noise detected (estimated SNR {snr_db:.1f} dB).")
        recs.append("Record in a quiet room away from fans, traffic, or echo.")
    elif snr_db < 22.0 or flatness > 0.42:
        has_bg_noise = True
        score -= 12
        issues.append(f"Moderate background noise detected (estimated SNR {snr_db:.1f} dB).")
        recs.append("Turn off background fans/AC and keep a consistent distance from the mic.")

    # Silence checks
    if silence_pct > 75.0:
        score -= 25
        issues.append("Mostly silence detected in the recording.")
        recs.append("Speak continuously with short natural pauses.")
    elif silence_pct > 55.0:
        score -= 8
        recs.append("Trim long silent pauses before uploading for best results.")

    # Effective speech duration
    active_dur = duration * (1.0 - silence_pct / 100.0)
    can_clone = active_dur >= 1.5 and duration >= 2.0 and rms_dbfs > -48.0

    score = max(0.0, min(100.0, round(score, 1)))
    if score >= 82:
        grade = "excellent"
    elif score >= 62:
        grade = "good"
    elif score >= 40:
        grade = "fair"
    else:
        grade = "poor"

    if not recs:
        recs.append("Audio quality looks clean and well-balanced for voice cloning.")

    return {
        "score": score,
        "grade": grade,
        "can_clone": can_clone,
        "duration_sec": round(duration, 2),
        "active_speech_sec": round(active_dur, 2),
        "sample_rate": sr,
        "rms_dbfs": rms_dbfs,
        "peak_dbfs": peak_dbfs,
        "noise_floor_dbfs": noise_dbfs,
        "snr_db": round(snr_db, 1),
        "clipping_pct": round(clipping_pct, 3),
        "silence_pct": round(silence_pct, 1),
        "spectral_flatness": round(flatness, 3),
        "has_background_noise": has_bg_noise,
        "issues": issues,
        "recommendations": recs,
    }


def extract_voice_signature(wav_path: Path) -> Dict[str, Any]:
    """Extract deterministic local acoustic speaker characteristics (no external API)."""
    wav, sr = sf.read(str(wav_path), dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    if len(wav) < sr // 4:
        return {}

    # Pitch F0 estimation via frame autocorrelation (70 Hz - 420 Hz)
    frame_len = int(sr * 0.04)
    hop = int(sr * 0.02)
    min_lag = max(1, int(sr / 420.0))
    max_lag = min(frame_len - 1, int(sr / 70.0))
    f0s = []
    for start in range(0, len(wav) - frame_len, hop):
        frame = wav[start : start + frame_len]
        if float(np.sqrt(np.mean(frame ** 2))) < 0.025:
            continue
        frame = frame - np.mean(frame)
        corr = np.correlate(frame, frame, mode="full")[frame_len - 1 :]
        if corr[0] <= 1e-8:
            continue
        corr_norm = corr / corr[0]
        if max_lag <= min_lag:
            continue
        seg = corr_norm[min_lag:max_lag]
        idx = int(np.argmax(seg))
        if seg[idx] > 0.35:
            f0s.append(float(sr / (idx + min_lag)))

    f0_mean = round(float(np.median(f0s)), 1) if f0s else 0.0
    f0_std = round(float(np.std(f0s)), 1) if f0s else 0.0

    # Spectral centroid & bandwidth
    freqs, _, zxx = signal.stft(wav, fs=sr, nperseg=1024)
    mag = np.abs(zxx)
    mag_sum = np.sum(mag, axis=0) + 1e-10
    centroid = np.sum(freqs[:, None] * mag, axis=0) / mag_sum
    centroid_hz = round(float(np.mean(centroid)), 1)

    zcr = float(np.mean(np.abs(np.diff(np.sign(wav))) > 0))
    # Compact 16-band log spectral envelope vector (lightweight speaker fingerprint)
    power = np.mean(mag ** 2, axis=1) + 1e-12
    band_edges = np.linspace(0, len(power), 17, dtype=int)
    bands = [round(float(np.log10(np.mean(power[band_edges[i] : max(band_edges[i] + 1, band_edges[i + 1])]))), 3) for i in range(16)]

    return {
        "pitch_hz_median": f0_mean,
        "pitch_hz_std": f0_std,
        "spectral_centroid_hz": centroid_hz,
        "zero_crossing_rate": round(zcr, 4),
        "spectral_envelope_16": bands,
        "sample_rate": sr,
        "duration_sec": round(len(wav) / float(sr), 2),
    }


def trim_and_normalize_reference(src_wav: Path, dst_wav: Path, max_duration_sec: float = 10.5, target_rms: float = 0.1) -> float:
    """Trim leading/trailing silence, pick best continuous window up to max_duration_sec, and normalize loudness."""
    wav, sr = sf.read(str(src_wav), dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)

    # Energy-based silence trimming
    frame_len = max(int(sr * 0.025), 128)
    n_frames = len(wav) // frame_len
    if n_frames > 4:
        frames = wav[: n_frames * frame_len].reshape(n_frames, frame_len)
        frm_rms = np.sqrt(np.mean(frames ** 2, axis=1))
        thresh = max(0.006, float(np.max(frm_rms)) * 0.06)
        active = np.where(frm_rms >= thresh)[0]
        if len(active) > 0:
            pad_frames = 6  # ~150ms natural padding
            start_f = max(0, int(active[0]) - pad_frames)
            end_f = min(n_frames, int(active[-1]) + pad_frames + 1)
            wav = wav[start_f * frame_len : end_f * frame_len]

    max_samples = int(max_duration_sec * sr)
    if len(wav) > max_samples:
        # Choose highest-clarity window (prefer balanced active speech near start)
        best_start = 0
        best_score = -1.0
        step = int(0.5 * sr)
        for s in range(0, len(wav) - max_samples + 1, step):
            seg = wav[s : s + max_samples]
            sc = float(np.sqrt(np.mean(seg ** 2)))
            if sc > best_score:
                best_score = sc
                best_start = s
        wav = wav[best_start : best_start + max_samples]

    # Gentle RMS normalization with peak limiter
    rms = float(np.sqrt(np.mean(wav ** 2)))
    if rms > 1e-5:
        gain = min(target_rms / rms, 0.92 / max(float(np.max(np.abs(wav))), 1e-5))
        wav = wav * gain

    wav = np.clip(wav, -0.98, 0.98).astype(np.float32)
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(dst_wav), wav, sr, subtype="PCM_16")
    return round(len(wav) / float(sr), 3)


def apply_postprocessing_and_export(
    src_wav: Path,
    dst_wav: Path,
    dst_mp3: Path,
    pitch_semitones: float = 0.0,
    emotion: str = "neutral",
) -> Tuple[float, int]:
    """Apply real pitch shift & subtle style shaping via FFmpeg, then export WAV + MP3 with metadata."""
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)

    filters = []
    if abs(pitch_semitones) >= 0.1:
        ratio = 2.0 ** (pitch_semitones / 12.0)
        inv = 1.0 / ratio
        filters.append(f"asetrate={int(TARGET_SR * ratio)}")
        filters.append(f"aresample={TARGET_SR}")
        # Chain atempo if ratio exceeds [0.5, 2.0]
        cur = inv
        while cur > 2.0:
            filters.append("atempo=2.0")
            cur /= 2.0
        while cur < 0.5:
            filters.append("atempo=0.5")
            cur /= 0.5
        filters.append(f"atempo={cur:.4f}")

    # Subtle EQ / dynamics shaping per speaking style (real acoustic DSP)
    style_filters = {
        "warm": "lowshelf=g=3:f=180,highshelf=g=-1.5:f=6000",
        "calm": "highshelf=g=-2.5:f=5500,acompressor=threshold=-20dB:ratio=2.2",
        "energetic": "highshelf=g=2.5:f=4000,acompressor=threshold=-16dB:ratio=3.0:makeup=2",
        "authoritative": "lowshelf=g=3.5:f=140,acompressor=threshold=-18dB:ratio=3.5:makeup=1.5",
        "narrative": "equalizer=f=2800:width_type=q:w=1.2:g=1.5,acompressor=threshold=-20dB:ratio=2.5",
    }
    if emotion in style_filters:
        filters.append(style_filters[emotion])

    # Soft loudness normalization + gentle limiter
    filters.append("alimiter=limit=0.95")
    filter_chain = ",".join(filters)

    if ffmpeg_available():
        proc_wav = _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src_wav),
                "-af",
                filter_chain,
                "-ar",
                str(TARGET_SR),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                "-metadata",
                "comment=Generated by VoxForge AI self-hosted TTS engine",
                str(dst_wav),
            ],
            timeout=120,
        )
        if proc_wav.returncode != 0:
            shutil.copy2(src_wav, dst_wav)

        proc_mp3 = _run_cmd(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(dst_wav),
                "-ar",
                str(TARGET_SR),
                "-ac",
                "1",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                "-metadata",
                "artist=VoxForge AI",
                "-metadata",
                "comment=Self-hosted AI synthetic voice output",
                str(dst_mp3),
            ],
            timeout=120,
        )
        if proc_mp3.returncode != 0:
            raise RuntimeError("MP3 encoding failed via FFmpeg.")
    else:
        if src_wav.resolve() != dst_wav.resolve():
            shutil.copy2(src_wav, dst_wav)
        if src_wav.resolve() != dst_mp3.resolve():
            shutil.copy2(src_wav, dst_mp3)

    info = sf.info(str(dst_wav))
    return round(float(info.duration), 3), dst_mp3.stat().st_size


def crossfade_concat(chunks: list[np.ndarray], sample_rate: int = TARGET_SR, crossfade_sec: float = 0.06, pause_sec: float = 0.14) -> np.ndarray:
    """Join synthesized audio chunks smoothly with brief natural pauses and crossfade."""
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    if len(chunks) == 1:
        return chunks[0].astype(np.float32)

    pause = np.zeros(int(sample_rate * pause_sec), dtype=np.float32)
    fade_len = int(sample_rate * crossfade_sec)
    out = chunks[0].astype(np.float32)
    for nxt in chunks[1:]:
        nxt = nxt.astype(np.float32)
        if fade_len > 0 and len(out) > fade_len and len(nxt) > fade_len:
            t = np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
            out_tail = out[-fade_len:] * (1.0 - t)
            nxt_head = nxt[:fade_len] * t
            out = np.concatenate([out[:-fade_len], out_tail + nxt_head * 0.15, pause, nxt[fade_len:]])
        else:
            out = np.concatenate([out, pause, nxt])
    return out
