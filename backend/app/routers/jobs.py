from __future__ import annotations

import asyncio
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import Job, User
from app.schemas import JobResponse
from app.security import get_current_user

router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.get("", response_model=List[JobResponse])
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(Job).filter(Job.user_id == user.id).order_by(Job.created_at.desc()).limit(30).all()
    return [JobResponse.model_validate(r) for r in rows]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id, Job.user_id == user.id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return JobResponse.model_validate(job)


@router.get("/{job_id}/stream")
async def stream_job(job_id: str, user: User = Depends(get_current_user)):
    """Server-Sent Events stream reporting real database-backed processing progress."""

    async def event_gen():
        last_key = None
        for _ in range(900):  # up to ~15 min
            db = SessionLocal()
            try:
                job = db.query(Job).filter(Job.id == job_id, Job.user_id == user.id).first()
                if not job:
                    yield f"event: error\ndata: {json.dumps({'detail': 'Job not found'})}\n\n"
                    return
                payload = JobResponse.model_validate(job).model_dump(mode="json")
                key = (payload["status"], payload["progress"], payload["stage"], payload["message"])
                if key != last_key:
                    last_key = key
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                if payload["status"] in ("completed", "failed", "cancelled"):
                    return
            finally:
                db.close()
            await asyncio.sleep(0.5)

    return StreamingResponse(event_gen(), media_type="text/event-stream")
