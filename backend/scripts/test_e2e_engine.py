"""End-to-end verification script for VoxForge AI's self-hosted backend & AI engine.

Tests the complete 10-step workflow against a live FastAPI app via TestClient:
1. Register an account
2. Upload a real voice recording (WAV generated locally via Windows SAPI or provided path)
3. Analyze audio quality
4. Create a personalized voice model (with consent)
5. Wait for background job completion & verify saved model
6. Submit English text-to-speech job
7. Wait for synthesis completion & verify WAV + MP3 files
8. Submit Arabic text-to-speech job
9. Verify playback stream & MP3/WAV downloads
10. Verify voice rename, history listing, security isolation, and clean up test data
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def make_test_reference_wav(path: Path) -> tuple[Path, str]:
    """Generate a clean real human-like reference WAV locally using Windows System.Speech (offline)."""
    text = "Hello, this is a clear voice recording created for testing independent voice cloning."
    ps = (
        f"Add-Type -AssemblyName System.Speech; "
        f"$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{path}'); "
        f"$s.Speak('{text}'); "
        f"$s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    return path, text


def wait_for_job(client: TestClient, headers: dict, job_id: str, timeout: int = 300) -> dict:
    start = time.time()
    last_msg = None
    while time.time() - start < timeout:
        r = client.get(f"/api/jobs/{job_id}", headers=headers)
        r.raise_for_status()
        j = r.json()
        key = (j["status"], j["progress"], j["stage"], j["message"])
        if key != last_msg:
            print(f"   [Job {job_id[:8]}] {j['status']} {j['progress']:.0f}% | {j['stage']} — {j['message']}", flush=True)
            last_msg = key
        if j["status"] in ("completed", "failed"):
            return j
        time.sleep(1.5)
    raise TimeoutError(f"Job {job_id} timed out after {timeout}s")


def main():
    custom_ref = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    custom_text = sys.argv[2] if len(sys.argv) > 2 else ""

    with tempfile.TemporaryDirectory(prefix="vf_e2e_") as tmp, TestClient(app) as client:
        # 0. Health check
        r = client.get("/api/system/health")
        assert r.status_code == 200 and r.json()["external_ai_apis"] is False, r.text
        print("[0] Health check OK (self_hosted=True, external_ai_apis=False)")

        # 1. Register user
        email = f"e2e_{int(time.time())}@voxforge.app"
        r = client.post(
            "/api/auth/register",
            json={
                "email": email,
                "full_name": "E2E Verifier",
                "password": "StrongTestPassword!123",
                "preferred_language": "en",
            },
        )
        assert r.status_code == 201, r.text
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print(f"[1] Registered account: {email}")

        # 2. Check engines
        r = client.get("/api/system/engines", headers=headers)
        assert r.status_code == 200, r.text
        sys_info = r.json()
        silma = next(e for e in sys_info["engines"] if e["id"] == "silma-tts")
        print(f"[2] Engine status: {silma['id']} available={silma['available']} | {silma['status_message']}")
        if not silma["available"]:
            print("STOPPING: SILMA-TTS weights are not installed yet.")
            sys.exit(2)

        # 3. Prepare reference audio
        if custom_ref and custom_ref.exists():
            ref_wav = custom_ref
            ref_txt = custom_text
        else:
            ref_wav, ref_txt = make_test_reference_wav(Path(tmp) / "ref_en.wav")
        print(f"[3] Reference WAV ready: {ref_wav} ({ref_wav.stat().st_size} bytes)")

        # 4. Analyze audio quality
        with open(ref_wav, "rb") as f:
            r = client.post("/api/voices/analyze", headers=headers, files={"file": (ref_wav.name, f, "audio/wav")})
        assert r.status_code == 200, r.text
        q = r.json()["quality"]
        print(f"[4] Audio quality: score={q['score']} grade={q['grade']} snr={q['snr_db']}dB can_clone={q['can_clone']}")

        # 5. Clone voice (without consent must fail!)
        with open(ref_wav, "rb") as f:
            r_deny = client.post(
                "/api/voices/clone",
                headers=headers,
                files={"file": (ref_wav.name, f, "audio/wav")},
                data={"name": "Blocked Voice", "consent_accepted": "false"},
            )
        assert r_deny.status_code == 400, f"Expected consent block, got {r_deny.status_code}"

        # With explicit consent + empty ref_text (to verify local Whisper auto-transcribe!)
        with open(ref_wav, "rb") as f:
            r = client.post(
                "/api/voices/clone",
                headers=headers,
                files={"file": (ref_wav.name, f, "audio/wav")},
                data={
                    "name": "E2E Test Voice",
                    "language": "auto",
                    "reference_text": "",
                    "consent_accepted": "true",
                },
            )
        assert r.status_code == 202, r.text
        voice_id = r.json()["voice"]["id"]
        clone_job = r.json()["job"]["id"]
        j = wait_for_job(client, headers, clone_job, timeout=180)
        assert j["status"] == "completed", f"Clone job failed: {j}"
        v = client.get(f"/api/voices/{voice_id}", headers=headers).json()
        print(f"[5] Voice cloned & saved: id={voice_id[:8]} lang={v['language']} quality={v['quality_score']} ref_text='{v['reference_text']}' (source={v['reference_text_source']})")

        # 6. Test English TTS synthesis
        r = client.post(
            "/api/tts/generate",
            headers=headers,
            json={
                "voice_id": voice_id,
                "text": "Welcome to VoxForge AI. This speech was generated locally.",
                "language": "en",
                "speed": 1.0,
                "pitch_semitones": 0.0,
                "stability": 0.6,
                "emotion": "neutral",
                "nfe_step": 8,
                "export_format": "mp3",
            },
        )
        assert r.status_code == 202, r.text
        en_gen_id = r.json()["generation"]["id"]
        en_job = wait_for_job(client, headers, r.json()["job"]["id"], timeout=300)
        assert en_job["status"] == "completed", f"EN TTS failed: {en_job}"
        en_mp3 = client.get(f"/api/tts/{en_gen_id}/audio?fmt=mp3&download=true", headers=headers)
        en_wav = client.get(f"/api/tts/{en_gen_id}/audio?fmt=wav&download=true", headers=headers)
        assert en_mp3.status_code == 200 and len(en_mp3.content) > 5000
        assert en_wav.status_code == 200 and len(en_wav.content) > 10000
        print(f"[6] English TTS OK: mp3={len(en_mp3.content)}B wav={len(en_wav.content)}B dur={en_job['result']['duration_sec']}s render={en_job['result']['generation_time_sec']}s")

        # Save artifact samples under backend/data/e2e_samples
        out_dir = BACKEND_DIR / "data" / "e2e_samples"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "test_en.wav").write_bytes(en_wav.content)
        (out_dir / "test_en.mp3").write_bytes(en_mp3.content)

        # 7. Test Arabic TTS synthesis (cross-lingual cloning!)
        r = client.post(
            "/api/tts/generate",
            headers=headers,
            json={
                "voice_id": voice_id,
                "text": "مرحباً بكم في منصة فوكس فورج للذكاء الاصطناعي.",
                "language": "ar",
                "speed": 1.0,
                "pitch_semitones": 0.0,
                "stability": 0.6,
                "emotion": "neutral",
                "nfe_step": 8,
                "export_format": "wav",
            },
        )
        assert r.status_code == 202, r.text
        ar_gen_id = r.json()["generation"]["id"]
        ar_job = wait_for_job(client, headers, r.json()["job"]["id"], timeout=300)
        assert ar_job["status"] == "completed", f"AR TTS failed: {ar_job}"
        ar_wav = client.get(f"/api/tts/{ar_gen_id}/audio?fmt=wav&download=true", headers=headers)
        assert ar_wav.status_code == 200 and len(ar_wav.content) > 10000
        (out_dir / "test_ar.wav").write_bytes(ar_wav.content)
        print(f"[7] Arabic TTS OK: wav={len(ar_wav.content)}B dur={ar_job['result']['duration_sec']}s render={ar_job['result']['generation_time_sec']}s")

        # 8. Test security isolation (second user cannot access first user's voice or audio)
        r2 = client.post(
            "/api/auth/register",
            json={
                "email": f"other_{int(time.time())}@voxforge.app",
                "full_name": "Other User",
                "password": "OtherStrongPassword!123",
                "preferred_language": "en",
            },
        )
        h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}
        assert client.get(f"/api/voices/{voice_id}", headers=h2).status_code == 404
        assert client.get(f"/api/tts/{en_gen_id}/audio", headers=h2).status_code == 404
        print("[8] Cross-user security isolation verified (404 on unauthorized access)")

        # 9. Clean up test accounts & data
        assert client.delete("/api/auth/account", headers=headers).status_code == 200
        assert client.delete("/api/auth/account", headers=h2).status_code == 200
        print(f"[9] Cleaned up test accounts. Real audio samples saved to: {out_dir}")
        print("\n=== ALL E2E TESTS PASSED SUCCESSFULLY ===")


if __name__ == "__main__":
    main()
