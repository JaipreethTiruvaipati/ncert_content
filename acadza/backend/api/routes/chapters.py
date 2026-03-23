from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from api.deps import get_session
from db import crud
from config import settings

router = APIRouter()


@router.get("/chapters/{chapter_id}")
async def get_chapter(chapter_id: str, db: AsyncSession = Depends(get_session)):
    """Chapter metadata + concept tree + pipeline status."""
    chapter = await crud.get_chapter(db, chapter_id)
    if not chapter:
        raise HTTPException(status_code=404, detail=f"Chapter '{chapter_id}' not found")

    concepts = await crud.get_concepts_for_chapter(db, chapter_id)
    concept_tree = []
    for concept in concepts:
        subconcepts = await crud.get_subconcepts_for_concept(db, concept.id)
        concept_tree.append({
            "id": concept.id,
            "title": concept.title,
            "order_index": concept.order_index,
            "subconcepts": [
                {
                    "id": sc.id,
                    "title": sc.title,
                    "order_index": sc.order_index,
                    "page_start": sc.page_start,
                    "page_end": sc.page_end,
                    "key_terms": sc.key_terms or [],
                }
                for sc in subconcepts
            ],
        })

    images = await crud.get_images_for_chapter(db, chapter_id)

    return {
        "id": chapter.id,
        "class_num": chapter.class_num,
        "subject": chapter.subject,
        "chapter_num": chapter.chapter_num,
        "chapter_title": chapter.chapter_title,
        "page_count": chapter.page_count,
        "raw_text_preview": chapter.raw_text_preview,
        "pipeline_status": {
            "scrape": chapter.status_scrape,
            "index": chapter.status_index,
            "structure": chapter.status_structure,
            "theory": chapter.status_theory,
            "questions": chapter.status_questions,
            "answers": chapter.status_answers,
        },
        "concept_tree": concept_tree,
        "image_count": len(images),
        "created_at": chapter.created_at.isoformat() if chapter.created_at else None,
    }


@router.get("/chapters/{chapter_id}/progress")
async def get_chapter_progress(chapter_id: str, db: AsyncSession = Depends(get_session)):
    """Per-stage pipeline status for polling in the frontend."""
    chapter = await crud.get_chapter(db, chapter_id)
    if not chapter:
        raise HTTPException(status_code=404, detail=f"Chapter '{chapter_id}' not found")

    stages = ["scrape", "index", "structure", "theory", "questions", "answers"]
    statuses = {
        "scrape": chapter.status_scrape,
        "index": chapter.status_index,
        "structure": chapter.status_structure,
        "theory": chapter.status_theory,
        "questions": chapter.status_questions,
        "answers": chapter.status_answers,
    }

    done_count = sum(1 for s in statuses.values() if s == "done")
    total = len(stages)
    overall = "ready" if done_count == total else (
        "processing" if any(s == "running" for s in statuses.values()) else
        "failed" if any(s == "failed" for s in statuses.values()) else "pending"
    )

    return {
        "chapter_id": chapter_id,
        "overall_status": overall,
        "progress_pct": int(done_count / total * 100),
        "stages": statuses,
    }
