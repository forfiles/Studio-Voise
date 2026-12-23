# VoxForge AI — Independent Self-Hosted Voice Cloning & Text-to-Speech Platform

A complete, privacy-first, **100% self-hosted** AI voice cloning and bilingual **Arabic / English** text-to-speech web application.  
**Zero external commercial speech APIs** (no ElevenLabs, OpenAI, Google Cloud TTS, Amazon Polly, or Azure Speech).

---

## Key Features

- **Fully Independent AI Engine**: Modular FastAPI + PyTorch inference engine with **SILMA-TTS v1** (Apache 2.0, 150M-param F5-TTS DiT) and **Vocos 24 kHz** vocoder, plus local **faster-whisper** auto-transcription for uploaded reference clips.
- **Pluggable Engine Architecture**: Swap or upgrade AI models behind `backend/app/engines/base.py` without changing the frontend. Includes ready adapters for:
  - `silma-tts` (**Primary**, Apache 2.0 — bilingual Arabic & English zero-shot voice cloning)
  - `xtts-v2` (*Optional*, **CPML — non-commercial unless licensed**; blocked by default via `ALLOW_NONCOMMERCIAL_MODELS=false`)
  - `openvoice-v2` (*Optional*, MIT — EN/ES/FR/ZH/JA/KO tone color conversion)
  - `piper-tts` (*Optional*, GPL-3.0-or-later engine — fast local preset ONNX synthesis)
- **Minimalist Monochrome SaaS UI**: Pure white background, black action buttons, subtle gray borders, responsive desktop/tablet/mobile layouts, and full **Arabic RTL / English LTR** switching.
- **Voice Cloning Studio**:
  - Upload **MP3, WAV, M4A, or FLAC** via drag-and-drop or the **Upload Your Voice** button.
  - Record live directly from the microphone with real-time waveform visualization (encoded to WAV in-browser).
  - Real server-side acoustic quality analysis: SNR estimation, noise floor, clipping %, silence ratio, spectral flatness, and actionable recording tips.
  - Mandatory explicit consent & authorization attestation saved with timestamp & hash before cloning.
  - Real background processing progress via DB-backed jobs (**Create My AI Voice**).
- **Advanced Text-to-Speech Studio**:
  - Long bilingual Arabic & English text input with intelligent sentence chunking & `num2words` normalization.
  - Speech speed, pitch shift (FFmpeg DSP), stability (`cfg_strength`), diffusion steps, and emotion/speaking-style controls.
  - Custom waveform audio player (play/pause/resume/seek), regenerate, and export to **MP3 (192 kbps)** or **WAV (24 kHz PCM)**.
- **Voice Library & Audio History**: Search, preview, rename, play, download, and permanently delete recordings, voice models, and generated clips.
- **Security & Privacy**:
  - Per-user workspace isolation on every endpoint and private filesystem directory.
  - bcrypt password hashing, JWT auth with revocation list, password recovery flow, profile management, audit log.
  - Optional Fernet encryption at rest (`STORAGE_ENCRYPTION_KEY`) for stored voice recordings and synthesized audio.
  - Account deletion permanently wipes all associated files and DB records.

---

## Model Licenses & Commercial Deployment

| Component | Purpose | License | Commercial Use |
| :--- | :--- | :--- | :--- |
| **SILMA-TTS v1** (`silma-ai/silma-tts`) | Bilingual AR/EN zero-shot voice cloning (150M DiT) | **Apache 2.0** | Yes |
| **Vocos** (`charactr/vocos-mel-24khz`) | 24 kHz neural audio vocoder | **MIT** | Yes |
| **faster-whisper** (`tiny`) | Local offline reference transcription | **MIT** | Yes |
| **Coqui XTTS-v2** *(optional adapter)* | 17-language voice cloning | **CPML** | **No** (requires separate license) |
| **OpenVoice v2** *(optional adapter)* | Tone-color voice cloning (no Arabic) | **MIT** | Yes |
| **Piper TTS** *(optional adapter)* | Fast local non-cloned preset TTS | **GPL-3.0-or-later** (engine) | Check voice model license |

---

