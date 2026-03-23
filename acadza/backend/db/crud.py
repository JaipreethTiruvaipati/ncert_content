import uuid
from datetime import datetime
from typing import Optional, List
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import (
    Chapter, NCERTImage, Concept, Subconcept,
    Theory, Question, Answer, PipelineJob
)
from utils.logger import get_logger

logger = get_logger(__name__)


# ──────────────────────────────────────────────────────────────────────────────
# CHAPTER CRUD
# ──────────────────────────────────────────────────────────────────────────────

async def upsert_chapter(
    db: AsyncSession,
    chapter_id: str,
    class_num: int,
    subject: str,
    chapter_num: int,
    pdf_url: str,
    chapter_raw,  # ChapterRaw
) -> None:
    """Insert or update a chapter record from fresh PDF parse."""
    existing = await db.get(Chapter, chapter_id)
    preview = chapter_raw.full_text[:500] if chapter_raw.full_text else ""

    if existing:
        existing.page_count = chapter_raw.page_count
        existing.raw_text_preview = preview
        existing.updated_at = datetime.utcnow()
    else:
        chapter = Chapter(
            id=chapter_id,
            class_num=class_num,
            subject=subject,
            chapter_num=chapter_num,
            chapter_title=f"Class {class_num} {subject.title()} Ch{chapter_num:02d}",
            pdf_url=pdf_url,
            page_count=chapter_raw.page_count,
            raw_text_preview=preview,
        )
        db.add(chapter)
    await db.commit()


async def get_chapter(db: AsyncSession, chapter_id: str) -> Optional[Chapter]:
    return await db.get(Chapter, chapter_id)


async def get_all_chapters(db: AsyncSession) -> List[Chapter]:
    result = await db.execute(select(Chapter).order_by(Chapter.class_num, Chapter.subject, Chapter.chapter_num))
    return result.scalars().all()


async def update_chapter_title(db: AsyncSession, chapter_id: str, title: str) -> None:
    await db.execute(
        update(Chapter).where(Chapter.id == chapter_id).values(chapter_title=title)
    )
    await db.commit()


# ──────────────────────────────────────────────────────────────────────────────
# PIPELINE STATUS
# ──────────────────────────────────────────────────────────────────────────────

STAGE_COLUMN_MAP = {
    "scrape": "status_scrape",
    "index": "status_index",
    "structure": "status_structure",
    "theory": "status_theory",
    "questions": "status_questions",
    "answers": "status_answers",
}


async def update_pipeline_status(
    db: AsyncSession,
    chapter_id: str,
    stage: str,
    status: str,
    error: Optional[str] = None,
) -> None:
    """Update per-stage pipeline status on the Chapter record."""
    col = STAGE_COLUMN_MAP.get(stage)
    if not col:
        logger.warning(f"Unknown pipeline stage: {stage}")
        return
    values = {col: status, "updated_at": datetime.utcnow()}
    await db.execute(update(Chapter).where(Chapter.id == chapter_id).values(**values))
    await db.commit()


# ──────────────────────────────────────────────────────────────────────────────
# IMAGES
# ──────────────────────────────────────────────────────────────────────────────

async def save_images(db: AsyncSession, images) -> None:
    """Bulk-insert extracted NCERT images (skips duplicates, updates VLM fields)."""
    for img in images:
        existing = await db.get(NCERTImage, img.image_id)
        if existing:
            # Update VLM analysis results if available
            if hasattr(img, 'description') and img.description:
                existing.description = img.description
            if hasattr(img, 'diagram_labels') and img.diagram_labels:
                existing.diagram_labels = img.diagram_labels
            if hasattr(img, 'image_type') and img.image_type != 'unknown':
                existing.image_type = img.image_type
            if hasattr(img, 'has_text_overlay'):
                existing.has_text_overlay = img.has_text_overlay
        else:
            record = NCERTImage(
                id=img.image_id,
                chapter_id=img.chapter_id,
                page_number=img.page_number,
                image_path=img.image_path,
                width=img.width,
                height=img.height,
                caption=getattr(img, 'caption', ''),
                image_type=getattr(img, 'image_type', 'unknown'),
                has_text_overlay=getattr(img, 'has_text_overlay', False),
                description=getattr(img, 'description', None),
                diagram_labels=getattr(img, 'diagram_labels', None),
            )
            db.add(record)
    await db.commit()


