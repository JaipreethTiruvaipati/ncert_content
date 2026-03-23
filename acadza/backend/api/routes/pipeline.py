import asyncio
import uuid
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from api.deps import get_session
from db import crud
from scraper.catalog import NCERT_CATALOG, get_chapter_id
from pipeline.orchestrator import run_pipeline

router = APIRouter()


class PipelineTriggerRequest(BaseModel):
    class_num: int
    subject: str
    chapter_num: int


@router.post("/pipeline/trigger")
async def trigger_pipeline(
    req: PipelineTriggerRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_session),
):
    """
    Trigger the full pipeline for a chapter.
    Runs as a background task — returns immediately with job_id.
    """
    # Validate
    catalog = NCERT_CATALOG.get(req.class_num, {})
    if req.subject not in catalog:
        raise HTTPException(
            status_code=400,
            detail=f"Subject '{req.subject}' not found for Class {req.class_num}"
        )
    subject_meta = catalog[req.subject]
    if req.chapter_num < 1 or req.chapter_num > subject_meta["chapters"]:
        raise HTTPException(
            status_code=400,
            detail=f"Chapter {req.chapter_num} out of range (1–{subject_meta['chapters']})"
        )

    chapter_id = get_chapter_id(req.class_num, req.subject, req.chapter_num)
    job_id = str(uuid.uuid4())

    await crud.create_job(db, job_id, chapter_id)

    # Run in background (non-blocking)
    background_tasks.add_task(
        run_pipeline,
        req.class_num,
        req.subject,
        req.chapter_num,
        job_id,
    )

    return {
        "job_id": job_id,
        "chapter_id": chapter_id,
        "status": "queued",
        "message": (
            f"Pipeline triggered for Class {req.class_num} "
            f"{req.subject} Chapter {req.chapter_num}. "
            "This will take 5–15 minutes on M2."
        ),
    }


@router.get("/pipeline/jobs/{job_id}")
async def get_job(job_id: str, db: AsyncSession = Depends(get_session)):
    """Returns pipeline job status and stage log."""
    job = await crud.get_job(db, job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")

    return {
        "job_id": job.id,
        "chapter_id": job.chapter_id,
        "status": job.status,
        "current_stage": job.current_stage,
        "triggered_at": job.triggered_at.isoformat() if job.triggered_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "error_message": job.error_message,
        "stages_log": job.stages_log or {},
    }
