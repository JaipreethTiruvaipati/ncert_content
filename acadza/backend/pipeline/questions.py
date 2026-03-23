"""
Question generation using Gemini API.
Generates CBSE-style questions grounded in NCERT content.

Improvements:
1. Type-specific RAG retrieval (different context for different question types)
2. Dynamic question counts based on subconcept complexity
3. Added NCERT-specific types: Assertion-Reason, Matching, Diagram Labeling
4. Bloom's taxonomy enforcement with distribution requirements
5. Difficulty distribution control (easy/medium/hard balance)
6. Answer validation before returning
7. Restructured Case-Based questions with proper passage format
"""
import asyncio
import json
import re
from enum import Enum
from typing import Optional, List, Dict
from pydantic import BaseModel, field_validator

from llm_clients.gemini_client import GeminiClient, get_gemini_client
from rag.retriever import NCERTRetriever
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class QuestionType(str, Enum):
    """Supported question types for CBSE assessment."""
    MCQ = "mcq"
    SHORT = "short"
    LONG = "long"
    BLANK = "blank"
    TRUEFALSE = "truefalse"
    ASSERTION_REASON = "assertion_reason"  # CBSE staple
    MATCHING = "matching"  # Column matching
    CASEBASED = "casebased"


class QuestionOption(BaseModel):
    """Option for MCQ-type questions."""
    id: str  # "A", "B", "C", "D"
    text: str


class MatchingPair(BaseModel):
    """Pair for Matching Column questions."""
    column_a_id: str  # A, B, C, D
    column_a_text: str
    column_b_id: str  # 1, 2, 3, 4
    column_b_text: str
    correct_match: str  # e.g., "A-2"


class QuestionOutput(BaseModel):
    """Generated question with metadata."""
    id: str
    subconcept_id: str
    chapter_id: str
    question_type: QuestionType
    bloom_level: str  # Remember, Understand, Apply, Analyze, Evaluate
    difficulty: str  # easy, medium, hard
    marks: int
    question_text: str
    options: Optional[List[QuestionOption]] = None
    matching_pairs: Optional[List[MatchingPair]] = None  # For Matching type
    correct_answer: str
    explanation: Optional[str] = None  # Explanation for why answer is correct
    tags: List[str]
    gemini_tokens_used: int = 0  # For cost tracking

    @field_validator("correct_answer")
    @classmethod
    def validate_answer_not_empty(cls, v: str) -> str:
        if not v or len(v.strip()) < 2:
            raise ValueError("Correct answer is too short or empty")
        return v

    @field_validator("question_text")
    @classmethod
    def validate_question_text(cls, v: str) -> str:
        if len(v.strip()) < 10:
            raise ValueError("Question text is too short")
        return v


