"""
Chapter structuring using Gemini API.
Analyzes NCERT chapter content and produces a structured concept tree.

Two-pass approach:
1. Extract section headers from full chapter text with page numbers
2. Build grounded concept tree using headers + ToC + Summary
"""
import json
import re
from typing import List, Tuple
from pydantic import BaseModel, field_validator

from llm_clients.gemini_client import GeminiClient, get_gemini_client
from scraper.pdf_parser import ChapterRaw
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class SubconceptSchema(BaseModel):
    """Subconcept with page mapping and key terms."""
    id: str
    title: str
    order_index: int
    page_start: int
    page_end: int
    key_terms: List[str]

    @field_validator("key_terms")
    @classmethod
    def validate_key_terms(cls, v: List) -> List:
        if len(v) < 2:
            raise ValueError(f"Expected at least 2 key terms, got {len(v)}")
        return v


class ConceptSchema(BaseModel):
    """Concept with nested subconcepts."""
    id: str
    title: str
    description: str  # Brief description for RAG context
    order_index: int
    subconcepts: List[SubconceptSchema]

    @field_validator("subconcepts")
    @classmethod
    def validate_subconcept_count(cls, v: List) -> List:
        if len(v) < 1:
            raise ValueError(f"Expected at least 1 subconcept, got {len(v)}")
        if len(v) > 8:
            raise ValueError(f"Expected at most 8 subconcepts, got {len(v)}")
        return v

    @field_validator("order_index")
    @classmethod
    def validate_order_index(cls, v: int) -> int:
        if v < 1:
            raise ValueError(f"order_index must be >= 1, got {v}")
        return v


class ConceptTree(BaseModel):
    """Complete concept tree for a chapter."""
    chapter_id: str
    chapter_title: str
    concepts: List[ConceptSchema]


class SectionHeader(BaseModel):
    """Extracted section header with page number."""
    title: str
    page_number: int
    level: int  # 1 = main section (1.1), 2 = subsection (1.1.1), 3 = minor heading


def extract_section_headers(chapter_raw: ChapterRaw) -> List[SectionHeader]:
    """
    Extract section headers from full chapter text with page numbers.

    NCERT textbooks follow consistent header patterns:
    - Main sections: "1.1 Agricultural Practices", "1.2 Preparation of Soil"
    - Subsections: Sometimes numbered like "1.1.1", "1.1.2"
    - Activity headers: "Activity 1.1", "Experiment 1.2"
    - Box items: "What you have learned", "Exercises"

    Args:
        chapter_raw: Full chapter content with pages

    Returns:
        List of SectionHeader objects sorted by page number
    """
    headers: List[SectionHeader] = []

    # Patterns for NCERT section headers
    main_section_pattern = re.compile(
        r'^(\d+)\.(\d+)\s+([A-Z][^\n]{0,60})$',  # 1.1 Title
        re.MULTILINE | re.IGNORECASE
    )
    subsection_pattern = re.compile(
        r'^(\d+)\.(\d+)\.(\d+)\s+([A-Z][^\n]{0,60})$',  # 1.1.1 Title
        re.MULTILINE | re.IGNORECASE
    )
    activity_pattern = re.compile(
        r'^(Activity|Experiment|Exercise)\s*(\d+\.?\d*)[:\s]+([^\n]{0,60})',
        re.MULTILINE | re.IGNORECASE
    )
    box_pattern = re.compile(
        r'^(What you have learned|Summary|Exercises|Let\'s learn|Key concepts)[:\s]*',
        re.MULTILINE | re.IGNORECASE
    )

    # Iterate through pages and extract headers
    for page in chapter_raw.pages:
        page_text = page.text
        page_num = page.page_number

        # Find main sections (level 1)
        for match in main_section_pattern.finditer(page_text):
            headers.append(SectionHeader(
                title=f"{match.group(1)}.{match.group(2)} {match.group(3).strip()}",
                page_number=page_num,
                level=1
            ))

        # Find subsections (level 2)
        for match in subsection_pattern.finditer(page_text):
            headers.append(SectionHeader(
                title=f"{match.group(1)}.{match.group(2)}.{match.group(3)} {match.group(4).strip()}",
                page_number=page_num,
                level=2
            ))

        # Find activities/experiments
        for match in activity_pattern.finditer(page_text):
            headers.append(SectionHeader(
                title=f"{match.group(1)} {match.group(2)}: {match.group(3).strip()}",
                page_number=page_num,
                level=2
            ))

        # Find box items (Summary, Exercises, etc.)
        for match in box_pattern.finditer(page_text):
            headers.append(SectionHeader(
                title=match.group(1).strip(),
                page_number=page_num,
                level=1
            ))

        # Also detect ALL-CAPS lines that look like headers (2-8 words, no ending punctuation)
        lines = page_text.split('\n')
        for line in lines:
            line = line.strip()
            if (line.isupper() and
                3 <= len(line.split()) <= 10 and
                not line.endswith(('.', '?', '!', ':')) and
                len(line) > 5 and len(line) < 60):
                # Check if not already captured
                existing_titles = [h.title.upper() for h in headers]
                if line not in existing_titles:
                    headers.append(SectionHeader(
                        title=line,
                        page_number=page_num,
                        level=3
                    ))

    # Sort by page number, then by level (main sections first)
    headers.sort(key=lambda h: (h.page_number, h.level, h.title))

    logger.info(f"Extracted {len(headers)} section headers from {chapter_raw.chapter_id}")
    return headers


