from __future__ import annotations

import os
import platform
from typing import Dict, List, Optional

from app.config import settings
from app.engines.base import BaseVoiceEngine
from app.engines.openvoice_engine import OpenVoiceEngine
from app.engines.piper_engine import PiperEngine
from app.engines.silma_engine import SilmaTTSEngine
from app.engines.xtts_engine import XTTSEngine


class EngineRegistry:
    def __init__(self):
        self._engines: Dict[str, BaseVoiceEngine] = {}
        self._register_defaults()

    def _register_defaults(self):
        for eng in [
            SilmaTTSEngine(),
            XTTSEngine(),
            OpenVoiceEngine(),
            PiperEngine(),
        ]:
            self._engines[eng.engine_id] = eng

    def list_engines(self) -> List[Dict]:
        return [e.metadata() for e in self._engines.values()]

    def get(self, engine_id: Optional[str] = None) -> BaseVoiceEngine:
        eid = engine_id or settings.DEFAULT_ENGINE
        if eid not in self._engines:
            raise ValueError(f"Unknown AI engine: {eid}")
        return self._engines[eid]

    def get_default(self) -> BaseVoiceEngine:
        return self.get(settings.DEFAULT_ENGINE)

    def hardware_info(self) -> Dict:
        info = {
            "platform": platform.platform(),
            "python_version": platform.python_version(),
            "cpu_count": os.cpu_count() or 1,
            "cuda_available": False,
            "gpu_name": None,
            "torch_version": None,
            "active_device": "cpu",
        }
        try:
            import torch

            info["torch_version"] = torch.__version__
            cuda = torch.cuda.is_available()
            info["cuda_available"] = cuda
            if cuda:
                info["gpu_name"] = torch.cuda.get_device_name(0)
            if settings.AI_DEVICE == "cuda" and cuda:
                info["active_device"] = "cuda"
            elif settings.AI_DEVICE == "cpu":
                info["active_device"] = "cpu"
            else:
                info["active_device"] = "cuda" if cuda else "cpu"
        except Exception:
            pass
        return info


registry = EngineRegistry()
