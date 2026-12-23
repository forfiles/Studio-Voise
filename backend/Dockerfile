FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
# Install PyTorch (CPU default; swap index URL for CUDA 12.x in GPU deployments)
RUN pip install --no-cache-dir torch torchaudio --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt psycopg[binary] celery[redis] redis
RUN pip install --no-cache-dir --no-deps silma-tts==1.0.5 vocos==0.1.0 encodec==0.1.1

COPY app ./app
COPY scripts ./scripts

RUN mkdir -p /app/data/storage /app/models

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