def extract_summary_and_exercises(chapter_raw: ChapterRaw) -> Tuple[str, str]:
    """
    Extract summary and exercise sections from end of chapter.

    Args:
        chapter_raw: Full chapter content

    Returns:
        (summary_text, exercises_text)
    """
    full_text = chapter_raw.full_text

    # Find summary section
    summary_patterns = [
        r"(?:WHAT YOU HAVE LEARNED|SUMMARY|KEY CONCEPTS)[\s:]*\n(.*?)(?:EXERCISES|EVALUATION|$)",
        r"(?:Summary|What you learned)[\s:]*\n(.*?)(?:Exercises|Evaluation|$)",
    ]

    summary_text = ""
    for pattern in summary_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE | re.DOTALL)
        if match:
            summary_text = match.group(1).strip()
            break

    # Find exercises section
    exercise_patterns = [
        r"(?:EXERCISES|EVALUATION|QUESTIONS)[\s:]*\n(.*?)(?:$|ANSWERS|HINTS)",
        r"(?:Exercises|Questions)[\s:]*\n(.*?)(?:$|Answers)",
    ]

    exercises_text = ""
    for pattern in exercise_patterns:
        match = re.search(pattern, full_text, re.IGNORECASE | re.DOTALL)
        if match:
            exercises_text = match.group(1).strip()[:3000]  # Limit length
            break

    # If patterns fail, use last 2 pages
    if not exercises_text and chapter_raw.pages:
        last_pages = chapter_raw.pages[-2:]
        exercises_text = "\n\n".join(p.text for p in last_pages)[:3000]

    return summary_text, exercises_text


# JSON schema for Gemini output validation
CONCEPT_TREE_SCHEMA = {
    "type": "object",
    "properties": {
        "chapter_title": {
            "type": "string",
            "description": "Exact chapter title from the NCERT textbook (copy from ToC)"
        },
        "concepts": {
            "type": "array",
            "description": "List of 3-8 major concepts (main topics) in the chapter",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "Short ID like 'c1', 'c2', 'c3'"},
                    "title": {"type": "string", "description": "Concept title (use NCERT wording from headers)"},
                    "description": {"type": "string", "description": "1-sentence concept description (what students will learn)"},
                    "order_index": {"type": "integer", "description": "Sequential order in chapter (1, 2, 3... no gaps)"},
                    "subconcepts": {
                        "type": "array",
                        "description": "1-8 subconcepts per concept (specific, self-contained, testable topics)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id": {"type": "string", "description": "Short ID like 'sc1', 'sc2', 'sc3'"},
                                "title": {"type": "string", "description": "Subconcept title (specific topic, not generic)"},
                                "order_index": {"type": "integer", "description": "Sequential order within concept (1, 2, 3... no gaps)"},
                                "page_start": {"type": "integer", "description": "Starting page number — MUST match a section header page"},
                                "page_end": {"type": "integer", "description": "Ending page number — MUST be >= page_start"},
                                "key_terms": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "2-5 key vocabulary terms (from headers, summary, or exercises)"
                                }
                            },
                            "required": ["id", "title", "order_index", "page_start", "page_end", "key_terms"]
                        }
                    }
                },
                "required": ["id", "title", "description", "order_index", "subconcepts"]
            }
        }
    },
    "required": ["chapter_title", "concepts"]
}

