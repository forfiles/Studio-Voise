"""Optional Celery + Redis worker configuration for multi-node scaling.

Run with:
    celery -A app.workers.celery_app worker --loglevel=info --concurrency=1
"""
from __future__ import annotations

from app.config import settings

celery_app = None
if settings.CELERY_BROKER_URL:
    try:
        from celery import Celery

        celery_app = Celery(
            "voxforge",
            broker=settings.CELERY_BROKER_URL,
            backend=settings.CELERY_RESULT_BACKEND or settings.CELERY_BROKER_URL,
        )
        celery_app.conf.update(
            task_serializer="json",
            accept_content=["json"],
            result_serializer="json",
            task_acks_late=True,
            worker_prefetch_multiplier=1,
            task_time_limit=600,
        )

        @celery_app.task(name="voxforge.clone_voice")
        def task_clone_voice(job_id: str):
            from app.jobs import job_manager

            job_manager._execute_clone_voice(job_id)

        @celery_app.task(name="voxforge.synthesize_speech")
        def task_synthesize_speech(job_id: str):
            from app.jobs import job_manager

            job_manager._execute_synthesize(job_id)

    except ImportError:
        celery_app = None
