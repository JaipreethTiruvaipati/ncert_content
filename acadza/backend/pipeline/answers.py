"""
Answer generation using Gemini API.
Generates detailed model answers with explanations for CBSE questions.

Improvements:
1. Type-specific answer generation (MCQ vs Long Answer need different approaches)
2. Answer length validation based on marks allocation
3. MCQ explanation with distractor analysis
4. Type-specific RAG context limits
5. Marking scheme hints for long answers
6. Better answer/explanation structure
"""
import asyncio
import re
from typing import List, Optional, Dict
from pydantic import BaseModel, field_validator

from llm_clients.gemini_client import GeminiClient, get_gemini_client
from pipeline.questions import QuestionOutput, QuestionType
from rag.retriever import NCERTRetriever
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def get_context_limit_for_type(question_type: QuestionType, marks: int) -> int:
    """
    Return appropriate context limit based on question type and marks.

    MCQs need less context (facts/definitions), Long answers need comprehensive coverage.

    Args:
        question_type: Type of question
        marks: Marks allocated to the question

    Returns:
        Character limit for RAG context
    """
    if question_type == QuestionType.MCQ:
        return 2000  # Facts/definitions only
    elif question_type == QuestionType.SHORT:
        return 3000  # Moderate detail
    elif question_type == QuestionType.LONG:
        return 5000  # Comprehensive coverage needed
    elif question_type == QuestionType.ASSERTION_REASON:
        return 2500  # Need concept + relationship context
    elif question_type == QuestionType.CASEBASED:
        return 4000  # Passage + concept context
    elif question_type == QuestionType.BLANK:
        return 1500  # Simple fact lookup
    elif question_type == QuestionType.TRUEFALSE:
        return 1500  # Simple fact verification
    elif question_type == QuestionType.MATCHING:
        return 2500  # Multiple concepts to match
    else:
        return 3000  # Default


def get_top_k_for_type(question_type: QuestionType, marks: int) -> int:
    """
    Return top_k chunks based on question type.

    Args:
        question_type: Type of question
        marks: Marks allocated

    Returns:
        Number of chunks to retrieve
    """
    if question_type == QuestionType.MCQ:
        return 2  # Need precise facts
    elif question_type == QuestionType.LONG:
        return 5  # Need comprehensive coverage
    elif question_type == QuestionType.CASEBASED:
        return 4  # Need passage + concepts
    else:
        return 3  # Default


def extract_marking_scheme(response_text: str) -> Optional[str]:
    """
    Extract marking scheme from generated answer if present.

    Looks for patterns like:
    - "**Marking Scheme:** ..."
    - "[MARKS: ...]"
    - "Marks breakdown: ..."

    Args:
        response_text: Full generated response

    Returns:
        Marking scheme string if found, None otherwise
    """
    patterns = [
        r'\*\*Marking Scheme:\*\*\s*([^\n]+)',
        r'\[MARKS:\s*([^\]]+)\]',
        r'Marks breakdown:\s*([^\n]+)',
        r'\[MARKING SCHEME:\s*([^\]]+)\]',
    ]

    for pattern in patterns:
        match = re.search(pattern, response_text, re.IGNORECASE)
        if match:
            return match.group(1).strip()

    return None


