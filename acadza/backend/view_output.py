#!/usr/bin/env python3
"""Quick script to view pipeline output for a chapter."""

import asyncio
from db.database import AsyncSessionLocal
from db import crud

async def show_chapter_output(chapter_id: str = "cls9_science_ch01"):
    async with AsyncSessionLocal() as db:
        # Chapter status
        chapter = await crud.get_chapter(db, chapter_id)
        if not chapter:
            print(f"Chapter {chapter_id} not found in DB")
            return

        print("\n" + "="*60)
        print(f"CHAPTER: {chapter.chapter_title}")
        print(f"ID: {chapter_id}")
        print(f"Class: {chapter.class_num} | Subject: {chapter.subject}")
        print("="*60)

        # Pipeline status
        print("\n📊 PIPELINE STATUS:")
        status_map = {
            "scrape": chapter.status_scrape,
            "index": chapter.status_index,
            "structure": chapter.status_structure,
            "theory": chapter.status_theory,
            "questions": chapter.status_questions,
            "answers": chapter.status_answers,
        }
        for stage, status in status_map.items():
            icon = "✅" if status == "done" else "🔄" if status == "running" else "⏳"
            print(f"  {icon} {stage}: {status}")

        # Concepts & Subconcepts
        concepts = await crud.get_concepts_for_chapter(db, chapter_id)
        print(f"\n📚 CONCEPTS: {len(concepts)}")

        total_theory_words = 0
        total_questions = 0
        total_answers = 0

        for concept in concepts:
            print(f"\n  📘 {concept.title}")
            subconcepts = await crud.get_subconcepts_for_concept(db, concept.id)

            for sc in subconcepts:
                # Theory
                theory = await crud.get_theory(db, sc.id)
                theory_info = f"{theory.word_count} words" if theory else "Not generated"
                if theory:
                    total_theory_words += theory.word_count

                # Questions
                from db.models import Question
                from sqlalchemy import select, func
                result = await db.execute(
                    select(func.count()).select_from(Question).where(Question.subconcept_id == sc.id)
                )
                q_count = result.scalar()
                total_questions += q_count or 0

                # Answers
                from db.models import Answer
                result = await db.execute(
                    select(func.count()).select_from(Answer).where(Answer.question_id.in_(
                        select(Question.id).where(Question.subconcept_id == sc.id)
                    ))
                )
                a_count = result.scalar()
                total_answers += a_count or 0

                print(f"    └─ {sc.title}")
                print(f"       📝 Theory: {theory_info}")
                print(f"       ❓ Questions: {q_count or 0}")
                print(f"       ✅ Answers: {a_count or 0}")

        print("\n" + "="*60)
        print("📈 TOTALS:")
        print(f"  Theory: {total_theory_words:,} words")
        print(f"  Questions: {total_questions}")
        print(f"  Answers: {total_answers}")
        print("="*60 + "\n")

if __name__ == "__main__":
    import sys
    chapter_id = sys.argv[1] if len(sys.argv) > 1 else "cls9_science_ch01"
    asyncio.run(show_chapter_output(chapter_id))
