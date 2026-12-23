from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ProgressCallback = Callable[[float, str, str], None]


class BaseVoiceEngine(ABC):
    """Abstract interface allowing voice cloning/TTS models to be swapped cleanly."""

    engine_id: str = "base"
    display_name: str = "Base Engine"
    license_name: str = "Unknown"
    commercial_allowed: bool = False
    supports_voice_cloning: bool = False
    supports_languages: List[str] = []
    min_ram_gb: int = 4
    recommended_gpu: str = "Optional NVIDIA CUDA GPU (CPU fallback supported)"
    description: str = ""

    @abstractmethod
    def status(self) -> Dict[str, Any]:
        """Return real runtime availability, loaded state, device, and model details."""

    @abstractmethod
    def prepare_voice(
        self,
        raw_audio_path: Path,
        processed_wav_path: Path,
        embedding_path: Path,
        reference_text: str = "",
        language: str = "auto",
        on_progress: Optional[ProgressCallback] = None,
    ) -> Dict[str, Any]:
        """Process uploaded audio and persist voice profile/embedding/reference data."""

    @abstractmethod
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
        """Synthesize speech WAV using the cloned voice profile."""

    def metadata(self) -> Dict[str, Any]:
        st = self.status()
        return {
            "id": self.engine_id,
            "name": self.display_name,
            "license": self.license_name,
            "commercial_allowed": self.commercial_allowed,
            "supports_voice_cloning": self.supports_voice_cloning,
            "languages": self.supports_languages,
            "min_ram_gb": self.min_ram_gb,
            "recommended_gpu": self.recommended_gpu,
            "description": self.description,
            **st,
        }