async def get_images_for_chapter(db: AsyncSession, chapter_id: str) -> List[NCERTImage]:
    result = await db.execute(
        select(NCERTImage).where(NCERTImage.chapter_id == chapter_id).order_by(NCERTImage.page_number)
    )
    return result.scalars().all()


# ──────────────────────────────────────────────────────────────────────────────
# CONCEPT TREE
# ──────────────────────────────────────────────────────────────────────────────

async def save_concept_tree(db: AsyncSession, concept_tree) -> None:
    """Persist the full concept tree (concepts + subconcepts)."""
    # Update chapter title from structured output
    await update_chapter_title(db, concept_tree.chapter_id, concept_tree.chapter_title)

    for concept_schema in concept_tree.concepts:
        # Build prefixed ID
        concept_id = f"{concept_tree.chapter_id}_{concept_schema.id}"

        existing_c = await db.get(Concept, concept_id)
        if not existing_c:
            concept_record = Concept(
                id=concept_id,
                chapter_id=concept_tree.chapter_id,
                title=concept_schema.title,
                order_index=concept_schema.order_index,
            )
            db.add(concept_record)

        for sc_schema in concept_schema.subconcepts:
            sc_id = f"{concept_id}_{sc_schema.id}"
            existing_sc = await db.get(Subconcept, sc_id)
            if not existing_sc:
                sc_record = Subconcept(
                    id=sc_id,
                    concept_id=concept_id,
                    chapter_id=concept_tree.chapter_id,
                    title=sc_schema.title,
                    order_index=sc_schema.order_index,
                    page_start=sc_schema.page_start,
                    page_end=sc_schema.page_end,
                    key_terms=sc_schema.key_terms,
                )
                db.add(sc_record)

    await db.commit()
    logger.info(f"Saved concept tree for {concept_tree.chapter_id}")


async def get_concepts_for_chapter(db: AsyncSession, chapter_id: str) -> List[Concept]:
    result = await db.execute(
        select(Concept)
        .where(Concept.chapter_id == chapter_id)
        .order_by(Concept.order_index)
    )
    return result.scalars().all()


async def get_subconcepts_for_concept(db: AsyncSession, concept_id: str) -> List[Subconcept]:
    result = await db.execute(
        select(Subconcept).where(Subconcept.concept_id == concept_id).order_by(Subconcept.order_index)
    )
    return result.scalars().all()


async def get_subconcepts_for_chapter(db: AsyncSession, chapter_id: str) -> List[Subconcept]:
    result = await db.execute(
        select(Subconcept).where(Subconcept.chapter_id == chapter_id).order_by(Subconcept.order_index)
    )
    return result.scalars().all()


async def get_subconcept(db: AsyncSession, subconcept_id: str) -> Optional[Subconcept]:
    return await db.get(Subconcept, subconcept_id)


# ──────────────────────────────────────────────────────────────────────────────
# THEORY
# ──────────────────────────────────────────────────────────────────────────────

async def save_theory(db: AsyncSession, theory_output) -> None:
    """Save a generated Theory record for a subconcept."""
    theory_id = f"theory_{theory_output.subconcept_id}"
    existing = await db.get(Theory, theory_id)
    if existing:
        existing.markdown_content = theory_output.markdown_content
        existing.embedded_image_ids = theory_output.embedded_image_ids
        existing.key_formulas = theory_output.key_formulas
        existing.word_count = theory_output.word_count
        existing.rag_chunks_used = theory_output.rag_chunks_used
        existing.generated_at = datetime.utcnow()
    else:
        record = Theory(
            id=theory_id,
            subconcept_id=theory_output.subconcept_id,
            markdown_content=theory_output.markdown_content,
            embedded_image_ids=theory_output.embedded_image_ids,
            key_formulas=theory_output.key_formulas,
            word_count=theory_output.word_count,
            rag_chunks_used=theory_output.rag_chunks_used,
        )
        db.add(record)
    await db.commit()