def split_answer_explanation(response_text: str, question_type: QuestionType) -> tuple[str, str]:
    """
    Split generated response into answer and explanation based on question type.

    Uses type-specific markers for more reliable splitting.

    Args:
        response_text: Full generated response
        question_type: Type of question

    Returns:
        (answer_text, explanation_text)
    """
    if question_type == QuestionType.MCQ:
        # MCQs have structured format with sections
        correct_match = re.search(r'\*\*Correct Answer:\*\*\s*([^\n]+)', response_text)
        explanation_match = re.search(r'\*\*Explanation:\*\*\s*(.+)', response_text, re.DOTALL)

        if correct_match and explanation_match:
            answer = f"**Correct Answer:** {correct_match.group(1)}"
            explanation = explanation_match.group(1).strip()
            # Remove the "Remember" section from explanation if present
            remember_match = re.search(r'\*\*Remember:\*\*\s*(.+)', explanation, re.DOTALL)
            if remember_match:
                explanation = explanation[:remember_match.start()].strip()
            return answer, explanation
        else:
            # Fallback: return entire response as answer
            return response_text.strip(), ""

    elif question_type == QuestionType.ASSERTION_REASON:
        # A-R questions have clear section markers
        assertion_match = re.search(r'\*\*Assertion Analysis:\*\*\s*(.+?)(?=\*\*Reason Analysis:|\*\*Relationship:|\*\*Correct Option:|$)', response_text, re.DOTALL)
        reason_match = re.search(r'\*\*Reason Analysis:\*\*\s*(.+?)(?=\*\*Relationship:|\*\*Correct Option:|$)', response_text, re.DOTALL)
        relationship_match = re.search(r'\*\*Relationship:\*\*\s*(.+?)(?=\*\*Correct Option:|$)', response_text, re.DOTALL)

        parts = []
        if assertion_match:
            parts.append(f"**Assertion Analysis:** {assertion_match.group(1).strip()}")
        if reason_match:
            parts.append(f"**Reason Analysis:** {reason_match.group(1).strip()}")
        if relationship_match:
            parts.append(f"**Relationship:** {relationship_match.group(1).strip()}")

        answer = "\n\n".join(parts)

        # Correct option goes to explanation
        option_match = re.search(r'\*\*Correct Option:\*\*\s*(.+)', response_text, re.DOTALL)
        explanation = option_match.group(1).strip() if option_match else ""

        return answer, explanation

    elif question_type == QuestionType.LONG:
        # Long answers: everything before "Marking Scheme" is the answer
        marking_match = re.search(r'\*\*Marking Scheme:\*\*', response_text)
        if marking_match:
            answer = response_text[:marking_match.start()].strip()
            remainder = response_text[marking_match.start():]
            # Extract marking scheme value
            ms_value = extract_marking_scheme(remainder)
            explanation = f"**Marking Scheme:** {ms_value}" if ms_value else ""
            return answer, explanation
        return response_text.strip(), ""

    else:
        # Default: try to split on common markers
        markers = [
            r'\*\*Explanation:\*\*',
            r'\*\*Why',
            r'\n\n## Explanation',
            r'\n\n### Explanation',
            r'\[EXPLANATION:',
        ]

        for marker in markers:
            parts = re.split(marker, response_text, maxsplit=1)
            if len(parts) > 1:
                return parts[0].strip(), parts[1].strip()

        # No marker found - return as answer with no explanation
        return response_text.strip(), ""


class AnswerOutput(BaseModel):
    """Generated answer with explanation."""
    id: str
    question_id: str
    answer_markdown: str
    explanation_markdown: str
    diagram_instruction: Optional[str] = None
    marking_scheme: Optional[str] = None  # Step-wise marks breakdown for long answers
    gemini_tokens_used: int = 0  # For cost tracking

    @field_validator("answer_markdown")
    @classmethod
    def validate_answer_length(cls, v: str) -> str:
        if len(v.strip()) < 20:
            raise ValueError(f"Answer too short: {len(v.split())} words")
        return v


