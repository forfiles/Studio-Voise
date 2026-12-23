from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import settings
from app.engines.base import BaseVoiceEngine, ProgressCallback


class XTTSEngine(BaseVoiceEngine):
    """Modular adapter for Coqui XTTS-v2 (idiap/coqui-ai-TTS).

    IMPORTANT: XTTS-v2 model weights are distributed under the Coqui Public Model
    License (CPML), which restricts commercial use without a separate license.
    """

    engine_id = "xtts-v2"
    display_name = "Coqui XTTS-v2"
    license_name = "CPML (Non-Commercial unless licensed)"
    commercial_allowed = False
    supports_voice_cloning = True
    supports_languages = [
        "en", "ar", "es", "fr", "de", "it", "pt", "pl", "tr", "ru", "nl", "cs", "zh", "ja", "hu", "ko", "hi"
    ]
    min_ram_gb = 16
    recommended_gpu = "NVIDIA GPU with 8GB+ VRAM recommended"
    description = "17-language zero-shot voice cloning engine (optional pluggable module; requires coqui-tts & CPML compliance)."

    def __init__(self):
        self._model = None

    def _is_installed(self) -> bool:
        return importlib.util.find_spec("TTS") is not None

    def status(self) -> Dict[str, Any]:
        installed = self._is_installed()
        allowed = settings.ALLOW_NONCOMMERCIAL_MODELS
        ready = installed and allowed
        msg = "Ready"
        if not installed:
            msg = "Not installed. Run: pip install coqui-tts (recommended on GPU server with 16GB+ RAM)."
        elif not allowed:
            msg = "Installed, but ALLOW_NONCOMMERCIAL_MODELS=false blocks CPML weights by default."
        return {
            "available": ready,
            "installed": installed,
            "loaded": self._model is not None,
            "device": "cuda" if settings.AI_DEVICE == "cuda" else "auto",
            "status_message": msg,
        }

    def prepare_voice(
        self,
        raw_audio_path: Path,
        processed_wav_path: Path,
        embedding_path: Path,
        reference_text: str = "",
        language: str = "auto",
        on_progress: Optional[ProgressCallback] = None,
    ) -> Dict[str, Any]:
        if not self.status()["available"]:
            raise RuntimeError(self.status()["status_message"])
        raise RuntimeError("XTTS-v2 weights are not enabled in this environment. Use silma-tts or enable coqui-tts + ALLOW_NONCOMMERCIAL_MODELS=true.")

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
        if not self.status()["available"]:
            raise RuntimeError(self.status()["status_message"])
        import torch
        from TTS.api import TTS

        if self._model is None:
            dev = "cuda" if torch.cuda.is_available() and settings.AI_DEVICE != "cpu" else "cpu"
            self._model = TTS("tts_models/multilingual/multi-dataset/xtts_v2").to(dev)

        lang = language if language != "auto" else "en"
        if on_progress:
            on_progress(40, "synthesizing", "Generating speech with XTTS-v2...")
        output_wav_path.parent.mkdir(parents=True, exist_ok=True)
        self._model.tts_to_file(
            text=text,
            speaker_wav=str(reference_wav_path),
            language=lang,
            file_path=str(output_wav_path),
            speed=speed,
        )
        return {"engine_id": self.engine_id, "language": lang}