STRUCTURER_SYSTEM_PROMPT = """You are an expert NCERT curriculum analyst and CBSE assessment designer.

Your task is to analyze an NCERT textbook chapter and produce a structured concept tree.

## THINK STEP-BY-STEP BEFORE OUTPUTTING JSON:
1. First, review all section headers and identify the main topics (concepts)
2. For each concept, identify specific subconcepts that map to actual headers
3. Assign page numbers from the matching headers
4. Extract 2-5 key terms per subconcept from headers/summary/exercises
5. Write a 1-sentence description for each concept
6. Finally, output ONLY the valid JSON — no markdown, no explanations

## SUBCONCEPT QUALITY CRITERIA:
- **Specific** — "Photosynthesis definition" not "Introduction"
- **Self-contained** — Can be taught/assessed independently
- **Testable** — Can generate MCQs, short answers, long answers from it
- **Grounded** — Must map to actual section headers with page numbers

## PAGE MAPPING RULES:
1. Find the section header that matches your subconcept title
2. Use that header's page number as page_start
3. page_end = page where next subconcept's content begins (or same page if short)
4. NEVER hallucinate page numbers — only use pages from provided headers
5. If subconcept spans non-consecutive pages, use the main discussion page

## KEY TERMS SELECTION:
- Extract from section headers, summary, and exercise questions
- Include technical vocabulary specific to the subconcept
- 2-5 terms per subconcept (not generic words like "important", "process")

## ORDER INDEX RULES:
- Concepts: Sequential (1, 2, 3...) following chapter order
- Subconcepts: Sequential within each concept (1, 2, 3...)
- NO gaps in numbering

## OUTPUT FORMAT:
- Return ONLY valid JSON — no markdown fences, no explanations, no ```json blocks
- Chapter title must match ToC exactly
- IDs: Use format 'c1', 'c2' for concepts; 'sc1', 'sc2' for subconcepts"""


