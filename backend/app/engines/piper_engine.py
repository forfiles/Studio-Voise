from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import settings
from app.engines.base import BaseVoiceEngine, ProgressCallback


class PiperEngine(BaseVoiceEngine):
    """Modular adapter for Piper TTS (ultra-fast local ONNX TTS; no zero-shot voice cloning)."""

    engine_id = "piper-tts"
    display_name = "Piper TTS"
    license_name = "GPL-3.0-or-later (engine); voice model licenses vary"
    commercial_allowed = True
    supports_voice_cloning = False
    supports_languages = ["en", "ar", "fr", "es", "de"]
    min_ram_gb = 2
    recommended_gpu = "CPU-only (real-time ONNX inference)"
    description = "Lightweight local ONNX speech synthesis for fast non-cloned preset voices."

    def _model_files(self):
        d = settings.models_path / "piper"
        if not d.exists():
            return []
        return list(d.glob("*.onnx"))

    def status(self) -> Dict[str, Any]:
        pkg = importlib.util.find_spec("piper") is not None
        models = self._model_files()
        available = pkg and len(models) > 0
        if not pkg:
            msg = "Not installed. Run: pip install piper-tts and place .onnx voice models in backend/models/piper/."
        elif not models:
            msg = "Package installed, waiting for .onnx voice models in backend/models/piper/."
        else:
            msg = f"Ready ({len(models)} local ONNX voice model(s))."
        return {
            "available": available,
            "installed": pkg,
            "loaded": False,
            "device": "cpu",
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
        raise RuntimeError("Piper TTS does not support zero-shot voice cloning. Use SILMA-TTS v1.")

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
        raise RuntimeError(self.status()["status_message"])
