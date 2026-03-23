import asyncio
import json
from enum import Enum
from pydantic import BaseModel
from pipeline.ollama_client import call_qwen
from rag.retriever import NCERTRetriever
from utils.logger import get_logger

logger = get_logger(__name__)


class QuestionType(str, Enum):
    MCQ = "mcq"
    SHORT = "short"
    LONG = "long"
    BLANK = "blank"
    TRUEFALSE = "truefalse"
    CASEBASED = "casebased"


class QuestionOption(BaseModel):
    id: str
    text: str


class QuestionOutput(BaseModel):
    id: str
    subconcept_id: str
    chapter_id: str
    question_type: QuestionType
    bloom_level: str
    difficulty: str
    marks: int
    question_text: str
    options: list[QuestionOption] | None = None
    correct_answer: str
    tags: list[str]


# RAG query templates per question type
QUESTION_QUERIES: dict[QuestionType, str] = {
    QuestionType.MCQ:       "facts definitions examples {subconcept}",
    QuestionType.SHORT:     "explanation how why {subconcept}",
    QuestionType.LONG:      "mechanisms reasons processes detailed {subconcept}",
    QuestionType.BLANK:     "key terms vocabulary definitions {subconcept}",
    QuestionType.TRUEFALSE: "statements claims properties characteristics {subconcept}",
    QuestionType.CASEBASED: "real world applications examples situations {subconcept}",
}

QUESTION_SYSTEM = """You are an expert question paper setter for CBSE Class 8–10 board exams.
Generate questions grounded ONLY in the provided NCERT context.
Return ONLY valid JSON — no preamble, no explanation, no markdown fences.
Follow CBSE marking scheme and difficulty distribution."""

QUESTION_PROMPTS: dict[QuestionType, str] = {
    QuestionType.MCQ: """Generate exactly 5 MCQ questions. Each must have exactly 4 options (A, B, C, D).
Distractors must be plausible (common misconceptions). No "all of the above" / "none of the above".
Return JSON array:
[{"question_text": "...", "options": [{"id": "A", "text": "..."}, {"id": "B", "text": "..."}, {"id": "C", "text": "..."}, {"id": "D", "text": "..."}], "correct_answer": "A", "bloom_level": "Remember", "difficulty": "easy", "tags": [], "marks": 1}]""",

    QuestionType.SHORT: """Generate 4 short answer questions (mix of 2-mark and 3-mark).
2-mark: 2 sentences. 3-mark: 1 short paragraph.
Return JSON array:
[{"question_text": "...", "correct_answer": "...", "marks": 2, "bloom_level": "Understand", "difficulty": "medium", "tags": []}]""",

    QuestionType.LONG: """Generate 2 long answer questions (5 marks each).
Include [DRAW DIAGRAM: description] in correct_answer where a diagram is expected.
Return JSON array:
[{"question_text": "...", "correct_answer": "...", "marks": 5, "bloom_level": "Analyze", "difficulty": "hard", "tags": []}]""",

    QuestionType.BLANK: """Generate 4 fill-in-the-blank questions. Test key vocabulary.
Format blanks as _______. Include complete answer text.
Return JSON array:
[{"question_text": "The process of _______ converts food into energy.", "correct_answer": "respiration", "bloom_level": "Remember", "difficulty": "easy", "tags": [], "marks": 1}]""",

    QuestionType.TRUEFALSE: """Generate 4 True/False questions.
Each must include the verdict (True/False) AND a one-sentence justification in correct_answer.
Return JSON array:
[{"question_text": "Photosynthesis occurs in mitochondria.", "correct_answer": "False. Photosynthesis occurs in chloroplasts, not mitochondria.", "bloom_level": "Understand", "difficulty": "easy", "tags": [], "marks": 1}]""",

    QuestionType.CASEBASED: """Generate 1 case-based question with a short real-world passage (3–4 sentences),
then 3 sub-questions based on it worth 1 mark each.
Return JSON array (exactly 3 items, one per sub-question with the passage repeated in question_text):
[{"question_text": "PASSAGE: [passage here]\\n\\nSub-question 1: ...", "correct_answer": "...", "marks": 1, "bloom_level": "Apply", "difficulty": "medium", "tags": []}]""",
}


async def generate_questions_for_subconcept(
    subconcept_id: str,
    subconcept_title: str,
    chapter_id: str,
    chapter_metadata: dict,
) -> list[QuestionOutput]:
    """
    Stage 3: Generate all 6 question types for a subconcept.
    Uses a SINGLE shared RAG query to retrieve context once, then reuses it
    across all 6 question types for efficiency.
    """

    # Single RAG retrieval shared across all question types
    base_query = f"{subconcept_title} {chapter_metadata.get('class_num', '')}"
    context, _ = await NCERTRetriever.retrieve(
        chapter_id=chapter_id,
        query=base_query,
        top_k=6,  # Slightly more context since shared
    )

    async def generate_type(q_type: QuestionType) -> list[QuestionOutput]:
        user_prompt = f"""NCERT Context:
{context}

Subconcept: {subconcept_title}
Class: {chapter_metadata.get('class_num', '?')}
Subject: {chapter_metadata.get('subject', '?').replace('_', ' ')}

{QUESTION_PROMPTS[q_type]}"""

        try:
            raw = await call_qwen(
                system_prompt=QUESTION_SYSTEM,
                user_prompt=user_prompt,
                expect_json=True,
            )
            data = json.loads(raw)
            if not isinstance(data, list):
                data = [data]

            questions: list[QuestionOutput] = []
            for i, q in enumerate(data):
                q_id = f"{subconcept_id}_{q_type.value}_{i + 1:02d}"
                raw_options = q.get("options", [])
                options = [QuestionOption(**o) for o in raw_options] if raw_options else None

                questions.append(QuestionOutput(
                    id=q_id,
                    subconcept_id=subconcept_id,
                    chapter_id=chapter_id,
                    question_type=q_type,
                    bloom_level=q.get("bloom_level", "Understand"),
                    difficulty=q.get("difficulty", "medium"),
                    marks=int(q.get("marks", 1)),
                    question_text=str(q.get("question_text", "")),
                    options=options,
                    correct_answer=str(q.get("correct_answer", "")),
                    tags=q.get("tags", []),
                ))
            return questions

        except Exception as e:
            logger.warning(
                f"Question generation failed for type={q_type} "
                f"subconcept={subconcept_id}: {e}"
            )
            return []

    results = await asyncio.gather(
        *[generate_type(q_type) for q_type in QuestionType],
        return_exceptions=True,
    )

    all_questions: list[QuestionOutput] = []
    for result in results:
        if isinstance(result, list):
            all_questions.extend(result)
        elif isinstance(result, Exception):
            logger.warning(f"Question gather exception: {result}")

    logger.info(f"Generated {len(all_questions)} questions for {subconcept_id}")
    return all_questions