async def structure_chapter(chapter_raw: ChapterRaw) -> ConceptTree:
    """
    Analyze chapter content using TWO-PASS approach and produce structured ConceptTree.

    PASS 1: Extract section headers from full chapter with page numbers
    PASS 2: Build grounded concept tree using headers + ToC + Summary + Exercises

    No RAG needed — we use extracted structure directly.
    Retries up to 3 times with error feedback.

    Args:
        chapter_raw: Extracted chapter content with full text and pages

    Returns:
        ConceptTree with concepts and subconcepts grounded in actual content
    """
    gemini = get_gemini_client()

    # PASS 1: Extract section headers from full chapter
    section_headers = extract_section_headers(chapter_raw)

    # Prioritize headers: level-1 first, then level-2 (skip level-3 for brevity)
    priority_headers = [h for h in section_headers if h.level <= 2]

    # Format headers for prompt (limit to 60 to stay within token limits)
    headers_text = "\n".join(
        f"  - {h.title} (page {h.page_number})"
        for h in priority_headers[:60]
    )
    if len(priority_headers) > 60:
        headers_text += f"\n  ... and {len(priority_headers) - 60} more headers"

    # Add note if we filtered out level-3 headers
    level_3_count = sum(1 for h in section_headers if h.level == 3)
    if level_3_count > 0:
        headers_text += f"\n\n(Note: {level_3_count} minor headings omitted for brevity)"

    # Extract summary and exercises
    summary_text, exercises_text = extract_summary_and_exercises(chapter_raw)

    # PASS 2: Build prompt with all grounded information
    user_prompt = f"""Analyze this NCERT chapter and produce the concept tree JSON.

===========================================
TABLE OF CONTENTS (first 3 pages):
===========================================
{chapter_raw.toc_text[:2000] if len(chapter_raw.toc_text) > 2000 else chapter_raw.toc_text}

===========================================
SECTION HEADERS (extracted from full chapter with page numbers):
===========================================
{headers_text}

===========================================
CHAPTER SUMMARY:
===========================================
{summary_text[:1500] if summary_text else "Not found in chapter"}

===========================================
EXERCISE QUESTIONS (shows important concepts):
===========================================
{exercises_text[:1500] if exercises_text else "Not found in chapter"}

===========================================
CHAPTER METADATA:
===========================================
Chapter ID: {chapter_raw.chapter_id}
Total Pages: {chapter_raw.page_count}

===========================================
EXAMPLE OUTPUT FORMAT (for reference — use YOUR actual content):
===========================================
{{
  "chapter_title": "Crop Production and Management",
  "concepts": [
    {{
      "id": "c1",
      "title": "Agricultural Practices",
      "description": "Introduction to farming methods and crop production techniques",
      "order_index": 1,
      "subconcepts": [
        {{
          "id": "sc1",
          "title": "Soil Preparation and Tilling",
          "order_index": 1,
          "page_start": 7,
          "page_end": 9,
          "key_terms": ["tilling", "ploughing", "levelling"]
        }},
        {{
          "id": "sc2",
          "title": "Sowing Techniques",
          "order_index": 2,
          "page_start": 10,
          "page_end": 12,
          "key_terms": ["seed drill", "transplantation", "germination"]
        }}
      ]
    }},
    {{
      "id": "c2",
      "title": "Crop Protection",
      "description": "Methods to protect crops from pests, diseases, and weeds",
      "order_index": 2,
      "subconcepts": [
        {{
          "id": "sc3",
          "title": "Weed Control Methods",
          "order_index": 1,
          "page_start": 15,
          "page_end": 17,
          "key_terms": ["weedicides", "manual weeding", "biological control"]
        }}
      ]
    }}
  ]
}}

===========================================
INSTRUCTIONS:
1. Match each subconcept to a section header — use that page number
2. Subconcepts must be SPECIFIC (not "Introduction", "Overview", "Basics")
3. Key terms from headers/summary/exercises only — no generic words
4. Order indices must be sequential (1, 2, 3...) with no gaps
5. Each concept needs a 1-sentence description
6. Return ONLY the JSON — no markdown, no explanations, no ```json blocks

Produce the JSON concept tree now following this schema:
{json.dumps(CONCEPT_TREE_SCHEMA, indent=2)}"""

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

            response_text, input_tokens, output_tokens = await gemini.generate(
                system_prompt=STRUCTURER_SYSTEM_PROMPT,
                user_prompt=user_prompt_with_feedback,
                expect_json=True,
                max_tokens=4096,
                temperature=0.1,  # Low temperature for consistent structured output
            )

            data = json.loads(response_text)
            data["chapter_id"] = chapter_raw.chapter_id

            # Ensure chapter_title key exists
            if "chapter_title" not in data:
                data["chapter_title"] = f"Chapter {chapter_raw.chapter_id}"

            tree = ConceptTree(**data)

            # Log summary
            total_subconcepts = sum(len(c.subconcepts) for c in tree.concepts)
            logger.info(
                f"Structured {len(tree.concepts)} concepts ({total_subconcepts} subconcepts) "
                f"for {chapter_raw.chapter_id} ({input_tokens + output_tokens} tokens)"
            )
            return tree

        except Exception as e:
            last_error = str(e)
            logger.warning(f"Structuring attempt {attempt + 1} failed: {e}")

    raise RuntimeError(
        f"Failed to structure chapter {chapter_raw.chapter_id} after 3 attempts. "
        f"Last error: {last_error}"
    )
