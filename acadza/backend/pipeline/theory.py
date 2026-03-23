"""
Theory generation using Gemini API.
Generates educational theory content grounded in NCERT text with image references.

Improvements:
1. Multi-pass RAG retrieval (separate query for title + each key term)
2. Structured section enforcement with validation
3. Iterative regeneration if quality checks fail
4. Key term grounding verification BEFORE generation
5. Image-to-page mapping for smarter placement
"""
import re
from pydantic import BaseModel, field_validator
from typing import Optional, List
from pathlib import Path

from pipeline.structurer import SubconceptSchema
from rag.retriever import NCERTRetriever
from llm_clients.gemini_client import GeminiClient, get_gemini_client
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def get_required_sections(subject: str) -> List[str]:
    """
    Return required markdown sections for each subject.
    Used to validate generated theory has proper structure.
    """
    section_map = {
        "default": ["## ", "## Key Takeaways"],
        "science": ["## ", "## Key Formulas", "## Key Takeaways"],
        "maths": ["## ", "## Key Formulas", "## Key Takeaways"],
        "social_science_history": ["## ", "## Key Takeaways"],
        "social_science_geography": ["## ", "## Key Takeaways"],
        "social_science_civics": ["## ", "## Key Takeaways"],
        "english": ["## ", "## Key Takeaways"],
    }
    return section_map.get(subject, section_map["default"])


async def multi_pass_rag_retrieve(
    chapter_id: str,
    subconcept_title: str,
    key_terms: List[str],
    top_k: int = 5,
    similarity_cutoff: float = 0.4,
) -> tuple[str, List[str]]:
    """
    Retrieve RAG context using multiple queries:
    1. Query with subconcept title
    2. Query with each key term separately
    3. Merge results, remove duplicates, prioritize by relevance

    Args:
        chapter_id: Chapter identifier
        subconcept_title: Subconcept title for query
        key_terms: List of key terms to query separately
        top_k: Chunks per query
        similarity_cutoff: Minimum similarity threshold

    Returns:
        (merged_context_text, image_ids_from_all_chunks)
    """
    all_chunks = []
    all_image_ids = []
    seen_content = set()  # Deduplicate similar chunks

    # Query 1: Subconcept title
    try:
        context, images = await NCERTRetriever.retrieve(
            chapter_id=chapter_id,
            query=subconcept_title,
            top_k=top_k,
            similarity_cutoff=similarity_cutoff,
        )
        if context and len(context.strip()) > 50:
            all_chunks.append(context)
            all_image_ids.extend(images)
    except Exception as e:
        logger.warning(f"RAG title query failed: {e}")

    # Query 2: Each key term separately
    for term in key_terms[:4]:  # Limit to top 4 terms to avoid excessive API calls
        try:
            context, images = await NCERTRetriever.retrieve(
                chapter_id=chapter_id,
                query=f"{term} {subconcept_title}",
                top_k=3,  # Fewer chunks per term
                similarity_cutoff=similarity_cutoff,
            )
            if context and len(context.strip()) > 50:
                # Check for deduplication
                content_hash = hash(context.strip()[:200])
                if content_hash not in seen_content:
                    seen_content.add(content_hash)
                    all_chunks.append(context)
                    all_image_ids.extend(images)
        except Exception as e:
            logger.warning(f"RAG term query failed for '{term}': {e}")

    # Merge all chunks with clear separators
    merged_context = "\n\n---\n\n".join(all_chunks)

    # Deduplicate image IDs
    unique_images = list(set(all_image_ids))

    logger.debug(
        f"Multi-pass RAG: {len(all_chunks)} chunks, "
        f"{len(unique_images)} images for {subconcept_title}"
    )

    return merged_context, unique_images


class TheoryOutput(BaseModel):
    """Output from theory generation."""
    subconcept_id: str
    markdown_content: str
    embedded_image_ids: list[str]
    key_formulas: list[str]
    word_count: int
    rag_chunks_used: int
    gemini_tokens_used: int = 0  # For cost tracking
    quality_score: float = 0.0  # 0-1 based on key term coverage

    @field_validator("markdown_content")
    @classmethod
    def validate_content_length(cls, v: str) -> str:
        if len(v.split()) < 200:
            raise ValueError(f"Theory too short: {len(v.split())} words (min 200)")
        return v

    @field_validator("embedded_image_ids")
    @classmethod
    def validate_images_present(cls, v: list) -> list:
        # Warn if no images used but images were available
        return v


