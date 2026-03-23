import random
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from api.deps import get_session
from db import crud

router = APIRouter()


@router.get("/subconcepts/{subconcept_id}/questions")
async def get_questions_for_subconcept(
    subconcept_id: str,
    type: Optional[str] = Query(None, description="Filter by question type: mcq|short|long|blank|truefalse|casebased"),
    difficulty: Optional[str] = Query(None, description="Filter by difficulty: easy|medium|hard"),
    db: AsyncSession = Depends(get_session),
):
    """Returns questions for a subconcept with optional type/difficulty filters."""
    subconcept = await crud.get_subconcept(db, subconcept_id)
    if not subconcept:
        raise HTTPException(status_code=404, detail=f"Subconcept '{subconcept_id}' not found")

    questions = await crud.get_questions(db, subconcept_id, question_type=type, difficulty=difficulty)

    return {
        "subconcept_id": subconcept_id,
        "total": len(questions),
        "questions": [
            {
                "id": q.id,
                "question_type": q.question_type,
                "bloom_level": q.bloom_level,
                "difficulty": q.difficulty,
                "marks": q.marks,
                "question_text": q.question_text,
                "options": q.options,
                "tags": q.tags or [],
            }
            for q in questions
        ],
    }


@router.get("/questions/{question_id}/answer")
async def get_answer(question_id: str, db: AsyncSession = Depends(get_session)):
    """Returns the model answer + explanation for a question."""
    question = await crud.get_question(db, question_id)
    if not question:
        raise HTTPException(status_code=404, detail=f"Question '{question_id}' not found")

    answer = await crud.get_answer(db, question_id)

    return {
        "question_id": question_id,
        "question_text": question.question_text,
        "question_type": question.question_type,
        "correct_answer": question.correct_answer,
        "options": question.options,
        "answer_markdown": answer.answer_markdown if answer else question.correct_answer,
        "explanation_markdown": answer.explanation_markdown if answer else "",
        "diagram_instruction": answer.diagram_instruction if answer else None,
    }


class QuizGenerateRequest(BaseModel):
    chapter_id: str
    question_types: list[str] = ["mcq", "short", "truefalse"]
    difficulty: str = "mixed"
    count: int = 20


class QuizSubmitRequest(BaseModel):
    answers: list[dict]  # [{question_id, user_answer}]


# In-memory quiz store (for dev; replace with DB/Redis in prod)
_quiz_store: dict[str, dict] = {}


@router.post("/quiz/generate")
async def generate_quiz(req: QuizGenerateRequest, db: AsyncSession = Depends(get_session)):
    """Generate a quiz from chapter questions."""
    all_questions = await crud.get_questions_for_chapter(db, req.chapter_id)

    # Filter by requested types
    filtered = [
        q for q in all_questions
        if q.question_type in req.question_types
    ]

    # Apply difficulty filter if not "mixed"
    if req.difficulty != "mixed":
        filtered = [q for q in filtered if q.difficulty == req.difficulty]

    if not filtered:
        raise HTTPException(status_code=404, detail="No questions found matching criteria")

    # Shuffle and pick count
    random.shuffle(filtered)
    selected = filtered[:req.count]

    quiz_id = f"quiz_{req.chapter_id}_{random.randint(1000, 9999)}"
    _quiz_store[quiz_id] = {
        "chapter_id": req.chapter_id,
        "question_ids": [q.id for q in selected],
        "correct_answers": {q.id: q.correct_answer for q in selected},
    }

    return {
        "quiz_id": quiz_id,
        "chapter_id": req.chapter_id,
        "total": len(selected),
        "questions": [
            {
                "id": q.id,
                "question_type": q.question_type,
                "difficulty": q.difficulty,
                "marks": q.marks,
                "question_text": q.question_text,
                "options": q.options,
            }
            for q in selected
        ],
    }


@router.post("/quiz/{quiz_id}/submit")
async def submit_quiz(quiz_id: str, req: QuizSubmitRequest, db: AsyncSession = Depends(get_session)):
    """Score a quiz submission — compares answers against correct_answer."""
    quiz = _quiz_store.get(quiz_id)
    if not quiz:
        raise HTTPException(status_code=404, detail=f"Quiz '{quiz_id}' not found")

    correct_map = quiz["correct_answers"]
    results = []
    score = 0

    for submission in req.answers:
        q_id = submission.get("question_id")
        user_answer = str(submission.get("user_answer", "")).strip().upper()
        correct = str(correct_map.get(q_id, "")).strip().upper()
        is_correct = user_answer == correct or user_answer in correct
        if is_correct:
            score += 1

        results.append({
            "question_id": q_id,
            "user_answer": submission.get("user_answer"),
            "correct_answer": correct_map.get(q_id),
            "is_correct": is_correct,
        })

    total = len(quiz["question_ids"])
    return {
        "quiz_id": quiz_id,
        "score": score,
        "total": total,
        "percentage": round(score / total * 100, 1) if total > 0 else 0,
        "per_question_feedback": results,
    }