## Hardware & GPU Requirements

| Environment | Minimum | Recommended |
| :--- | :--- | :--- |
| **CPU-only (local dev/batch)** | 4 cores, 8 GB RAM, ~5 GB free disk | 8–16 cores, 16 GB RAM |
| **GPU Production (real-time)** | NVIDIA GPU with 6 GB VRAM (T4 / RTX 3060) | RTX 4090 / A10G (RTF ~0.12 for SILMA-TTS v1) |
| **XTTS-v2 *(optional)*** | 16 GB RAM, 8 GB VRAM | 32 GB RAM, 16 GB+ VRAM |

> **CPU Inference Note**: Because autoregressive/diffusion speech models are compute-intensive on CPU, generating speech on a 4-core laptop CPU takes longer than on an NVIDIA GPU (especially for long paragraphs). Use **Fast (10 steps)** for quick previews and deploy with CUDA for near-real-time production latency.

---

## Local Installation (Windows)

### Prerequisites
- Python 3.11+ (tested on Python 3.12)
- Node.js 20+ (tested on Node 22)
- `ffmpeg` and `ffprobe` on `PATH`

### 1. Backend Setup
```powershell
cd backend
python -m venv --system-site-packages .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Install PyTorch & torchaudio matching your GPU/CPU if not already installed:
#   pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
# Install silma-tts / vocos / encodec without Linux-only pynini/nemo deps:
.\.venv\Scripts\python.exe -m pip install --no-deps silma-tts==1.0.5 vocos==0.1.0 encodec==0.1.1
```

### 2. Download Self-Hosted AI Models (One-Time)
```powershell
.\.venv\Scripts\python.exe scripts\download_models.py
```
This downloads:
1. `silma-ai/silma-tts` and extracts compact EMA inference weights (~600 MB `models/silma/model_ema.safetensors`)
2. `charactr/vocos-mel-24khz` (~54 MB `models/vocos/`)
3. `faster-whisper` `tiny` (~75 MB `models/whisper/`)

### 3. Configure Environment (Optional)
Copy `backend/.env.example` to `backend/.env` and set a strong `JWT_SECRET_KEY` (and optional `STORAGE_ENCRYPTION_KEY` for encryption at rest).

### 4. Frontend Setup
```powershell
cd ../frontend
npm install
npm run build
```

### 5. Run Locally
```powershell
cd ..
.\start-dev.ps1
```
- Web App: `http://localhost:5173`
- FastAPI Docs: `http://127.0.0.1:8000/docs`

### 6. Run End-to-End Verification
```powershell
cd backend
.\.venv\Scripts\python.exe scripts\test_e2e_engine.py
```
Verifies account registration, audio quality analysis, consent enforcement, voice cloning with local Whisper auto-transcription, English + Arabic speech synthesis, MP3/WAV downloads, and cross-user isolation.

---

## Production Deployment (Docker + PostgreSQL + Redis + Celery)

1. Set strong secrets in a root `.env` file:
   ```env
   POSTGRES_PASSWORD=<strong-random-password>
   JWT_SECRET_KEY=<64-char-random-secret>
   STORAGE_ENCRYPTION_KEY=<fernet-key>
   ALLOWED_ORIGINS=https://your-domain.com
   ```
2. Build and launch:
   ```bash
   docker compose up -d --build
   ```
3. Download models into the mounted volume (one time):
   ```bash
   docker compose exec backend python scripts/download_models.py
   ```
4. For NVIDIA GPU servers, uncomment the `deploy.resources.reservations.devices` block in `docker-compose.yml` and swap the PyTorch install URL in `backend/Dockerfile` to CUDA (e.g., `cu124`).

---

## Security & Responsible Use Checklist

- Always obtain **explicit consent** before cloning any person's voice.
- Set `DEV_EXPOSE_RESET_TOKEN=false` and connect your SMTP provider for password reset emails in production.
- Place behind HTTPS (Caddy / Nginx / Cloudflare TLS) with strict `ALLOWED_ORIGINS`.
- Back up `STORAGE_ENCRYPTION_KEY` securely — encrypted voice files cannot be decrypted if the key is lost.
