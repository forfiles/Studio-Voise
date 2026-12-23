from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import settings
from app.engines.base import BaseVoiceEngine, ProgressCallback


class OpenVoiceEngine(BaseVoiceEngine):
    """Modular adapter for MyShell OpenVoice v2 (MIT License, EN/ES/FR/ZH/JA/KO)."""

    engine_id = "openvoice-v2"
    display_name = "OpenVoice v2"
    license_name = "MIT License"
    commercial_allowed = True
    supports_voice_cloning = True
    supports_languages = ["en", "es", "fr", "zh", "ja", "ko"]
    min_ram_gb = 8
    recommended_gpu = "NVIDIA GPU 4GB+ VRAM (CPU supported)"
    description = "MIT-licensed decoupled tone-color voice cloning module (note: does not natively support Arabic)."

    def _is_installed(self) -> bool:
        ckpt_dir = settings.models_path / "openvoice_v2"
        return importlib.util.find_spec("openvoice") is not None and ckpt_dir.exists()

    def status(self) -> Dict[str, Any]:
        installed = self._is_installed()
        return {
            "available": installed,
            "installed": installed,
            "loaded": False,
            "device": "cpu",
            "status_message": (
                "Ready"
                if installed
                else "Not installed. Optional module for EN/ES/FR/ZH/JA/KO tone color conversion."
            ),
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
        raise RuntimeError(self.status()["status_message"])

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
