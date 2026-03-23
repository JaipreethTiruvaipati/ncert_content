#!/usr/bin/env python3
"""
Export pipeline output from database to JSON files.
Creates structured_output.json similar to the comparison repo format.
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from db.database import AsyncSessionLocal
from db.models import Chapter, Concept, Subconcept, Theory, Question, Answer


async def export_chapter(chapter_id: str, output_dir: str = "output"):
    """Export a single chapter's generated content to JSON."""

    async with AsyncSessionLocal() as db:
        # Get chapter
        result = await db.execute(select(Chapter).where(Chapter.id == chapter_id))
        chapter = result.scalar_one_or_none()

        if not chapter:
            print(f"Chapter {chapter_id} not found")
            return None

        print(f"Exporting: {chapter.chapter_title}")

        # Build structured output
        structured_output = {}
        hierarchy_entry = {f"Class {chapter.class_num} {chapter.subject.replace('_', ' ').title()} Ch{chapter.chapter_num}": {}}

        # Get concepts
        result = await db.execute(select(Concept).where(Concept.chapter_id == chapter_id))
        concepts = result.scalars().all()

        total_theory_words = 0
        total_questions = 0
        total_answers = 0

        for concept in concepts:
            concept_key = f"Concept: {concept.title}"
            structured_output[concept_key] = {}
            hierarchy_entry[list(hierarchy_entry.keys())[0]][concept.title] = []

            # Get subconcepts
            result = await db.execute(select(Subconcept).where(Subconcept.concept_id == concept.id))
            subconcepts = result.scalars().all()

            for sc in subconcepts:
                subconcept_key = f"Subconcept: {sc.title}"
                hierarchy_entry[list(hierarchy_entry.keys())[0]][concept.title].append(sc.title)

                # Get theory
                result = await db.execute(select(Theory).where(Theory.subconcept_id == sc.id))
                theory = result.scalar_one_or_none()

                theory_words = theory.word_count if theory else 0
                total_theory_words += theory_words

                # Get questions
                result = await db.execute(select(Question).where(Question.subconcept_id == sc.id))
                questions = result.scalars().all()
                total_questions += len(questions)

                # Build SCQs and Subjective questions
                scqs = {}
                subjective = {}

                for i, q in enumerate(questions, 1):
                    q_key = f"Question {i}"

                    if q.question_type == "mcq":
                        scqs[q_key] = {
                            "isBackExercise": False,
                            "Difficulty": q.difficulty or "Medium",
                            "Question": q.question_text or "",
                            "Options": q.options or {},
                            "Correct Option": q.correct_answer or "",
                            "Solution": "",  # Will be filled from answer
                            "VisualContent": {"Needed": False},
                        }
                    elif q.question_type in ["short", "long", "casebased"]:
                        subjective[q_key] = {
                            "Difficulty": q.difficulty or "Medium",
                            "Question": q.question_text or "",
                            "Answer": "",  # Will be filled from answer
                        }
                    else:
                        # blank, truefalse - put in scqs
                        scqs[q_key] = {
                            "isBackExercise": False,
                            "Difficulty": q.difficulty or "Medium",
                            "Question": q.question_text or "",
                            "Options": q.options or {},
                            "Correct Option": q.correct_answer or "",
                            "Solution": "",
                            "VisualContent": {"Needed": False},
                        }

                # Get answers and fill in solutions
                for q in questions:
                    result = await db.execute(select(Answer).where(Answer.question_id == q.id))
                    ans = result.scalar_one_or_none()

                    if ans:
                        total_answers += 1
                        q_key = f"Question {questions.index(q) + 1}"

                        if q.question_type == "mcq":
                            if q_key in scqs:
                                scqs[q_key]["Solution"] = ans.answer_markdown or ""
                        else:
                            if q_key in subjective:
                                subjective[q_key]["Answer"] = ans.answer_markdown or ""

                # Build subconcept block
                visual_content = {}
                if theory and theory.embedded_image_ids:
                    for idx, img_id in enumerate(theory.embedded_image_ids, 1):
                        visual_content[f"THEORY_{idx}"] = str(img_id)

                structured_output[concept_key][subconcept_key] = {
                    "Summary": {
                        "Theory": theory.markdown_content if theory else "",
                        "VisualContent": {
                            "Needed": bool(theory and theory.embedded_image_ids),
                            "Content": visual_content,
                        },
                    },
                    "SCQs": scqs,
                    "SubjectiveQuestions": subjective,
                }

        # Create output directory
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        # Save structured_output.json
        structured_path = output_path / f"{chapter_id}_structured_output.json"
        with open(structured_path, "w", encoding="utf-8") as f:
            json.dump(structured_output, f, indent=2, ensure_ascii=False)
        print(f"  Saved: {structured_path}")

        # Save hierarchy.jsonl (append mode)
        hierarchy_path = output_path / "hierarchy.jsonl"
        with open(hierarchy_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(hierarchy_entry, ensure_ascii=False) + "\n")
        print(f"  Saved: {hierarchy_path}")

        # Save summary
        summary = {
            "chapter_id": chapter_id,
            "chapter_title": chapter.chapter_title,
            "class": chapter.class_num,
            "subject": chapter.subject,
            "exported_at": datetime.utcnow().isoformat(),
            "totals": {
                "theory_words": total_theory_words,
                "questions": total_questions,
                "answers": total_answers,
                "concepts": len(concepts),
                "subconcepts": len([sc for c in concepts for sc in c.subconcepts]),
            },
            "status": {
                "theory": chapter.status_theory,
                "questions": chapter.status_questions,
                "answers": chapter.status_answers,
            },
        }

        summary_path = output_path / f"{chapter_id}_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        print(f"  Saved: {summary_path}")

        print(f"\nExport Complete!")
        print(f"  Theory: {total_theory_words:,} words")
        print(f"  Questions: {total_questions}")
        print(f"  Answers: {total_answers}")

        return structured_path


async def main():
    """Export all chapters or a specific chapter."""
    import sys

    # Default: export Class 9 Science Ch01
    chapter_id = "cls9_science_ch01"

    if len(sys.argv) > 1:
        chapter_id = sys.argv[1]

    output_dir = "output"
    if len(sys.argv) > 2:
        output_dir = sys.argv[2]

    await export_chapter(chapter_id, output_dir)


if __name__ == "__main__":
    asyncio.run(main())