# System prompts for answer generation - type-specific
ANSWER_SYSTEM_PROMPTS = {
    "default": """You are an expert NCERT tutor writing model answers for CBSE board exam questions.

Your answers must:
1. Be grounded ONLY in the provided NCERT context
2. Match the marks allocated (1 mark = 1-2 sentences, 2-3 marks = 1 paragraph, 5 marks = full structured answer)
3. Use proper Markdown formatting with bold key terms
4. If the question mentions a diagram, include [DIAGRAM: description] instruction
5. End with a "Remember:" tip for exam technique (1 sentence)

Return ONLY the answer Markdown — no preamble or explanations.""",

    "mcq": """You are an expert NCERT tutor writing model answers for CBSE MCQs.

Your answers must:
1. State the correct answer clearly first
2. Explain WHY the correct answer is right using NCERT concepts
3. For EACH wrong option (distractor), explain WHY it is incorrect
4. Use bold for key terms and concepts
5. Keep explanation concise but educational (150-250 words)
6. End with a "Remember:" tip for similar MCQs

Structure:
**Correct Answer:** [option]

**Explanation:** [why correct]

**Why other options are wrong:**
- Option [X]: [why wrong]
- Option [Y]: [why wrong]

**Remember:** [exam tip]""",

    "short_answer": """You are an expert NCERT tutor writing model answers for CBSE short answer questions.

Your answers must:
1. Be concise and to the point (80-150 words for 2-3 marks)
2. Use bullet points or numbered steps where appropriate
3. Bold all key terms on first use
4. Include definitions, formulas, or examples from NCERT
5. End with a "Remember:" tip

Structure:
[Direct answer in 2-4 sentences or bullet points]

**Remember:** [exam tip]""",

    "long_answer": """You are an expert NCERT tutor writing model answers for CBSE long answer questions (5 marks).

Your answers must:
1. Be comprehensive and well-structured (250-400 words)
2. Start with a definition or introduction
3. Use numbered points, subheadings, or bullet points
4. Include examples, diagrams (if applicable), and real-world connections
5. Bold all key terms on first use
6. Include a marking scheme hint showing step-wise marks

Structure:
[Definition/Introduction]

[Main explanation with numbered points or subheadings]

[Example/Application if relevant]

**Marking Scheme:** [step-wise marks breakdown like "Definition: 1 mark, Points: 3 marks, Example: 1 mark"]

**Remember:** [exam tip]""",

    "assertion_reason": """You are an expert NCERT tutor explaining Assertion-Reason questions.

Your answers must:
1. First state if Assertion is true/false with explanation
2. Then state if Reason is true/false with explanation
3. Finally explain if Reason correctly explains Assertion
4. Use NCERT concepts to justify each part
5. End with the correct option and why

Structure:
**Assertion Analysis:** [true/false + why]

**Reason Analysis:** [true/false + why]

**Relationship:** [does Reason explain Assertion?]

**Correct Option:** [option with explanation]""",

    "case_based": """You are an expert NCERT tutor answering case-based/passage-based questions.

Your answers must:
1. Reference the given passage/case study directly
2. Connect passage content to NCERT concepts
3. Use specific examples from the passage
4. Bold key terms and concepts
5. Keep answers grounded in both passage AND NCERT knowledge

Structure:
[Answer referencing passage content]

[Connection to NCERT concept]

**Remember:** [tip for case-based questions]""",
}


