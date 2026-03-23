import re
from pydantic import BaseModel
from pipeline.ollama_client import call_qwen
from pipeline.structurer import SubconceptSchema
from rag.retriever import NCERTRetriever
from utils.logger import get_logger

logger = get_logger(__name__)


class TheoryOutput(BaseModel):
    subconcept_id: str
    markdown_content: str
    embedded_image_ids: list[str]
    key_formulas: list[str]
    word_count: int
    rag_chunks_used: int


THEORY_SYSTEM_PROMPTS = {
    "default": """You are an expert NCERT educator writing study material for Indian school students (Class 8–10).

Rules:
- Write theory ONLY from the provided NCERT context — do not add external information
- Use language appropriate for the class level (clear, simple, structured)
- Format output as Markdown with clear headings (## for main, ### for sub)
- For each image referenced in context, include {{IMAGE: image_id}} on its own line where the image fits
- Bold all key terms on first use
- Include formulas in backtick code format exactly as in the NCERT text
- Target length: 300–600 words
- End with a "## Key Takeaways" bullet list (3–5 points)
- Do NOT include any preamble or explanation outside the Markdown""",

    "science": """You are an expert NCERT Science educator for Class 8–10 students.

Rules:
- Write fact-heavy, process-oriented content grounded ONLY in the NCERT context provided
- Explain every diagram described in the text; use {{IMAGE: image_id}} where images fit
- Format chemical equations in backticks: `2H₂ + O₂ → 2H₂O`
- Bold all scientific terms on first use
- Use numbered steps for processes and experiments
- Target: 350–600 words
- End with "## Key Takeaways" (3–5 bullet points)""",

    "maths": """You are an expert NCERT Mathematics educator for Class 8–10 students.

Rules:
- Write step-by-step derivations and example problems from the NCERT context ONLY
- Show worked examples with numbered steps
- Format all formulas in backticks: `Area = π r²`
- Bold all mathematical definitions on first use
- Include practice problem hints at the end
- Target: 300–500 words
- End with "## Key Formulas" and "## Key Takeaways" sections""",

    "social_science_history": """You are an expert NCERT History educator for Class 8–10 students.

Rules:
- Write narrative-driven content grounded ONLY in the NCERT context provided
- Include important dates, events, and cause-effect chains
- Bold all key terms, dates, and historical figures on first use
- Structure with clear headings for chronological events
- Target: 350–550 words
- End with "## Key Takeaways" (3–5 bullet points)""",
}


async def generate_theory(
    subconcept: SubconceptSchema,
    concept_title: str,
    chapter_metadata: dict,
    chapter_id: str,
) -> TheoryOutput:
    """
    Stage 2: For each subconcept, retrieve relevant NCERT chunks via RAG,
    then generate Markdown theory grounded strictly in those chunks.
    """
    subject = chapter_metadata.get("subject", "")
    class_num = chapter_metadata.get("class_num", "")

    # Choose subject-specific system prompt
    system_prompt = THEORY_SYSTEM_PROMPTS.get(
        subject, THEORY_SYSTEM_PROMPTS["default"]
    )

    # Build RAG query combining subconcept + context
    rag_query = (
        f"{subconcept.title} {concept_title} "
        f"Class {class_num} {subject.replace('_', ' ')}"
    )

    context, image_ids = await NCERTRetriever.retrieve(
        chapter_id=chapter_id,
        query=rag_query,
        top_k=5,
    )

    user_prompt = f"""Generate study theory for the following NCERT subconcept as Markdown.

SUBCONCEPT: {subconcept.title}
PARENT CONCEPT: {concept_title}
CLASS: {class_num}
SUBJECT: {subject.replace('_', ' ')}
PAGE RANGE: {subconcept.page_start}–{subconcept.page_end}
KEY TERMS TO COVER: {', '.join(subconcept.key_terms)}

RETRIEVED NCERT CONTENT (use ONLY this as your source):
{context}

AVAILABLE IMAGES ON THESE PAGES:
{', '.join(image_ids) if image_ids else 'None'}

Write the theory Markdown now. Use {{{{IMAGE: image_id}}}} (double braces) to embed images."""

    markdown = await call_qwen(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )

    # Extract image IDs actually referenced in the output
    used_images = re.findall(r'\{\{IMAGE:\s*([^}]+)\}\}', markdown)

    # Extract formulas from backtick spans
    formulas = re.findall(r'`([^`]+)`', markdown)
    formulas = [
        f for f in formulas
        if any(c in f for c in ['=', '→', '₂', '²', '+', '×', '÷', 'π'])
    ]

    chunks_used = max(1, markdown.count("---"))

    result = TheoryOutput(
        subconcept_id=subconcept.id,
        markdown_content=markdown,
        embedded_image_ids=list(set(used_images)),
        key_formulas=formulas[:10],
        word_count=len(markdown.split()),
        rag_chunks_used=chunks_used,
    )

    logger.info(
        f"Theory generated: {subconcept.id} "
        f"({result.word_count} words, "
        f"{len(result.embedded_image_ids)} images)"
    )
    return result
