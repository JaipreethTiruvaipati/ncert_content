import json
from pydantic import BaseModel, field_validator
from pipeline.ollama_client import call_qwen
from scraper.pdf_parser import ChapterRaw
from utils.logger import get_logger

logger = get_logger(__name__)


class SubconceptSchema(BaseModel):
    id: str
    title: str
    order_index: int
    page_start: int
    page_end: int
    key_terms: list[str]


class ConceptSchema(BaseModel):
    id: str
    title: str
    order_index: int
    subconcepts: list[SubconceptSchema]

    @field_validator("subconcepts")
    @classmethod
    def validate_subconcept_count(cls, v: list) -> list:
        if len(v) < 1:
            raise ValueError(f"Expected at least 1 subconcept, got {len(v)}")
        return v


class ConceptTree(BaseModel):
    chapter_id: str
    chapter_title: str
    concepts: list[ConceptSchema]


STRUCTURER_SYSTEM_PROMPT = """You are an expert NCERT curriculum analyst for Indian school education.
Your task is to analyze a chapter from an NCERT textbook and produce a structured concept tree.

Rules:
- Identify 3–8 major concepts (main topics) in the chapter
- For each concept, identify 2–6 subconcepts (specific, self-contained subtopics)
- Subconcepts must map to specific page ranges in the chapter
- Key terms should be the most important vocabulary per subconcept
- Return ONLY valid JSON — no preamble, no explanation, no markdown fences

JSON format:
{
  "chapter_title": "exact chapter title from the text",
  "concepts": [
    {
      "id": "c1",
      "title": "Concept Title",
      "order_index": 1,
      "subconcepts": [
        {
          "id": "c1_sc1",
          "title": "Subconcept Title",
          "order_index": 1,
          "page_start": 1,
          "page_end": 4,
          "key_terms": ["term1", "term2", "term3"]
        }
      ]
    }
  ]
}"""


async def structure_chapter(chapter_raw: ChapterRaw) -> ConceptTree:
    """
    Stage 1: Use Qwen to analyze the chapter ToC and first few pages,
    then output a structured ConceptTree.
    No RAG needed — ToC is small enough to send directly.
    Retries up to 3 times with error feedback.
    """
    user_prompt = f"""Analyze this NCERT chapter content and produce the concept tree JSON.

CHAPTER CONTENT (first 3 pages — contains table of contents and introduction):
{chapter_raw.toc_text[:3000]}

TOTAL PAGES IN CHAPTER: {chapter_raw.page_count}
CHAPTER ID: {chapter_raw.chapter_id}

Produce the JSON concept tree now."""

    last_error = ""
    for attempt in range(3):
        try:
            if last_error:
                user_prompt_with_feedback = (
                    user_prompt
                    + f"\n\nPrevious attempt FAILED with error: {last_error}\n"
                    + "Fix the JSON and try again. Return ONLY valid JSON."
                )
            else:
                user_prompt_with_feedback = user_prompt

            raw_json = await call_qwen(
                system_prompt=STRUCTURER_SYSTEM_PROMPT,
                user_prompt=user_prompt_with_feedback,
                expect_json=True,
            )
            data = json.loads(raw_json)
            data["chapter_id"] = chapter_raw.chapter_id

            # Ensure chapter_title key exists
            if "chapter_title" not in data:
                data["chapter_title"] = f"Chapter {chapter_raw.chapter_id}"

            tree = ConceptTree(**data)
            logger.info(
                f"Structured {len(tree.concepts)} concepts for {chapter_raw.chapter_id}"
            )
            return tree

        except Exception as e:
            last_error = str(e)
            logger.warning(f"Structuring attempt {attempt + 1} failed: {e}")

    raise RuntimeError(
        f"Failed to structure chapter {chapter_raw.chapter_id} after 3 attempts. "
        f"Last error: {last_error}"
    )