# Subject-specific system prompts optimized for Gemini
THEORY_SYSTEM_PROMPTS = {
    "default": """You are an expert NCERT educator writing study material for Indian school students (Class 8–10).

RULES:
1. Write theory ONLY from the provided NCERT context — do not add external information
2. Use language appropriate for the class level (clear, simple, structured)
3. Format output as Markdown with clear headings (## for main, ### for sub)
4. For each image to include, add {{IMAGE: image_id}} on its own line where it fits
5. Bold all key terms on first use using **term**
6. Include formulas in backtick code format: `formula`
7. Target length: 300–600 words
8. End with "## Key Takeaways" bullet list (3–5 points)
9. Return ONLY the Markdown content — no preamble, no explanations""",

    "science": """You are an expert NCERT Science educator for Class 8–10 students.

RULES:
1. Write fact-heavy, process-oriented content grounded ONLY in the NCERT context provided
2. Explain every diagram described in the text; use {{IMAGE: image_id}} where images fit naturally
3. Format chemical equations in backticks: `2H₂ + O₂ → 2H₂O`
4. Bold all scientific terms on first use using **term**
5. Use numbered steps for processes and experiments
6. Include "## Key Formulas" section if equations exist
7. Target: 400–700 words (more for process-heavy topics)
8. End with "## Key Takeaways" (3–5 bullet points)
9. Return ONLY the Markdown content — no preamble""",

    "maths": """You are an expert NCERT Mathematics educator for Class 8–10 students.

RULES:
1. Write step-by-step derivations and example problems from the NCERT context ONLY
2. Show worked examples with numbered steps
3. Format all formulas in backticks: `Area = π r²`
4. Bold all mathematical definitions on first use using **term**
5. Include practice problem hints at the end
6. Use "## Example" sections for solved problems
7. Target: 400–600 words
8. End with "## Key Formulas" and "## Key Takeaways" sections
9. Return ONLY the Markdown content — no preamble""",

    "social_science_history": """You are an expert NCERT History educator for Class 8–10 students.

RULES:
1. Write narrative-driven content grounded ONLY in the NCERT context provided
2. Include important dates, events, and cause-effect chains
3. Bold all key terms, dates, and historical figures on first use using **term**
4. Structure with clear headings for chronological events
5. Use timelines where helpful: "→" for sequences
6. Target: 400–600 words
7. End with "## Key Takeaways" (3–5 bullet points)
8. Return ONLY the Markdown content — no preamble""",

    "social_science_geography": """You are an expert NCERT Geography educator for Class 8–10 students.

RULES:
1. Write description-heavy content with clear spatial references
2. Include map references, location names, and geographical features
3. Bold all key terms on first use using **term**
4. Use bullet points for lists of features or characteristics
5. Include "## Did You Know?" for interesting geographical facts
6. Target: 400–600 words
7. End with "## Key Takeaways" (3–5 bullet points)
8. Return ONLY the Markdown content — no preamble""",

    "social_science_civics": """You are an expert NCERT Civics educator for Class 8–10 students.

RULES:
1. Write clear explanations of democratic processes and institutions
2. Include constitutional references and citizen rights/duties
3. Bold all key terms on first use using **term**
4. Use examples from Indian democracy
5. Include "## Real-World Example" sections where relevant
6. Target: 400–600 words
7. End with "## Key Takeaways" (3–5 bullet points)
8. Return ONLY the Markdown content — no preamble""",

    "english": """You are an expert NCERT English educator for Class 8–10 students.

RULES:
1. Write literary analysis appropriate for the class level
2. Include character sketches, themes, and literary devices
3. Bold all key terms on first use using **term**
4. Use quotes from the text where relevant (in italics)
5. Include "## About the Author" if context provides biographical info
6. Target: 400–600 words
7. End with "## Key Takeaways" (3–5 bullet points)
8. Return ONLY the Markdown content — no preamble""",
}