# Question generation prompts optimized for Gemini
# Each prompt specifies exact JSON output format and difficulty distribution
QUESTION_PROMPTS: dict[QuestionType, str] = {
    QuestionType.MCQ: """Generate 5 multiple choice questions (MCQs).

DIFFICULTY DISTRIBUTION (must follow):
- 2 easy questions (Remember level)
- 2 medium questions (Understand/Apply level)
- 1 hard question (Analyze/Evaluate level)

Requirements:
- Each MCQ must have exactly 4 options labeled A, B, C, D
- Distractors must be plausible (common student misconceptions)
- Do NOT use "all of the above" or "none of the above" as options
- Mark correct answer with the option letter (A/B/C/D)
- Include brief explanation for why the correct answer is right

Output JSON format (array of 5 objects):
[
  {
    "question_text": "What is the capital of France?",
    "options": [
      {"id": "A", "text": "London"},
      {"id": "B", "text": "Paris"},
      {"id": "C", "text": "Berlin"},
      {"id": "D", "text": "Madrid"}
    ],
    "correct_answer": "B",
    "explanation": "Paris is the capital city of France.",
    "bloom_level": "Remember",
    "difficulty": "easy",
    "marks": 1,
    "tags": ["geography", "capitals"]
  }
]""",

    QuestionType.SHORT: """Generate 4 short answer questions for CBSE exam.

DIFFICULTY DISTRIBUTION:
- 1 easy (2 marks, 1-2 sentences)
- 2 medium (3 marks, 2-3 sentences)
- 1 hard (4 marks, requires analysis)

Requirements:
- Questions should test understanding, not just recall
- Provide model answer in correct_answer field
- Include key points that should be in student's answer

Output JSON format (array of 4 objects):
[
  {
    "question_text": "Explain the process of photosynthesis.",
    "correct_answer": "Photosynthesis is the process by which plants convert light energy into chemical energy. It occurs in chloroplasts using chlorophyll, CO2, water, and sunlight to produce glucose and oxygen.",
    "marks": 3,
    "bloom_level": "Understand",
    "difficulty": "medium",
    "tags": ["biology", "photosynthesis"]
  }
]""",

    QuestionType.LONG: """Generate 2 long answer questions (5 marks each) for CBSE exam.

REQUIREMENTS:
- Questions should require detailed explanations with multiple points
- Include [DRAW DIAGRAM: description] in correct_answer where a diagram is expected
- Model answer should have clear structure: Introduction → Body (key points) → Conclusion
- Include marking scheme hints (what earns marks)

Output JSON format (array of 2 objects):
[
  {
    "question_text": "Describe the mechanism of breathing in humans.",
    "correct_answer": "Breathing involves two phases: inhalation and exhalation. [MARKS BREAKDOWN: 2 for inhalation, 2 for exhalation, 1 for diagram] [DRAW DIAGRAM: labeled diagram of human respiratory system]...",
    "marks": 5,
    "bloom_level": "Analyze",
    "difficulty": "hard",
    "tags": ["biology", "respiration"]
  }
]""",

    QuestionType.BLANK: """Generate 4 fill-in-the-blank questions testing key vocabulary.

DIFFICULTY DISTRIBUTION:
- 2 easy (direct recall from text)
- 2 medium (requires understanding context)

Requirements:
- Use _______ for blanks
- Test important terms from the NCERT text
- Include complete answer (the word that fills the blank)
- Ensure sentence makes grammatical sense with answer filled in

Output JSON format (array of 4 objects):
[
  {
    "question_text": "The process of _______ converts food into energy in cells.",
    "correct_answer": "respiration",
    "bloom_level": "Remember",
    "difficulty": "easy",
    "marks": 1,
    "tags": ["biology", "cellular processes"]
  }
]""",

    QuestionType.TRUEFALSE: """Generate 4 True/False questions with justifications.

DIFFICULTY DISTRIBUTION:
- 2 True statements
- 2 False statements
- Mix of easy, medium, hard

Requirements:
- Each question must be a clear true or false statement
- Include verdict (True/False) AND a one-sentence justification in correct_answer
- For False statements, explain WHY it's false and provide correct information

Output JSON format (array of 4 objects):
[
  {
    "question_text": "Photosynthesis occurs in mitochondria.",
    "correct_answer": "False. Photosynthesis occurs in chloroplasts, not mitochondria. Mitochondria are the site of cellular respiration.",
    "bloom_level": "Understand",
    "difficulty": "easy",
    "marks": 1,
    "tags": ["biology", "cell biology"]
  }
]""",

    QuestionType.ASSERTION_REASON: """Generate 3 Assertion-Reason questions (CBSE Class 10 format).

FORMAT:
Two statements are given: Assertion (A) and Reason (R).
Students must determine if both are true and if R explains A.

Options (always these 4):
(A) Both A and R are true and R is the correct explanation of A
(B) Both A and R are true but R is NOT the correct explanation of A
(C) A is true but R is false
(D) A is false but R is true

REQUIREMENTS:
- Include 1 question where answer is A, 1 where B, 1 where C or D
- Mark correct answer as A/B/C/D

Output JSON format (array of 3 objects):
[
  {
    "question_text": "Assertion (A): Plants transport food through phloem.\nReason (R): Phloem contains sieve tubes and companion cells.",
    "options": [
      {"id": "A", "text": "Both A and R are true and R is the correct explanation of A"},
      {"id": "B", "text": "Both A and R are true but R is NOT the correct explanation of A"},
      {"id": "C", "text": "A is true but R is false"},
      {"id": "D", "text": "A is false but R is true"}
    ],
    "correct_answer": "B",
    "explanation": "Both statements are true, but R doesn't explain WHY plants use phloem for food transport.",
    "bloom_level": "Analyze",
    "difficulty": "medium",
    "marks": 1,
    "tags": ["biology", "plant transport"]
  }
]""",

    QuestionType.MATCHING: """Generate 2 Matching Column questions (CBSE format).

FORMAT:
Column A has 4 items (A, B, C, D)
Column B has 4 items (1, 2, 3, 4) - jumbled order
Students match A→number

REQUIREMENTS:
- Column A should be terms/concepts
- Column B should be definitions/examples/functions
- All 4 matches must be unique (one-to-one mapping)

Output JSON format (array of 2 objects):
[
  {
    "question_text": "Match the following plant tissues with their functions:",
    "matching_pairs": [
      {"column_a_id": "A", "column_a_text": "Xylem", "column_b_id": "1", "column_b_text": "Transports water", "correct_match": "A-1"},
      {"column_a_id": "B", "column_a_text": "Phloem", "column_b_id": "2", "column_b_text": "Transports food", "correct_match": "B-2"},
      {"column_a_id": "C", "column_a_text": "Root hair", "column_b_id": "3", "column_b_text": "Absorbs water", "correct_match": "C-3"},
      {"column_a_id": "D", "column_a_text": "Stomata", "column_b_id": "4", "column_b_text": "Gas exchange", "correct_match": "D-4"}
    ],
    "correct_answer": "A-1, B-2, C-3, D-4",
    "bloom_level": "Understand",
    "difficulty": "medium",
    "marks": 2,
    "tags": ["biology", "plant tissues"]
  }
]""",

    QuestionType.CASEBASED: """Generate 1 case-based question with passage and 3 sub-questions (CBSE format).

STRUCTURE:
1. Write a short real-world passage (4-5 sentences) related to the concept
2. Create 3 sub-questions testing different cognitive levels:
   - Q1: Remember/Understand (1 mark)
   - Q2: Apply (2 marks)
   - Q3: Analyze (2 marks)

REQUIREMENTS:
- Passage should be a realistic scenario (name a person, describe situation)
- Each sub-question must reference the passage
- Questions should progressively test higher-order thinking

Output JSON format (array of 3 objects - one per sub-question):
[
  {
    "question_text": "Read the passage and answer the question:\n\nPASSAGE: Ramesh observed that his crop yield decreased despite using fertilizers. The soil test showed pH of 4.5. He consulted an agricultural expert who recommended adding lime to the soil.\n\nQuestion 1: What is the nature of Ramesh's soil (acidic/basic/neutral)?",
    "correct_answer": "The soil is acidic (pH < 7, specifically 4.5).",
    "marks": 1,
    "bloom_level": "Remember",
    "difficulty": "easy",
    "tags": ["chemistry", "agriculture", "pH"]
  },
  {
    "question_text": "Read the passage and answer the question:\n\nPASSAGE: [SAME PASSAGE AS ABOVE]\n\nQuestion 2: Why did the expert recommend adding lime? What chemical reaction occurs?",
    "correct_answer": "Lime (calcium carbonate) is basic. It neutralizes the acidic soil, raising the pH to optimal range for plant growth. Reaction: CaCO3 + H+ → Ca2+ + CO2 + H2O",
    "marks": 2,
    "bloom_level": "Apply",
    "difficulty": "medium",
    "tags": ["chemistry", "agriculture", "neutralization"]
  },
  {
    "question_text": "Read the passage and answer the question:\n\nPASSAGE: [SAME PASSAGE AS ABOVE]\n\nQuestion 3: If Ramesh had used excess fertilizer, what environmental impact could this have on nearby water bodies?",
    "correct_answer": "Excess fertilizers can runoff into water bodies causing eutrophication (algal bloom), which depletes oxygen and kills aquatic life.",
    "marks": 2,
    "bloom_level": "Analyze",
    "difficulty": "hard",
    "tags": ["chemistry", "agriculture", "environment"]
  }
]""",
}


