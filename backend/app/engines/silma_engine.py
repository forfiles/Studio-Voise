from __future__ import annotations

import json
import logging
import random
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import soundfile as sf
import yaml

from app.audio_utils import TARGET_SR, crossfade_concat
from app.config import settings
from app.engines.base import BaseVoiceEngine, ProgressCallback
from app.text_utils import chunk_text, detect_language

logger = logging.getLogger("voxforge.silma")

EMOTION_PROFILES: Dict[str, Dict[str, float]] = {
    "neutral": {"cfg_delta": 0.0, "speed_mult": 1.0, "pause_sec": 0.14},
    "calm": {"cfg_delta": -0.25, "speed_mult": 0.93, "pause_sec": 0.22},
    "warm": {"cfg_delta": -0.1, "speed_mult": 0.96, "pause_sec": 0.18},
    "energetic": {"cfg_delta": 0.35, "speed_mult": 1.07, "pause_sec": 0.10},
    "authoritative": {"cfg_delta": 0.45, "speed_mult": 0.94, "pause_sec": 0.20},
    "narrative": {"cfg_delta": 0.15, "speed_mult": 0.97, "pause_sec": 0.20},
}


class SilmaTTSEngine(BaseVoiceEngine):
    """Self-hosted SILMA-TTS v1 (150M-param F5-TTS DiT, Apache 2.0).

    - Bilingual Arabic (MSA/Fusha) & English zero-shot voice cloning
    - 100% local PyTorch inference (CUDA when available, CPU fallback)
    - Uses local faster-whisper 'tiny' (MIT) for automatic reference transcription
    """

    engine_id = "silma-tts"
    display_name = "SILMA-TTS v1 (Arabic + English)"
    license_name = "Apache 2.0 (commercial use permitted)"
    commercial_allowed = True
    supports_voice_cloning = True
    supports_languages = ["ar", "en"]
    min_ram_gb = 4
    recommended_gpu = "Optional CUDA GPU (RTF ~0.12 on RTX 4090; CPU fallback supported)"
    description = (
        "Lightweight 150M-parameter diffusion-transformer (F5-TTS architecture) supporting "
        "bilingual Arabic & English instant zero-shot voice cloning with Apache 2.0 licensing."
    )

    def __init__(self):
        self._lock = threading.RLock()
        self._model = None
        self._vocoder = None
        self._device: Optional[str] = None
        self._whisper = None
        self._loaded_at: Optional[float] = None
        self._vocab_char_map: Optional[Dict[str, int]] = None

    @property
    def silma_dir(self) -> Path:
        return settings.models_path / "silma"

    @property
    def vocos_dir(self) -> Path:
        return settings.models_path / "vocos"

    @property
    def whisper_dir(self) -> Path:
        return settings.models_path / "whisper"

    def _checkpoint_path(self) -> Optional[Path]:
        ema = self.silma_dir / "model_ema.safetensors"
        if ema.exists():
            return ema
        raw = self.silma_dir / "model.pt"
        if raw.exists():
            return raw
        return None

    def _resolve_device(self) -> str:
        import torch

        if settings.AI_DEVICE == "cpu":
            return "cpu"
        if settings.AI_DEVICE == "cuda" and torch.cuda.is_available():
            return "cuda"
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _find_cached_whisper_dir(self) -> Optional[Path]:
        if self.whisper_dir.exists() and any(self.whisper_dir.rglob("model.bin")):
            return self.whisper_dir
        hf_hub = Path.home() / ".cache" / "huggingface" / "hub" / f"models--Systran--faster-whisper-{settings.WHISPER_MODEL_SIZE}"
        if hf_hub.exists() and any(hf_hub.rglob("model.bin")):
            return hf_hub
        return None

    def status(self) -> Dict[str, Any]:
        ckpt = self._checkpoint_path()
        vocab = self.silma_dir / "vocab.txt"
        cfg = self.silma_dir / "config.yaml"
        vocos_ok = (self.vocos_dir / "pytorch_model.bin").exists() and (self.vocos_dir / "config.yaml").exists()
        installed = ckpt is not None and vocab.exists() and cfg.exists() and vocos_ok

        size_mb = round(ckpt.stat().st_size / 1e6, 1) if ckpt and ckpt.exists() else 0.0
        dev = self._device or "cpu"
        try:
            dev = self._resolve_device()
        except Exception:
            pass

        if installed:
            msg = f"Ready ({size_mb} MB compact weights, device={dev})."
        else:
            missing = []
            if ckpt is None:
                missing.append("model_ema.safetensors")
            if not vocab.exists():
                missing.append("vocab.txt")
            if not cfg.exists():
                missing.append("config.yaml")
            if not vocos_ok:
                missing.append("vocos-mel-24khz")
            msg = f"Missing local model files: {', '.join(missing)}. Run backend/scripts/download_models.py."

        return {
            "available": installed,
            "installed": installed,
            "loaded": self._model is not None,
            "device": dev,
            "model_size_mb": size_mb,
            "whisper_ready": self._find_cached_whisper_dir() is not None,
            "status_message": msg,
        }

    def _ensure_loaded(self, on_progress: Optional[ProgressCallback] = None):
        with self._lock:
            if self._model is not None and self._vocoder is not None:
                return

            st = self.status()
            if not st["installed"]:
                raise RuntimeError(st["status_message"])

            if on_progress:
                on_progress(5, "loading_model", "Loading self-hosted SILMA-TTS v1 & Vocos vocoder...")

            import torch
            from safetensors.torch import load_file
            from silma_tts.model import CFM, DiT
            from silma_tts.model.utils import get_tokenizer
            from vocos import Vocos

            device = self._resolve_device()
            self._device = device

            # Moderate CPU thread count so host stays responsive
            if device == "cpu":
                try:
                    n_threads = max(1, min(4, (torch.get_num_threads() or 4)))
                    torch.set_num_threads(n_threads)
                except Exception:
                    pass

            cfg_data = yaml.safe_load((self.silma_dir / "config.yaml").read_text(encoding="utf-8"))
            model_cfg = cfg_data["model"]
            arch = dict(model_cfg["arch"])
            mel_spec_cfg = dict(model_cfg["mel_spec"])

            vocab_file = str(self.silma_dir / "vocab.txt")
            vocab_char_map, vocab_size = get_tokenizer(vocab_file, "custom")
            self._vocab_char_map = vocab_char_map

            mel_kwargs = {
                "target_sample_rate": mel_spec_cfg.get("target_sample_rate", 24000),
                "n_mel_channels": mel_spec_cfg.get("n_mel_channels", 100),
                "hop_length": mel_spec_cfg.get("hop_length", 256),
                "win_length": mel_spec_cfg.get("win_length", 1024),
                "n_fft": mel_spec_cfg.get("n_fft", 1024),
                "mel_spec_type": mel_spec_cfg.get("mel_spec_type", "vocos"),
            }

            model = CFM(
                transformer=DiT(**arch, text_num_embeds=vocab_size, mel_dim=mel_kwargs["n_mel_channels"]),
                mel_spec_kwargs=mel_kwargs,
                vocab_char_map=vocab_char_map,
            )

            ckpt_path = self._checkpoint_path()
            assert ckpt_path is not None
            if ckpt_path.suffix == ".safetensors":
                state = load_file(str(ckpt_path), device="cpu")
            else:
                raw = torch.load(str(ckpt_path), map_location="cpu", weights_only=False)
                state = raw.get("ema_model_state_dict") or raw.get("model_state_dict") or raw
                cleaned = {}
                for k, v in state.items():
                    if not isinstance(v, torch.Tensor) or k in ("initted", "step"):
                        continue
                    nk = k.removeprefix("ema_model.").removeprefix("module.")
                    cleaned[nk] = v
                state = cleaned

            model.load_state_dict(state, strict=False)
            dtype = torch.float16 if device == "cuda" else torch.float32
            model = model.to(device=device, dtype=dtype).eval()

            # Load local Vocos 24kHz vocoder
            vocos_cfg = str(self.vocos_dir / "config.yaml")
            vocos_bin = str(self.vocos_dir / "pytorch_model.bin")
            vocoder = Vocos.from_hparams(vocos_cfg)
            vocoder_state = torch.load(vocos_bin, map_location="cpu", weights_only=True)
            vocoder.load_state_dict(vocoder_state, strict=False)
            vocoder = vocoder.to(device=device).eval()

            self._model = model
            self._vocoder = vocoder
            self._loaded_at = time.time()
            logger.info("Loaded SILMA-TTS v1 & Vocos on %s (vocab=%d)", device, vocab_size)

    def _transcribe_local(self, wav_path: Path, language: str = "auto") -> tuple[str, str]:
        """Auto-transcribe reference clip locally with faster-whisper (MIT, offline)."""
        if not settings.SILMA_ENABLE_AUTO_TRANSCRIBE:
            return "", language if language != "auto" else "en"

        try:
            from faster_whisper import WhisperModel

            self.whisper_dir.mkdir(parents=True, exist_ok=True)
            with self._lock:
                if self._whisper is None:
                    cached = self._find_cached_whisper_dir()
                    if cached is not None and cached != self.whisper_dir:
                        snap = next(cached.glob("snapshots/*"), None)
                        model_ref = str(snap) if snap and (snap / "model.bin").exists() else settings.WHISPER_MODEL_SIZE
                        self._whisper = WhisperModel(model_ref, device="cpu", compute_type="int8", local_files_only=True)
                    else:
                        self._whisper = WhisperModel(
                            settings.WHISPER_MODEL_SIZE,
                            device="cpu",
                            compute_type="int8",
                            download_root=str(self.whisper_dir),
                        )
                # Read audio via soundfile & resample to 16 kHz mono float32 (avoids PyAV metadata_errors incompatibility)
                audio_np, sr_in = sf.read(str(wav_path), dtype="float32")
                if audio_np.ndim > 1:
                    audio_np = audio_np.mean(axis=1)
                if sr_in != 16000:
                    from scipy import signal as sp_signal

                    audio_np = sp_signal.resample(audio_np, int(len(audio_np) * 16000 / sr_in)).astype(np.float32)

                lang_arg = language if language in ("ar", "en") else None
                segments, info = self._whisper.transcribe(
                    audio_np,
                    language=lang_arg,
                    beam_size=1,
                    vad_filter=True,
                )
                text = " ".join(seg.text.strip() for seg in segments).strip()
                det_lang = info.language if info and info.language in ("ar", "en") else detect_language(text)
                return text, det_lang
        except Exception as exc:
            logger.warning("Local Whisper transcription failed: %s", exc)
            return "", language if language != "auto" else "en"

    def prepare_voice(
        self,
        raw_audio_path: Path,
        processed_wav_path: Path,
        embedding_path: Path,
        reference_text: str = "",
        language: str = "auto",
        on_progress: Optional[ProgressCallback] = None,
    ) -> Dict[str, Any]:
        # Validate WAV readability
        wav, sr = sf.read(str(processed_wav_path), dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(axis=1)
        dur = round(len(wav) / float(sr), 3)

        ref_text = reference_text.strip()
        ref_source = "user"
        det_lang = language if language in ("ar", "en") else "en"

        if not ref_text:
            if on_progress:
                on_progress(35, "transcribing_reference", "Auto-transcribing reference speech locally with Whisper...")
            ref_text, det_lang = self._transcribe_local(processed_wav_path, language=language)
            ref_source = "auto" if ref_text else "none"
        else:
            det_lang = detect_language(ref_text) if language == "auto" else language

        if on_progress:
            on_progress(80, "extracting_voice_profile", "Computing reference conditioning metadata & acoustic profile...")

        # Save structured voice profile metadata
        profile = {
            "engine_id": self.engine_id,
            "sample_rate": sr,
            "duration_sec": dur,
            "rms": round(float(np.sqrt(np.mean(wav ** 2))), 5),
            "peak": round(float(np.max(np.abs(wav))), 5),
            "reference_text": ref_text,
            "reference_text_source": ref_source,
            "detected_language": det_lang,
            "created_at": time.time(),
        }
        embedding_path.parent.mkdir(parents=True, exist_ok=True)
        embedding_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")

        if on_progress:
            on_progress(100, "voice_ready", "Voice profile saved.")
        return profile

    def synthesize(
        self,
        text: str,
        reference_wav_path: Path,
        reference_text: str,
        output_wav_path: Path,
        language: str = "auto",
        speed: float = 1.0,
        stability: float = 0.6,
        emotion: str = "neutral",
        nfe_step: int = 16,
        seed: Optional[int] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Dict[str, Any]:
        import torch

        self._ensure_loaded(on_progress=on_progress)

        # Read reference audio at 24 kHz mono
        ref_wav, ref_sr = sf.read(str(reference_wav_path), dtype="float32")
        if ref_wav.ndim > 1:
            ref_wav = ref_wav.mean(axis=1)
        if ref_sr != TARGET_SR:
            from scipy import signal

            ref_wav = signal.resample(ref_wav, int(len(ref_wav) * TARGET_SR / ref_sr)).astype(np.float32)

        # Target RMS scaling
        target_rms = 0.1
        ref_rms = float(np.sqrt(np.mean(ref_wav ** 2)))
        if 1e-5 < ref_rms < target_rms:
            ref_wav = ref_wav * (target_rms / ref_rms)
        ref_wav = np.clip(ref_wav, -0.98, 0.98)

        # Ensure clean reference text
        ref_txt = (reference_text or "").strip()
        if not ref_txt:
            # Try auto-transcribe on the fly if missing
            ref_txt, _ = self._transcribe_local(reference_wav_path, language=language)
        if ref_txt and ref_txt[-1] not in ".!?؟;":
            ref_txt += "."
        if ref_txt:
            ref_txt += " "

        # Map stability (0..1) and emotion profile to real inference parameters
        emo = EMOTION_PROFILES.get(emotion, EMOTION_PROFILES["neutral"])
        cfg_strength = max(1.0, min(4.0, 1.2 + stability * 2.0 + emo["cfg_delta"]))
        eff_speed = max(0.5, min(2.0, speed * emo["speed_mult"]))
        pause_sec = emo["pause_sec"]

        chunks = chunk_text(text, max_chars=settings.SILMA_MAX_CHUNK_CHARS)
        if not chunks:
            raise ValueError("Input text is empty after normalization.")

        if seed is None:
            seed = random.randint(0, 2**31 - 1)
        torch.manual_seed(seed)
        np.random.seed(seed % (2**32 - 1))

        device = self._device or "cpu"
        dtype = torch.float16 if device == "cuda" else torch.float32
        hop_length = 256
        audio_tensor = torch.from_numpy(ref_wav).unsqueeze(0).to(device=device, dtype=torch.float32)
        ref_mel_len = audio_tensor.shape[-1] // hop_length
        ref_text_bytes = max(1, len(ref_txt.encode("utf-8")))

        generated_waves: List[np.ndarray] = []

        with self._lock, torch.inference_mode():
            for idx, chunk in enumerate(chunks):
                if on_progress:
                    pct = 10.0 + (idx / float(len(chunks))) * 85.0
                    on_progress(
                        pct,
                        "synthesizing",
                        f"Synthesizing chunk {idx + 1} of {len(chunks)} on {device.upper()}...",
                    )

                gen_text = chunk.strip()
                gen_text_bytes = max(1, len(gen_text.encode("utf-8")))
                # Guard duration ratio for short strings
                local_speed = eff_speed
                if gen_text_bytes < 12:
                    local_speed = min(local_speed, 0.55)

                # Calculate expected target mel frames from speaking rate of reference clip
                gen_frames = int(ref_mel_len / ref_text_bytes * gen_text_bytes / local_speed)
                gen_frames = max(48, min(gen_frames, 1800))
                total_duration = ref_mel_len + gen_frames

                full_text = f"{ref_txt}{gen_text}"
                generated, _ = self._model.sample(
                    cond=audio_tensor.to(dtype=dtype),
                    text=[full_text],
                    duration=total_duration,
                    steps=nfe_step,
                    cfg_strength=cfg_strength,
                    sway_sampling_coef=-1.0,
                )

                generated_mel = generated[:, ref_mel_len:, :].float()
                generated_mel = generated_mel.permute(0, 2, 1)  # [1, 100, T]
                wave = self._vocoder.decode(generated_mel)
                wave_np = wave.squeeze().detach().cpu().numpy().astype(np.float32)

                # Rescale back gently if original reference was softer
                if 1e-5 < ref_rms < target_rms:
                    wave_np = wave_np * min(1.0, (ref_rms / target_rms) * 1.15)
                # Normalize peak cleanly without clipping
                peak = float(np.max(np.abs(wave_np))) if len(wave_np) else 0.0
                if peak > 0.96:
                    wave_np = wave_np * (0.95 / peak)

                generated_waves.append(wave_np)

        if on_progress:
            on_progress(96, "decoding_audio", "Joining audio segments...")

        final_wav = crossfade_concat(
            generated_waves,
            sample_rate=TARGET_SR,
            crossfade_sec=0.05,
            pause_sec=pause_sec,
        )
        # Gentle peak normalization for consistent playback loudness
        if len(final_wav) > 0:
            peak = float(np.max(np.abs(final_wav)))
            if peak > 0.02:
                final_wav = final_wav * (0.88 / peak)

        output_wav_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(output_wav_path), final_wav, TARGET_SR, subtype="PCM_16")

        if on_progress:
            on_progress(100, "synthesized", "Speech synthesis complete.")

        return {
            "engine_id": self.engine_id,
            "device": device,
            "seed": seed,
            "chunks": len(chunks),
            "cfg_strength": round(cfg_strength, 2),
            "effective_speed": round(eff_speed, 2),
            "duration_sec": round(len(final_wav) / float(TARGET_SR), 3),
        }
