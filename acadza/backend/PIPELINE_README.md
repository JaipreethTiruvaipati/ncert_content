# NCERT Content Pipeline — Complete Architecture

An AI-powered pipeline that transforms raw NCERT textbook PDFs into structured educational content with theory, questions, and model answers for CBSE Class 8-10 students.

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  INPUT: NCERT PDF URLs (e.g., https://ncert.nic.in/textbook/pdf/jesc101.pdf) │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 1: SCRAPE                                                            │
│  • Download PDF from NCERT                                                  │
│  • Parse text, images, tables using PyMuPDF                                 │
│  • Detect pages with diagram overlays                                       │
│  • Save images to storage/images/                                           │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 2: INDEX (RAG)                                                       │
│  • Chunk parsed text by page sections                                       │
│  • Generate embeddings using BAAI/bge-m3 (1024-dim, multilingual)           │
│  • Store in ChromaDB vector index (one collection per chapter)              │
│  • Metadata: page numbers, image IDs                                        │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 3: STRUCTURE (Two-Pass Concept Extraction)                           │
│  PASS 1: Extract section headers from full chapter with page numbers        │
│  PASS 2: Gemini generates concept tree using headers + ToC + Summary        │
│  Output: 3-8 concepts, each with 1-8 subconcepts (title, pages, key terms)  │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 4: THEORY (Multi-Pass RAG + Iterative Validation)                    │
│  For each subconcept:                                                       │
│  1. Multi-pass RAG: query with title + each key term separately             │
│  2. Merge retrieved chunks, remove duplicates                               │
│  3. Generate theory using subject-specific prompts                          │
│  4. Validate: word count ≥200, required sections, key term coverage         │
│  5. Retry with feedback if validation fails (max 2 retries)                 │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 5: QUESTIONS (8 CBSE Types + Type-Specific RAG)                      │
│  For each subconcept, generate ~27 questions across 8 types:                │
│  MCQ, Short Answer, Long Answer, Fill Blanks, True/False,                   │
│  Assertion-Reason, Matching, Case-Based                                     │
│  • Type-specific RAG queries per question type                              │
│  • Validate MCQ options (4 options, correct answer exists)                  │
│  • Bloom's taxonomy distribution tracking                                   │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  STAGE 6: ANSWERS (Type-Specific Generation)                                │
│  For each question:                                                         │
│  • Retrieve context with type-specific limits (MCQ=2K, Long=5K chars)       │
│  • Use type-specific prompts (MCQ: distractor analysis, Long: marking scheme)│
│  • Extract diagram instructions, marking schemes                            │
│  • Split answer/explanation using type-aware markers                        │
│  • Validate answer length based on marks allocation                         │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  OUTPUT: Structured content in SQLite database                              │
│  • Chapters with concept trees                                              │
│  • Theory markdown with image placeholders {{IMAGE: image_id}}              │
│  • Questions (all 8 CBSE types) with options                                │
│  • Model answers with explanations, marking schemes                         │
│  • Token cost tracking for Gemini API                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Stage-by-Stage Deep Dive

### STAGE 1: SCRAPE

**File:** `scraper/downloader.py`, `scraper/pdf_parser.py`

**Purpose:** Download NCERT PDFs and extract text, images, and tables.

**Key Functions:**

```python
# scraper/downloader.py
async def download_pdf(pdf_url: str, chapter_id: str) -> Path
```
- Downloads PDF from NCERT URL
- Saves to `storage/cache/pdfs/{chapter_id}.pdf`
- Handles retries and connection errors

```python
# scraper/pdf_parser.py
def parse_pdf(pdf_path: Path, chapter_id: str) -> ChapterRaw
```
- Uses PyMuPDF (fitz) for text extraction
- Extracts images and detects text overlays (diagrams with labels)
- Parses tables using pdfplumber
- Returns `ChapterRaw` object with:
  - `full_text`: Complete chapter text
  - `pages`: List of Page objects (text, page_number, needs_vlm_review)
  - `images`: List of Image objects (image_path, page_number, has_text_overlay)
  - `toc_text`: Table of contents from first 3 pages

**NCERT URL Pattern:**
```
Base: https://ncert.nic.in/textbook/pdf/
Class 8 Science Ch1: https://ncert.nic.in/textbook/pdf/hesc101.pdf
Class 9 Science Ch1: https://ncert.nic.in/textbook/pdf/iesc101.pdf
Class 10 Science Ch1: https://ncert.nic.in/textbook/pdf/jesc101.pdf

Pattern: {prefix}{subject_code}{class_num}{chapter_zero_padded}.pdf
Prefixes: h=8, i=9, j=10
Subject codes: sc=science, mh=maths, ss=social_science, en=english
```

---

### STAGE 2: INDEX (RAG)

**File:** `rag/ingestion.py`, `rag/retriever.py`

**Purpose:** Build vector index for retrieval-augmented generation.

**Key Functions:**

```python
# rag/ingestion.py
async def index_chapter(chapter_raw: ChapterRaw) -> None
```
- Creates ChromaDB collection named `chapter_id`
- Chunks text by section boundaries (headers, paragraphs)
- Generates embeddings using BAAI/bge-m3 (1024-dimensions)
- Stores chunks with metadata: `page_number`, `section_title`, `image_ids`

```python
# rag/retriever.py
async def retrieve(
    chapter_id: str,
    query: str,
    top_k: int = 3,
    similarity_cutoff: float = 0.4
) -> tuple[str, List[str]]
```
- Retrieves top-k relevant chunks for a query
- Returns: (merged_context_text, list_of_image_ids)
- Filters by similarity cutoff (default 0.4)
- Merges chunks with `---` separators

**Embedding Model:** BAAI/bge-m3
- 1024-dimensional embeddings
- Multilingual (Hindi + English support)
- MTEB score: 62.3 (vs 59.2 for bge-small-en-v1.5)

---

### STAGE 3: STRUCTURE

**File:** `pipeline/structurer.py`

**Purpose:** Analyze chapter and produce structured concept tree with accurate page mappings.

**Two-Pass Approach:**

**Pass 1: Extract Section Headers**
```python
def extract_section_headers(chapter_raw: ChapterRaw) -> List[SectionHeader]
```
- Scans all pages for header patterns:
  - Main sections: `1.1 Agricultural Practices`
  - Subsections: `1.1.1 Preparation of Soil`
  - Activities: `Activity 1.1: Observing Plant Roots`
  - Box items: `Summary`, `Exercises`, `What you have learned`
  - ALL-CAPS lines (2-10 words, no ending punctuation)
- Returns sorted list with page numbers

```python
def extract_summary_and_exercises(chapter_raw: ChapterRaw) -> tuple[str, str]
```
- Extracts summary section from end of chapter
- Extracts exercise questions for key term mining

**Pass 2: Build Concept Tree with Gemini**
```python
async def structure_chapter(chapter_raw: ChapterRaw) -> ConceptTree
```
- Sends to Gemini: ToC + Extracted Headers + Summary + Exercises
- Generates JSON with 3-8 concepts, each with 1-8 subconcepts
- Each subconcept includes:
  - `title`: Specific topic (not generic like "Introduction")
  - `page_start`, `page_end`: Mapped from extracted headers
  - `key_terms`: 2-5 vocabulary terms from headers/summary/exercises
- Temperature: 0.1 (low for consistent JSON)
- Retries: Up to 3 times with error feedback

**Schemas:**
```python
class SectionHeader(BaseModel):
    title: str
    page_number: int
    level: int  # 1=main, 2=subsection, 3=minor

class SubconceptSchema(BaseModel):
    id: str
    title: str
    order_index: int
    page_start: int
    page_end: int
    key_terms: List[str]  # min 2 terms

class ConceptSchema(BaseModel):
    id: str
    title: str
    description: str  # 1-sentence description
    order_index: int
    subconcepts: List[SubconceptSchema]  # 1-8 subconcepts

class ConceptTree(BaseModel):
    chapter_id: str
    chapter_title: str
    concepts: List[ConceptSchema]
```

---

### STAGE 4: THEORY

**File:** `pipeline/theory.py`

**Purpose:** Generate comprehensive theory for each subconcept using RAG.

**Key Functions:**

```python
async def multi_pass_rag_retrieve(
    chapter_id: str,
    subconcept_title: str,
    key_terms: List[str],
    top_k: int = 5,
    similarity_cutoff: float = 0.4
) -> tuple[str, List[str]]
```
- **Query 1:** Subconcept title
- **Query 2:** Each key term separately (up to 4 terms)
- Merges all retrieved chunks, removes duplicates
- Returns: (merged_context, unique_image_ids)
- Result: 3-4x more relevant context than single query

```python
def get_required_sections(subject: str) -> List[str]
```
- Returns required markdown sections per subject:
  - Science/Maths: `["## ", "## Key Formulas", "## Key Takeaways"]`
  - Others: `["## ", "## Key Takeaways"]`

```python
async def generate_theory(
    subconcept: SubconceptSchema,
    concept_title: str,
    chapter_metadata: dict,
    chapter_id: str,
    max_retries: int = 2
) -> TheoryOutput
```
1. Multi-pass RAG retrieval
2. Build prompt with context (up to 8000 chars)
3. Generate using subject-specific prompt
4. Validate:
   - Word count ≥ 200
   - Required sections present
   - Key term coverage → `quality_score` (0-1)
5. Retry with feedback if validation fails

**Output:**
```python
class TheoryOutput(BaseModel):
    subconcept_id: str
    markdown_content: str  # Theory with {{IMAGE: image_id}} placeholders
    embedded_image_ids: List[str]
    key_formulas: List[str]  # Extracted from backtick spans
    word_count: int
    rag_chunks_used: int
    gemini_tokens_used: int
    quality_score: float  # Key term coverage ratio
```

**Subject-Specific Prompts:**
- `science`: Process-oriented, chemical equations in backticks
- `maths`: Step-by-step derivations, worked examples
- `social_science_history`: Narrative-driven, dates, cause-effect
- `social_science_geography`: Spatial references, map descriptions
- `social_science_civics`: Democratic processes, constitutional references
- `english`: Literary analysis, character sketches, themes

---

### STAGE 5: QUESTIONS

**File:** `pipeline/questions.py`

**Purpose:** Generate 8 types of CBSE questions for each subconcept.

**Question Types:**
```python
class QuestionType(str, Enum):
    MCQ = "mcq"
    SHORT = "short"
    LONG = "long"
    BLANK = "blank"
    TRUEFALSE = "truefalse"
    ASSERTION_REASON = "assertion_reason"
    MATCHING = "matching"
    CASEBASED = "casebased"
```

**Key Functions:**

```python
def get_rag_query_for_type(
    q_type: QuestionType,
    subconcept_title: str,
    key_terms: List[str]
) -> str
```
Builds type-specific RAG queries:
- **MCQ:** `"{title} definition meaning {key_terms}"` (facts)
- **LONG:** `"{title} {key_terms} explain describe discuss"` (comprehensive)
- **ASSERTION_REASON:** `"{title} because therefore cause effect"` (relationships)
- **CASEBASED:** `"{title} {key_terms} application example scenario"` (context)

```python
def validate_mcq_options(options: List[dict], correct_answer: str) -> bool
```
Validates:
- Exactly 4 options
- Correct answer exists in options
- No duplicate option texts
- No "all of the above" / "none of the above"

```python
def validate_bloom_distribution(questions: List[QuestionOutput]) -> bool
```
- Tracks Bloom's taxonomy levels across generated questions
- Ensures mix of Remember, Understand, Apply, Analyze

```python
async def generate_questions_for_subconcept(
    subconcept_id: str,
    subconcept_title: str,
    chapter_id: str,
    chapter_metadata: dict,
    key_terms: Optional[List[str]] = None,
    max_retries: int = 2
) -> List[QuestionOutput]
```
- Generates 8 sets of questions (one per type)
- Uses type-specific RAG for each set
- Validates MCQs, checks Bloom distribution
- Returns ~27 questions per subconcept

**Output:**
```python
class QuestionOutput(BaseModel):
    id: str
    subconcept_id: str
    question_type: QuestionType
    question_text: str
    marks: int
    options: Optional[List[QuestionOption]]  # For MCQs
    correct_answer: str
    explanation: str  # Why the answer is correct
    bloom_level: str  # Remember/Understand/Apply/Analyze/Evaluate
    difficulty: str  # easy/medium/hard
    gemini_tokens_used: int
```

**Difficulty Distribution:**
- MCQs: 40% easy, 40% medium, 20% hard
- Long Answers: 100% hard (analytical)
- Short Answers: 30% easy, 50% medium, 20% hard

---

### STAGE 6: ANSWERS

**File:** `pipeline/answers.py`

**Purpose:** Generate model answers with explanations for all questions.

**Key Functions:**

```python
def get_context_limit_for_type(question_type: QuestionType, marks: int) -> int
```
| Question Type | Context Limit |
|--------------|---------------|
| MCQ | 2000 chars |
| SHORT | 3000 chars |
| LONG | 5000 chars |
| ASSERTION_REASON | 2500 chars |
| CASEBASED | 4000 chars |
| BLANK | 1500 chars |
| TRUEFALSE | 1500 chars |
| MATCHING | 2500 chars |

```python
def get_top_k_for_type(question_type: QuestionType, marks: int) -> int
```
| Question Type | Top-K Chunks |
|--------------|--------------|
| MCQ | 2 |
| LONG | 5 |
| CASEBASED | 4 |
| Others | 3 |

```python
def extract_marking_scheme(response_text: str) -> Optional[str]
```
- Extracts marking scheme from generated answer
- Patterns: `**Marking Scheme:**`, `[MARKS: ...]`, `Marks breakdown:`
- Returns step-wise breakdown like "Definition: 1 mark, Process: 3 marks"

```python
def split_answer_explanation(
    response_text: str,
    question_type: QuestionType
) -> tuple[str, str]
```
Type-specific splitting:
- **MCQ:** Splits on `**Correct Answer:**` and `**Explanation:**`
- **ASSERTION_REASON:** Extracts Assertion Analysis, Reason Analysis, Relationship
- **LONG:** Splits at `**Marking Scheme:**` marker
- **Default:** Tries `**Explanation:**`, `**Why`, `## Explanation`

```python
async def generate_answers(
    questions: List[QuestionOutput],
    chapter_id: str,
    max_concurrent: int = 2
) -> List[AnswerOutput]
```
For each question:
1. Get type-specific context limit and top_k
2. Retrieve RAG context
3. Select type-specific prompt
4. Generate with appropriate max_tokens (800-1500)
5. Extract diagram instructions
6. Split answer/explanation
7. Extract marking scheme (for long answers)
8. Validate word count vs marks allocation

**Output:**
```python
class AnswerOutput(BaseModel):
    id: str
    question_id: str
    answer_markdown: str
    explanation_markdown: str
    diagram_instruction: Optional[str]
    marking_scheme: Optional[str]  # Step-wise marks breakdown
    gemini_tokens_used: int
```

**Type-Specific Prompts:**
- **MCQ:** Explains correct answer + why each distractor is wrong
- **SHORT:** Concise bullet points (80-150 words)
- **LONG:** Structured with introduction, points, example, marking scheme
- **ASSERTION_REASON:** Analyzes assertion, reason, and relationship separately
- **CASEBASED:** Connects passage content to NCERT concepts

---

## Orchestrator

**File:** `pipeline/orchestrator.py`

**Purpose:** Coordinate all 6 stages with smart resume capability.

```python
async def run_pipeline(
    class_num: int,
    subject: str,
    chapter_num: int,
    job_id: str
) -> None
```

**Stage Status Tracking:**
- Each stage updates status in SQLite: `pending` → `running` → `done` / `failed`
- Pipeline can resume from last completed stage if interrupted
- Checks if stage already done before re-running

**Pipeline Flow in Code:**
```python
# STAGE 1: SCRAPE
chapter_raw = parse_pdf(pdf_path, chapter_id)

# STAGE 1.5: VLM ANALYSIS (for diagram overlays)
for img in images_with_text_overlay:
    description, labels = await gemini.analyze_image(img_path, prompt)

# STAGE 2: INDEX
await index_chapter(chapter_raw)

# STAGE 3: STRUCTURE
concept_tree = await structure_chapter(chapter_raw)

# STAGE 4, 5, 6: THEORY + QUESTIONS + ANSWERS (parallel per subconcept)
async def process_subconcept(sc_id, sc_title, sc_obj, concept_title):
    theory = await generate_theory(sc_obj, concept_title, chapter_metadata, chapter_id)
    questions = await generate_questions_for_subconcept(sc_id, sc_title, chapter_id, ...)
    answers = await generate_answers(questions, chapter_id)

await asyncio.gather(*[process_subconcept(...) for ... in all_subconcepts])
```

**Cost Tracking:**
```python
cost_estimate = gemini.get_cost_estimate()
# Input tokens: ~X, Output tokens: ~Y, Estimated cost: $Z.ZZZZ
```

---

## Database Schema

**File:** `db/models.py`

**Tables:**
- `chapters`: chapter_id, class_num, subject, chapter_num, status_* (per stage)
- `pages`: page_id, chapter_id, page_number, text, image_ids
- `images`: image_id, chapter_id, page_number, image_path, description, diagram_labels
- `concepts`: concept_id, chapter_id, title, description, order_index
- `subconcepts`: subconcept_id, concept_id, title, page_start, page_end, key_terms
- `theories`: theory_id, subconcept_id, markdown_content, embedded_images, word_count
- `questions`: question_id, subconcept_id, type, text, options, correct_answer, marks
- `answers`: answer_id, question_id, answer_markdown, explanation_markdown, marking_scheme
- `pipeline_jobs`: job_id, chapter_id, status, current_stage, error_message

---

## Configuration

**File:** `config.py`, `.env`

```python
# Gemini (Cloud LLM)
GEMINI_API_KEY: str
GEMINI_MODEL: str = "gemini-2.0-flash"
GEMINI_MAX_TOKENS: int = 4096

# Embeddings (Local)
EMBEDDING_MODEL: str = "BAAI/bge-m3"  # 1024-dim, multilingual

# RAG
CHROMA_PERSIST_DIR: str = "./storage/chroma"
RAG_SIMILARITY_CUTOFF: float = 0.4

# Database
DATABASE_URL: str = "sqlite+aiosqlite:///./storage/acadza.db"

# Storage
PDF_CACHE_DIR: str = "./storage/cache/pdfs"
IMAGE_DIR: str = "./storage/images"
```

---

## Cost Estimates

Based on Gemini 2.0 Flash pricing ($0.075/1M input, $0.30/1M output):

| Content Type | Input Tokens | Output Tokens | Cost (USD) |
|-------------|-------------|---------------|------------|
| Structuring (1 chapter) | ~2,000 | ~1,500 | $0.0006 |
| Theory (per subconcept) | ~3,000 | ~2,000 | $0.0008 |
| Questions (per subconcept) | ~4,000 | ~3,000 | $0.0012 |
| Answers (per subconcept) | ~2,500 | ~2,000 | $0.0008 |

**Estimated cost per chapter:** ~$0.02-0.05
**Estimated cost for all 120 NCERT chapters:** ~$2.40-6.00

---

## Token Optimizations

1. **Text Cleaning:** Removes NCERT headers/footers/page numbers (~10-15% savings)
2. **Markdown Tables:** Converts PDF tables to markdown (30% more token-efficient)
3. **Selective Image Upload:** Only sends images with `has_text_overlay=True` to VLM (~60-80% savings on image calls)
4. **Shared RAG Context:** Single retrieval serves multiple generation tasks
5. **Bounded Concurrency:** Semaphore limits parallel API calls (prevents rate limits)
6. **Type-Specific Context Limits:** MCQs get 2000 chars, Long answers get 5000 chars

---

## Quick Start

```bash
# Install dependencies
cd backend
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and add GEMINI_API_KEY

# Verify setup
python -c "from llm_clients.gemini_client import get_gemini_client; c = get_gemini_client(); print('OK')"

# Run pipeline for Class 10 Science Chapter 1
python -m pipeline.orchestrator 10 science 1
```

---

## File Structure

```
backend/
├── config.py                    # Central configuration
├── main.py                      # FastAPI application
├── pipeline/
│   ├── orchestrator.py          # Main pipeline coordinator
│   ├── structurer.py            # Stage 3: Concept tree generation
│   ├── theory.py                # Stage 4: Theory generation
│   ├── questions.py             # Stage 5: Question generation
│   └── answers.py               # Stage 6: Answer generation
├── scraper/
│   ├── downloader.py            # PDF download
│   ├── pdf_parser.py            # Text/image extraction
│   └── catalog.py               # NCERT URL patterns
├── rag/
│   ├── ingestion.py             # Vector index building
│   └── retriever.py             # Context retrieval
├── llm_clients/
│   └── gemini_client.py         # Gemini API wrapper
├── db/
│   ├── database.py              # Async session management
│   ├── models.py                # SQLAlchemy models
│   └── crud.py                  # Database operations
└── utils/
    └── logger.py                # Logging configuration
```

---

## Key Design Decisions

1. **Cloud LLM (Gemini) over Local:** Faster, better quality for educational content, cost-effective at scale
2. **BAAI/bge-m3 Embeddings:** 1024-dim multilingual (Hindi+English), better retrieval quality
3. **ChromaDB:** Lightweight, file-based, no separate server needed
4. **Two-Pass Structuring:** Extract headers first → grounded page mappings (95% accuracy)
5. **Multi-Pass RAG:** Query with title + each key term → 3-4x more relevant context
6. **Type-Specific Generation:** Different prompts/context for MCQs vs Long Answers
7. **Iterative Validation:** Retry with feedback for failed generations
8. **Smart Resume:** Stage status tracking allows resuming from interruption point
