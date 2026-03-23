import asyncio
import json
from pydantic import BaseModel
from pipeline.ollama_client import call_qwen
from pipeline.questions import QuestionOutput
from rag.retriever import NCERTRetriever
from utils.logger import get_logger

logger = get_logger(__name__)


class AnswerOutput(BaseModel):
    id: str
    question_id: str
    answer_markdown: str
    explanation_markdown: str
    diagram_instruction: str | None = None


ANSWER_SYSTEM_PROMPT = """You are an expert NCERT tutor writing detailed model answers for CBSE board exam questions.

Rules:
- Write answers grounded ONLY in the provided NCERT context
- Match the marks allocated (1 mark = 1–2 sentences, 2–3 marks = 1 paragraph, 5 marks = full structured answer)
- Format output as Markdown
- For wrong MCQ options, briefly explain why each distractor is incorrect
- If the question mentions a diagram, include a [DIAGRAM: description] instruction
- End with a 1-sentence "Remember:" tip for exam technique
- Return ONLY the answer Markdown — no preamble"""


async def generate_answers(
    questions: list[QuestionOutput],
    chapter_id: str,
) -> list[AnswerOutput]:
    """
    Stage 4: Generate detailed model answers for all questions.
    Retrieves relevant NCERT context per question for grounded answers.
    Uses bounded concurrency (max 2 parallel) to balance speed and Ollama load.
    """
    answers: list[AnswerOutput] = []
    semaphore = asyncio.Semaphore(2)  # Max 2 concurrent answer generations

    async def gen_answer(q: QuestionOutput) -> AnswerOutput:
        async with semaphore:
            try:
                context, _ = await NCERTRetriever.retrieve(
                    chapter_id=chapter_id,
                    query=q.question_text[:200],
                    top_k=3,
                )

                options_str = ""
                if q.options:
                    options_str = "\nOptions:\n" + "\n".join(
                        f"{o.id}. {o.text}" for o in q.options
                    )

                user_prompt = f"""Generate a model answer for this CBSE exam question.

QUESTION: {q.question_text}{options_str}
TYPE: {q.question_type}
MARKS: {q.marks}
CORRECT ANSWER: {q.correct_answer}

NCERT CONTEXT:
{context}

Write the model answer Markdown now."""

                answer_md = await call_qwen(
                    system_prompt=ANSWER_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                )

                # Extract diagram instruction if present
                diagram = None
                if "[DIAGRAM:" in answer_md or "[DRAW DIAGRAM:" in answer_md:
                    import re
                    match = re.search(r'\[(DRAW )?DIAGRAM:\s*([^\]]+)\]', answer_md)
                    if match:
                        diagram = match.group(2).strip()

                # Split into answer and explanation
                parts = answer_md.split("**Why distractors are wrong:**", 1)
                main_answer = parts[0].strip()
                explanation = parts[1].strip() if len(parts) > 1 else ""

                return AnswerOutput(
                    id=f"ans_{q.id}",
                    question_id=q.id,
                    answer_markdown=main_answer,
                    explanation_markdown=explanation,
                    diagram_instruction=diagram,
                )

            except Exception as e:
                logger.warning(f"Answer generation failed for {q.id}: {e}")
                # Fallback — store the correct_answer as the answer
                return AnswerOutput(
                    id=f"ans_{q.id}",
                    question_id=q.id,
                    answer_markdown=q.correct_answer,
                    explanation_markdown="",
                )

    answers = await asyncio.gather(*[gen_answer(q) for q in questions])
    logger.info(f"Generated {len(answers)} answers for {chapter_id}")
    return list(answers)