async def generate_answers(
    questions: List[QuestionOutput],
    chapter_id: str,
    max_concurrent: int = 2,
) -> List[AnswerOutput]:
    """
    Generate detailed model answers for all questions using Gemini.

    Retrieves relevant NCERT context per question for grounded answers.
    Uses bounded concurrency to balance speed and API rate limits.

    Args:
        questions: List of QuestionOutput objects
        chapter_id: Chapter identifier for RAG lookup
        max_concurrent: Maximum parallel answer generations

    Returns:
        List of AnswerOutput objects
    """
    gemini = get_gemini_client()
    answers: List[AnswerOutput] = []
    semaphore = asyncio.Semaphore(max_concurrent)

    async def gen_answer(q: QuestionOutput) -> AnswerOutput:
        """Generate answer for a single question."""
        async with semaphore:
            try:
                # Get type-specific context limits
                context_limit = get_context_limit_for_type(q.question_type, q.marks)
                top_k = get_top_k_for_type(q.question_type, q.marks)

                # Retrieve relevant context for this question
                context, _ = await NCERTRetriever.retrieve(
                    chapter_id=chapter_id,
                    query=q.question_text[:300],  # Extended query for better retrieval
                    top_k=top_k,
                )

                # Truncate context to type-specific limit
                if len(context) > context_limit:
                    context = f"{context[:int(context_limit*0.6)]}\n...[truncated]...\n{context[-int(context_limit*0.4):]}"

                # Build options string for MCQs
                options_str = ""
                if q.options:
                    options_str = "\n\nOptions:\n" + "\n".join(
                        f"{o.id}. {o.text}" for o in q.options
                    )

                # Get type-specific system prompt
                prompt_key = q.question_type.value.lower().replace("_", "")
                if prompt_key not in ANSWER_SYSTEM_PROMPTS:
                    prompt_key = "default"
                system_prompt = ANSWER_SYSTEM_PROMPTS[prompt_key]

                # Build user prompt
                user_prompt = f"""Generate a model answer for this CBSE exam question.

QUESTION: {q.question_text}{options_str}
TYPE: {q.question_type.value if hasattr(q.question_type, 'value') else q.question_type}
MARKS: {q.marks}
CORRECT ANSWER: {q.correct_answer}

NCERT CONTEXT (use ONLY this):
---
{context}
---

Write the model answer in Markdown now."""

                # Calculate max_tokens based on question type
                if q.question_type == QuestionType.LONG:
                    max_tokens = 1500  # Long answers need more tokens
                elif q.question_type == QuestionType.CASEBASED:
                    max_tokens = 1200  # Case-based also detailed
                else:
                    max_tokens = 800  # MCQs, short answers, etc.

                # Generate using Gemini
                response_text, input_tokens, output_tokens = await gemini.generate(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    expect_json=False,
                    max_tokens=max_tokens,
                    temperature=0.3,  # Slightly higher for more creative explanations
                )

                # Extract diagram instruction if present
                diagram = None
                if "[DIAGRAM:" in response_text or "[DRAW DIAGRAM:" in response_text:
                    match = re.search(r'\[(DRAW )?DIAGRAM:\s*([^\]]+)\]', response_text)
                    if match:
                        diagram = match.group(2).strip()

                # Split into answer and explanation using type-specific logic
                main_answer, explanation = split_answer_explanation(response_text, q.question_type)

                # Extract marking scheme for long answers
                marking_scheme = None
                if q.question_type == QuestionType.LONG or q.marks >= 5:
                    marking_scheme = extract_marking_scheme(response_text)

                # Validate answer length based on marks
                word_count = len(main_answer.split())
                min_words = {1: 20, 2: 40, 3: 60, 4: 80, 5: 150}.get(q.marks, 20)
                if word_count < min_words:
                    logger.warning(
                        f"Answer for {q.id} has {word_count} words, expected {min_words}+ for {q.marks} marks"
                    )

                return AnswerOutput(
                    id=f"ans_{q.id}",
                    question_id=q.id,
                    answer_markdown=main_answer,
                    explanation_markdown=explanation,
                    diagram_instruction=diagram,
                    marking_scheme=marking_scheme,
                    gemini_tokens_used=input_tokens + output_tokens,
                )

            except Exception as e:
                logger.warning(f"Answer generation failed for {q.id}: {e}")
                # Fallback: use the correct_answer as the answer
                return AnswerOutput(
                    id=f"ans_{q.id}",
                    question_id=q.id,
                    answer_markdown=q.correct_answer,
                    explanation_markdown="",
                    diagram_instruction=None,
                    gemini_tokens_used=0,
                )

    # Generate all answers with bounded concurrency
    answers = await asyncio.gather(*[gen_answer(q) for q in questions])

    logger.info(f"Generated {len(answers)} answers for {chapter_id}")
    return list(answers)


async def generate_answer_single(
    question: QuestionOutput,
    chapter_id: str,
) -> AnswerOutput:
    """
    Generate answer for a single question (convenience function).

    Args:
        question: QuestionOutput object
        chapter_id: Chapter identifier

    Returns:
        AnswerOutput object
    """
    answers = await generate_answers([question], chapter_id)
    return answers[0] if answers else AnswerOutput(
        id=f"ans_{question.id}",
        question_id=question.id,
        answer_markdown=question.correct_answer,
        explanation_markdown="",
        diagram_instruction=None,
    )
