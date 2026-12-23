from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import init_db
from app.jobs import job_manager
from app.routers import auth, dashboard, jobs, system, tts, voices

logging.basicConfig(
    level=logging.INFO if not settings.DEBUG else logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("voxforge")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing %s database and recovering jobs...", settings.APP_NAME)
    init_db()
    job_manager.recover_interrupted_jobs()
    yield
    logger.info("Shutting down background workers...")
    job_manager.shutdown()


app = FastAPI(
    title=f"{settings.APP_NAME} — Self-Hosted Voice Cloning & TTS API",
    version="1.0.0",
    description=(
        "Fully independent self-hosted AI voice cloning and text-to-speech platform. "
        "Zero external commercial speech APIs."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


app.include_router(system.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(voices.router)
app.include_router(tts.router)
app.include_router(jobs.router)


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "status": "running",
        "docs": "/docs",
        "health": "/api/system/health",
    }