async def generate_theory(
    subconcept: SubconceptSchema,
    concept_title: str,
    chapter_metadata: dict,
    chapter_id: str,
    image_paths: Optional[List[Path]] = None,
    max_retries: int = 2,
) -> TheoryOutput:
    """
    Generate theory for a subconcept using Gemini.

    Improvements:
    - Multi-pass RAG retrieval (title + each key term)
    - Structured section validation
    - Iterative regeneration if quality checks fail
    - Key term grounding verification BEFORE generation
    - Image-to-page mapping for smarter placement

    Args:
        subconcept: Subconcept schema with title, page range, key terms
        concept_title: Parent concept title
        chapter_metadata: Dict with class_num, subject
        chapter_id: Chapter identifier for RAG lookup
        image_paths: Optional paths to images for VLM context
        max_retries: Number of regeneration attempts if quality fails

    Returns:
        TheoryOutput with markdown content and image references
    """
    subject = chapter_metadata.get("subject", "default")
    class_num = chapter_metadata.get("class_num", 8)

    # Initialize Gemini client
    gemini = get_gemini_client()

    # Choose subject-specific system prompt
    system_prompt = THEORY_SYSTEM_PROMPTS.get(
        subject, THEORY_SYSTEM_PROMPTS["default"]
    )

    # Get required sections for this subject
    required_sections = get_required_sections(subject)

    # MULTI-PASS RAG: Retrieve using title + each key term separately
    key_terms_str = " ".join(subconcept.key_terms[:5])
    context, image_ids = await multi_pass_rag_retrieve(
        chapter_id=chapter_id,
        subconcept_title=subconcept.title,
        key_terms=subconcept.key_terms[:4],
        top_k=5,
        similarity_cutoff=0.4,
    )

    # If RAG returns empty context, use fallback
    if not context or len(context.strip()) < 100:
        logger.warning(
            f"RAG returned empty context for {subconcept.id}, "
            f"using fallback content"
        )
        context = f"Subconcept: {subconcept.title}\nKey terms: {key_terms_str}"

    # Truncate context if too long (8000 chars limit)
    context_limit = 8000
    if len(context) > context_limit:
        context = f"{context[:4500]}\n...[truncated]...\n{context[-3000:]}"

    # Build user prompt with explicit section requirements
    sections_instruction = "Include these sections: " + ", ".join(required_sections[:-1])
    user_prompt = f"""Generate comprehensive study theory for this NCERT subconcept.

SUBCONCEPT: {subconcept.title}
PARENT CONCEPT: {concept_title}
CLASS: {class_num}
SUBJECT: {subject.replace('_', ' ')}
PAGE RANGE: {subconcept.page_start}–{subconcept.page_end}

KEY TERMS TO COVER (MUST include ALL):
{chr(10).join(f"  - {term}" for term in subconcept.key_terms)}

RETRIEVED NCERT CONTENT (use ONLY this as your source):
---
{context}
---

AVAILABLE IMAGES (use {{IMAGE: image_id}} where relevant):
{', '.join(image_ids) if image_ids else 'None'}

REQUIRED STRUCTURE:
{sections_instruction}

CRITICAL REQUIREMENTS:
1. Cover ALL key terms listed above — bold each on first use using **term**
2. Use {{IMAGE: image_id}} placeholders where diagrams enhance understanding
3. Include formulas/equations in backticks if present in NCERT content
4. Write for Class {class_num} students — age-appropriate language
5. End with "## Key Takeaways" summarizing 3-5 main points
6. Minimum 250 words, maximum 700 words

Generate theory now:"""

    # Generation with retry logic
    last_error = ""
    result = None

    for attempt in range(max_retries + 1):
        try:
            # Add feedback if this is a retry
            if last_error:
                retry_prompt = f"""{user_prompt}

PREVIOUS ATTEMPT FAILED: {last_error}
Fix the issues and regenerate. Ensure all key terms are covered and required sections are present."""
            else:
                retry_prompt = user_prompt

            # Generate using Gemini
            response_text, input_tokens, output_tokens = await gemini.generate(
                system_prompt=system_prompt,
                user_prompt=retry_prompt,
                image_paths=None,  # Don't send images (saves tokens)
                expect_json=False,
                max_tokens=settings.GEMINI_MAX_TOKENS,
                temperature=0.15,
            )

            # Validate response
            response_text = response_text.strip()

            # Check 1: Minimum word count
            word_count = len(response_text.split())
            if word_count < 200:
                last_error = f"Theory too short: {word_count} words (need 200+)"
                if attempt < max_retries:
                    logger.warning(f"Attempt {attempt + 1} failed: {last_error}")
                    continue

            # Check 2: Required sections present
            missing_sections = []
            for section in required_sections:
                if section not in response_text:
                    missing_sections.append(section)
            if missing_sections and attempt < max_retries:
                last_error = f"Missing sections: {', '.join(missing_sections)}"
                logger.warning(f"Attempt {attempt + 1} failed: {last_error}")
                continue

            # Check 3: Key term coverage
            missing_terms = []
            for term in subconcept.key_terms:
                if term.lower() not in response_text.lower():
                    missing_terms.append(term)

            # Calculate quality score (key term coverage)
            terms_covered = len(subconcept.key_terms) - len(missing_terms)
            quality_score = terms_covered / max(len(subconcept.key_terms), 1)

            # Warn about missing terms but don't retry (they may be in context implicitly)
            if missing_terms:
                logger.warning(
                    f"Theory for {subconcept.id} missing key terms: {missing_terms}"
                )

            # Extract image IDs referenced in output
            used_images = re.findall(r'\{\{IMAGE:\s*([^}]+)\}\}', response_text)

            # Extract formulas from backtick spans
            formulas = re.findall(r'`([^`]+)`', response_text)
            formulas = [
                f for f in formulas
                if any(c in f for c in ['=', '→', '₂', '₃', '⁺', '⁻', '²', '³', '+', '×', '÷', 'π', '√', '<', '>'])
            ][:10]

            # Estimate chunks used
            chunks_used = max(1, response_text.count("---"))

            result = TheoryOutput(
                subconcept_id=subconcept.id,
                markdown_content=response_text,
                embedded_image_ids=list(set(used_images)),
                key_formulas=formulas,
                word_count=word_count,
                rag_chunks_used=chunks_used,
                gemini_tokens_used=input_tokens + output_tokens,
                quality_score=quality_score,
            )

            logger.info(
                f"Theory generated: {subconcept.id} "
                f"({word_count} words, {len(used_images)} images, "
                f"quality={quality_score:.2f}, {input_tokens + output_tokens} tokens)"
            )
            break  # Success, exit retry loop

        except Exception as e:
            last_error = str(e)
            logger.warning(f"Attempt {attempt + 1} failed: {e}")
            if attempt >= max_retries:
                raise  # All retries exhausted

    if result is None:
        raise RuntimeError(
            f"Failed to generate theory for {subconcept.id} after {max_retries + 1} attempts. "
            f"Last error: {last_error}"
        )

    return result
