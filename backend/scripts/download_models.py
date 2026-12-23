"""Download and prepare self-hosted AI models locally for VoxForge AI.

Models downloaded (100% open-source, commercial-friendly):
1. silma-ai/silma-tts (Apache 2.0) — 150M-param bilingual Arabic + English zero-shot voice cloning
   Extracts compact EMA inference weights (~600 MB safetensors) to reduce RAM footprint.
2. charactr/vocos-mel-24khz (MIT) — Neural vocoder converting mel-spectrograms to 24 kHz audio (~54 MB)
3. faster-whisper 'tiny' (MIT) — Local speech-to-text for auto-transcribing uploaded voice clips (~75 MB)
"""
from __future__ import annotations

import os
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BACKEND_DIR / "models"


def _download_file(url: str, dst: Path):
    """Resumable direct HTTPS download (avoids Windows hf_xet hangs)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if shutil.which("curl.exe") or shutil.which("curl"):
        curl_bin = shutil.which("curl.exe") or "curl"
        proc = subprocess.run(
            [curl_bin, "-L", "--fail", "--retry", "5", "-C", "-", "-o", str(dst), url],
            check=False,
        )
        if proc.returncode == 0:
            return
    with urllib.request.urlopen(url, timeout=60) as resp, open(dst, "wb") as out:
        shutil.copyfileobj(resp, out, length=1024 * 1024)


def download_silma_model(keep_raw: bool = False):
    target_dir = MODELS_DIR / "silma"
    target_dir.mkdir(parents=True, exist_ok=True)
    ema_path = target_dir / "model_ema.safetensors"
    vocab_path = target_dir / "vocab.txt"
    config_path = target_dir / "config.yaml"

    if ema_path.exists() and vocab_path.exists() and config_path.exists():
        print(f"[OK] SILMA-TTS compact EMA model already present at {ema_path} ({ema_path.stat().st_size/1e6:.1f} MB)")
        return

    print("[1/3] Downloading silma-ai/silma-tts metadata (config.yaml, vocab.txt)...")
    for fname in ("config.yaml", "vocab.txt"):
        dst = target_dir / fname
        if not dst.exists():
            _download_file(f"https://huggingface.co/silma-ai/silma-tts/resolve/main/{fname}", dst)

    raw_pt = target_dir / "model.pt"
    print("[1/3] Downloading silma-ai/silma-tts/model.pt (~2.6 GB, one-time resumable download)...")
    _download_file("https://huggingface.co/silma-ai/silma-tts/resolve/main/model.pt", raw_pt)
    print(f"      Downloaded to: {raw_pt}")

    print("[1/3] Extracting compact inference-only EMA weights to safetensors...")
    import torch
    from safetensors.torch import save_file

    ckpt = torch.load(raw_pt, map_location="cpu", weights_only=False)
    if isinstance(ckpt, dict):
        print(f"      Checkpoint keys: {list(ckpt.keys())}")
        if "ema_model_state_dict" in ckpt:
            state = ckpt["ema_model_state_dict"]
        elif "model_state_dict" in ckpt:
            state = ckpt["model_state_dict"]
        else:
            state = ckpt
    else:
        raise RuntimeError(f"Unexpected checkpoint type: {type(ckpt)}")

    # Strip ema_model./module. prefixes and keep float32 tensors only
    cleaned = {}
    for k, v in state.items():
        if not isinstance(v, torch.Tensor):
            continue
        if k in ("initted", "step"):
            continue
        nk = k
        if nk.startswith("ema_model."):
            nk = nk[len("ema_model.") :]
        if nk.startswith("module."):
            nk = nk[len("module.") :]
        cleaned[nk] = v.detach().cpu().contiguous()

    save_file(cleaned, str(ema_path))
    print(f"[OK] Saved compact inference checkpoint: {ema_path} ({ema_path.stat().st_size/1e6:.1f} MB, {len(cleaned)} tensors)")

    # Free disk space by removing huge cached optimizer checkpoint unless requested
    if not keep_raw:
        try:
            del ckpt, state, cleaned
            real_pt = Path(os.path.realpath(raw_pt))
            if real_pt.exists():
                real_pt.unlink()
                print(f"      Removed raw training blob {real_pt.name} to reclaim ~2.6 GB disk space.")
        except Exception as e:
            print(f"      Note: could not remove cached raw blob: {e}")


def download_vocos():
    from huggingface_hub import hf_hub_download

    target_dir = MODELS_DIR / "vocos"
    target_dir.mkdir(parents=True, exist_ok=True)
    if (target_dir / "pytorch_model.bin").exists() and (target_dir / "config.yaml").exists():
        print(f"[OK] Vocos 24kHz vocoder already present at {target_dir}")
        return

    print("[2/3] Downloading charactr/vocos-mel-24khz (~54 MB, MIT)...")
    for fname in ("config.yaml", "pytorch_model.bin"):
        cached = hf_hub_download(repo_id="charactr/vocos-mel-24khz", filename=fname)
        shutil.copy2(cached, target_dir / fname)
    print(f"[OK] Vocos saved to {target_dir}")


def download_whisper(model_size: str = "tiny"):
    print(f"[3/3] Preloading faster-whisper '{model_size}' (~75 MB, MIT)...")
    from faster_whisper import WhisperModel

    cache_dir = MODELS_DIR / "whisper"
    cache_dir.mkdir(parents=True, exist_ok=True)
    _ = WhisperModel(model_size, device="cpu", compute_type="int8", download_root=str(cache_dir))
    print(f"[OK] faster-whisper '{model_size}' ready in {cache_dir}")


def main():
    keep_raw = "--keep-raw" in sys.argv
    whisper_size = os.getenv("WHISPER_MODEL_SIZE", "tiny")
    download_silma_model(keep_raw=keep_raw)
    download_vocos()
    download_whisper(whisper_size)
    print("\nAll self-hosted AI models are downloaded and ready!")


if __name__ == "__main__":
    main()