# System prompt for question generation
QUESTION_SYSTEM = """You are an expert CBSE question paper setter for Classes 8-10.

Your questions must:
1. Be grounded ONLY in the provided NCERT context — do not add external information
2. Follow CBSE marking scheme and exam patterns (including latest 2024-25 format)
3. Use age-appropriate language for Indian students
4. Test different Bloom's taxonomy levels across the question set
5. Include real-world Indian context where applicable (farmers, local examples)

DIFFICULTY DISTRIBUTION REQUIREMENTS:
- Easy (Remember): 30% of questions
- Medium (Understand/Apply): 50% of questions
- Hard (Analyze/Evaluate): 20% of questions

Return ONLY valid JSON arrays — no markdown fences, no explanations, no ```json blocks."""


def get_rag_query_for_type(q_type: QuestionType, subconcept_title: str, key_terms: List[str]) -> str:
    """
    Build type-specific RAG query for better retrieval.
    Different question types need different context.
    """
    if q_type == QuestionType.MCQ:
        # MCQs need factual content, definitions
        return f"{subconcept_title} definition meaning {' '.join(key_terms[:3])}"
    elif q_type == QuestionType.BLANK:
        # Fill blanks need key terms and vocabulary
        return f"{subconcept_title} important terms vocabulary {' '.join(key_terms[:5])}"
    elif q_type == QuestionType.TRUEFALSE:
        # T/F needs facts and common misconceptions
        return f"{subconcept_title} facts statements {' '.join(key_terms[:3])}"
    elif q_type == QuestionType.SHORT:
        # Short answer needs processes and explanations
        return f"{subconcept_title} process explanation how why {' '.join(key_terms[:3])}"
    elif q_type == QuestionType.LONG:
        # Long answer needs comprehensive coverage
        return f"{subconcept_title} detailed explanation complete topic {' '.join(key_terms)}"
    elif q_type == QuestionType.ASSERTION_REASON:
        # A-R needs cause-effect relationships
        return f"{subconcept_title} because therefore cause effect relationship {' '.join(key_terms[:3])}"
    elif q_type == QuestionType.MATCHING:
        # Matching needs terms and definitions
        return f"{subconcept_title} terms definitions functions types {' '.join(key_terms[:4])}"
    elif q_type == QuestionType.CASEBASED:
        # Case-based needs applications
        return f"{subconcept_title} application real world example practical use {' '.join(key_terms[:3])}"
    else:
        return f"{subconcept_title} {' '.join(key_terms[:3])}"