async def get_theory(db: AsyncSession, subconcept_id: str) -> Optional[Theory]:
    result = await db.execute(
        select(Theory).where(Theory.subconcept_id == subconcept_id)
    )
    return result.scalar_one_or_none()


# ──────────────────────────────────────────────────────────────────────────────
# QUESTIONS
# ──────────────────────────────────────────────────────────────────────────────

async def save_questions(db: AsyncSession, questions: list) -> None:
    """Bulk-insert generated questions."""
    for q in questions:
        existing = await db.get(Question, q.id)
        if not existing:
            record = Question(
                id=q.id,
                subconcept_id=q.subconcept_id,
                chapter_id=q.chapter_id,
                question_type=q.question_type.value if hasattr(q.question_type, 'value') else q.question_type,
                bloom_level=q.bloom_level,
                difficulty=q.difficulty,
                marks=q.marks,
                question_text=q.question_text,
                options=[o.model_dump() for o in q.options] if q.options else None,
                correct_answer=q.correct_answer,
                tags=q.tags,
            )
            db.add(record)
    await db.commit()


async def get_questions(
    db: AsyncSession,
    subconcept_id: str,
    question_type: Optional[str] = None,
    difficulty: Optional[str] = None,
) -> List[Question]:
    query = select(Question).where(Question.subconcept_id == subconcept_id)
    if question_type:
        query = query.where(Question.question_type == question_type)
    if difficulty:
        query = query.where(Question.difficulty == difficulty)
    result = await db.execute(query.order_by(Question.question_type, Question.difficulty))
    return result.scalars().all()


async def get_questions_for_chapter(db: AsyncSession, chapter_id: str) -> List[Question]:
    result = await db.execute(
        select(Question).where(Question.chapter_id == chapter_id)
    )
    return result.scalars().all()


async def get_question(db: AsyncSession, question_id: str) -> Optional[Question]:
    return await db.get(Question, question_id)


# ──────────────────────────────────────────────────────────────────────────────
# ANSWERS
# ──────────────────────────────────────────────────────────────────────────────

async def save_answers(db: AsyncSession, answers: list) -> None:
    """Bulk-insert generated answers."""
    for a in answers:
        existing = await db.get(Answer, a.id)
        if not existing:
            record = Answer(
                id=a.id,
                question_id=a.question_id,
                answer_markdown=a.answer_markdown,
                explanation_markdown=a.explanation_markdown,
                diagram_instruction=a.diagram_instruction,
            )
            db.add(record)
    await db.commit()


async def get_answer(db: AsyncSession, question_id: str) -> Optional[Answer]:
    result = await db.execute(
        select(Answer).where(Answer.question_id == question_id)
    )
    return result.scalar_one_or_none()


# ──────────────────────────────────────────────────────────────────────────────
# PIPELINE JOBS
# ──────────────────────────────────────────────────────────────────────────────

async def create_job(db: AsyncSession, job_id: str, chapter_id: str) -> PipelineJob:
    job = PipelineJob(
        id=job_id,
        chapter_id=chapter_id,
        status="running",
        current_stage="scrape",
        stages_log={},
    )
    db.add(job)
    await db.commit()
    return job


async def update_job(
    db: AsyncSession,
    job_id: str,
    stage: Optional[str] = None,
    error: Optional[str] = None,
) -> None:
    values: dict = {}
    if stage:
        values["current_stage"] = stage
    if error:
        values["error_message"] = error
    if values:
        await db.execute(update(PipelineJob).where(PipelineJob.id == job_id).values(**values))
        await db.commit()


async def complete_job(db: AsyncSession, job_id: str) -> None:
    await db.execute(
        update(PipelineJob).where(PipelineJob.id == job_id).values(
            status="completed",
            completed_at=datetime.utcnow(),
            current_stage="done",
        )
    )
    await db.commit()


async def fail_job(db: AsyncSession, job_id: str, error: str) -> None:
    await db.execute(
        update(PipelineJob).where(PipelineJob.id == job_id).values(
            status="failed",
            completed_at=datetime.utcnow(),
            error_message=error,
        )
    )
    await db.commit()


async def get_job(db: AsyncSession, job_id: str) -> Optional[PipelineJob]:
    return await db.get(PipelineJob, job_id)