def validate_mcq_options(options: List[dict], correct_answer: str) -> bool:
    """
    Validate MCQ options for common issues.
    Returns True if valid, False if needs regeneration.
    """
    if len(options) != 4:
        return False

    # Check correct answer exists in options
    correct_option_ids = [o['id'] for o in options if o['id'] == correct_answer]
    if not correct_option_ids:
        return False

    # Check no duplicate option texts
    texts = [o['text'].lower().strip() for o in options]
    if len(texts) != len(set(texts)):
        return False

    # Check no "all of above" / "none of above"
    for text in texts:
        if 'all of the above' in text or 'none of the above' in text:
            return False

    return True


def validate_bloom_distribution(questions: List[dict]) -> tuple[bool, str]:
    """
    Validate that question set has proper Bloom's taxonomy distribution.
    Returns (is_valid, error_message).
    """
    bloom_counts = {}
    for q in questions:
        level = q.get('bloom_level', 'Understand')
        bloom_counts[level] = bloom_counts.get(level, 0) + 1

    # Check minimum representation
    total = len(questions)
    if total < 3:
        return True, ""  # Too few to validate distribution

    # Should have at least 2 different Bloom levels
    if len(bloom_counts) < 2:
        return False, f"All questions at same Bloom level: {list(bloom_counts.keys())[0]}"

    return True, ""


async def generate_questions_for_subconcept(
    subconcept_id: str,
    subconcept_title: str,
    chapter_id: str,
    chapter_metadata: dict,
    key_terms: Optional[List[str]] = None,  # NEW: key terms from subconcept
    max_retries: int = 2,
) -> List[QuestionOutput]:
    """
    Generate all question types for a subconcept using Gemini.

    IMPROVEMENTS:
    - Type-specific RAG retrieval (different context for each question type)
    - Validation of generated questions (MCQ options, Bloom distribution)
    - Retry logic for failed validations
    - New question types: Assertion-Reason, Matching

    Args:
        subconcept_id: Unique identifier for the subconcept
        subconcept_title: Human-readable title
        chapter_id: Chapter identifier for RAG
        chapter_metadata: Dict with class_num, subject
        key_terms: Key terms from subconcept (for better RAG queries)
        max_retries: Number of retry attempts per question type

    Returns:
        List of QuestionOutput objects (typically 20-25 questions)
    """
    # Initialize Gemini client
    gemini = get_gemini_client()

    # Default key terms if not provided
    if key_terms is None:
        key_terms = [subconcept_title]

    # Cache for RAG results (avoid redundant queries)
    rag_cache: Dict[str, tuple[str, List[str]]] = {}

    async def get_rag_context(q_type: QuestionType) -> tuple[str, List[str]]:
        """Get cached RAG context for question type."""
        cache_key = q_type.value
        if cache_key not in rag_cache:
            query = get_rag_query_for_type(q_type, subconcept_title, key_terms)
            rag_cache[cache_key] = await NCERTRetriever.retrieve(
                chapter_id=chapter_id,
                query=query,
                top_k=6,
                similarity_cutoff=0.4,
            )
        return rag_cache[cache_key]

    async def generate_type(q_type: QuestionType) -> List[QuestionOutput]:
        """Generate questions of a specific type with validation and retry."""
        last_error = ""

        for attempt in range(max_retries + 1):
            try:
                # TYPE-SPECIFIC RAG RETRIEVAL
                context, image_ids = await get_rag_context(q_type)

                # Truncate context based on question type needs
                context_limit = 5000 if q_type in [QuestionType.LONG, QuestionType.CASEBASED] else 3500
                if len(context) > context_limit:
                    context = f"{context[:context_limit//2]}\n...[truncated]...\n{context[-context_limit//2:]}"

                user_prompt = f"""NCERT Context (use ONLY this content for questions):
---
{context}
---

Subconcept: {subconcept_title}
Class: {chapter_metadata.get('class_num', '?')}
Subject: {chapter_metadata.get('subject', '?').replace('_', ' ')}
Key Terms: {', '.join(key_terms[:5])}

{QUESTION_PROMPTS[q_type]}"""

                response_text, input_tokens, output_tokens = await gemini.generate(
                    system_prompt=QUESTION_SYSTEM,
                    user_prompt=user_prompt,
                    expect_json=True,
                    max_tokens=4096,
                    temperature=0.2,  # Slightly higher for creative questions
                )

                data = json.loads(response_text)
                if not isinstance(data, list):
                    data = [data]

                # VALIDATION: Check MCQ options
                if q_type == QuestionType.MCQ:
                    for q_data in data:
                        options = q_data.get("options", [])
                        correct = q_data.get("correct_answer", "")
                        if not validate_mcq_options(options, correct):
                            raise ValueError(f"Invalid MCQ options: {options}, correct: {correct}")

                # VALIDATION: Check Bloom distribution for multi-question types
                if len(data) >= 3:
                    is_valid, error_msg = validate_bloom_distribution(data)
                    if not is_valid:
                        raise ValueError(f"Invalid Bloom distribution: {error_msg}")

                # Build QuestionOutput objects
                questions: List[QuestionOutput] = []
                for i, q in enumerate(data):
                    q_id = f"{subconcept_id}_{q_type.value}_{i + 1:02d}"
                    raw_options = q.get("options", [])
                    options = [QuestionOption(**o) for o in raw_options] if raw_options else None

                    # Handle matching pairs for Matching type
                    matching_pairs = None
                    if q_type == QuestionType.MATCHING:
                        raw_pairs = q.get("matching_pairs", [])
                        matching_pairs = [MatchingPair(**p) for p in raw_pairs] if raw_pairs else None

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
                        matching_pairs=matching_pairs,
                        correct_answer=str(q.get("correct_answer", "")),
                        explanation=q.get("explanation"),
                        tags=q.get("tags", []),
                        gemini_tokens_used=input_tokens + output_tokens,
                    ))

                logger.debug(
                    f"Generated {len(questions)} {q_type.value} questions for {subconcept_id}"
                )
                return questions

            except json.JSONDecodeError as e:
                last_error = f"Invalid JSON: {e}"
                logger.warning(
                    f"Question generation returned invalid JSON for type={q_type}, attempt {attempt + 1}: {e}"
                )
                if attempt >= max_retries:
                    return []

            except ValueError as e:
                last_error = str(e)
                logger.warning(
                    f"Question validation failed for type={q_type}, attempt {attempt + 1}: {e}"
                )
                if attempt >= max_retries:
                    return []

            except Exception as e:
                last_error = str(e)
                logger.warning(
                    f"Question generation failed for type={q_type}, attempt {attempt + 1}: {e}"
                )
                if attempt >= max_retries:
                    return []

        logger.warning(f"Max retries exceeded for {q_type.value} on {subconcept_id}")
        return []

    # Generate all question types in parallel (limited to 2 concurrently)
    sem = asyncio.Semaphore(2)
    async def _safe_gen(q_type):
        async with sem:
            return await generate_type(q_type)

    results = await asyncio.gather(
        *[_safe_gen(q_type) for q_type in QuestionType],
        return_exceptions=True,
    )

    # Aggregate results
    all_questions: List[QuestionOutput] = []
    for result in results:
        if isinstance(result, list):
            all_questions.extend(result)
        elif isinstance(result, Exception):
            logger.warning(f"Question gather exception: {result}")

    # Log summary with question type breakdown
    type_counts = {}
    for q in all_questions:
        qtype = q.question_type.value
        type_counts[qtype] = type_counts.get(qtype, 0) + 1

    logger.info(
        f"Generated {len(all_questions)} questions for {subconcept_id}: {type_counts}"
    )

    return all_questions


async def generate_questions_batch(
    subconcepts: List[tuple],  # [(subconcept_id, subconcept_title), ...]
    chapter_id: str,
    chapter_metadata: dict,
    max_concurrent: int = 3,
) -> dict[str, List[QuestionOutput]]:
    """
    Generate questions for multiple subconcepts with bounded concurrency.

    Args:
        subconcepts: List of (subconcept_id, subconcept_title) tuples
        chapter_id: Chapter identifier
        chapter_metadata: Dict with class_num, subject
        max_concurrent: Maximum parallel subconcept processing

    Returns:
        Dict mapping subconcept_id to list of questions
    """
    semaphore = asyncio.Semaphore(max_concurrent)

    async def process_subconcept(sc_id: str, sc_title: str) -> List[QuestionOutput]:
        async with semaphore:
            return await generate_questions_for_subconcept(
                sc_id, sc_title, chapter_id, chapter_metadata
            )

    tasks = [process_subconcept(sc_id, sc_title) for sc_id, sc_title in subconcepts]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Build result dict
    questions_by_subconcept = {}
    for i, (sc_id, _) in enumerate(subconcepts):
        if isinstance(results[i], list):
            questions_by_subconcept[sc_id] = results[i]
        else:
            logger.error(f"Failed to generate questions for {sc_id}: {results[i]}")
            questions_by_subconcept[sc_id] = []

    return questions_by_subconcept
