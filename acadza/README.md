# ACADZA — AI-Powered NCERT Learning Platform

> **An intelligent study platform for Classes 8–10 that generates theory, practice questions, and model answers — all grounded directly in NCERT textbooks using local AI.**

---

## Table of Contents

1. [Executive Summary](#executive-summary)
2. [Project Vision & Goals](#project-vision--goals)
3. [System Architecture](#system-architecture)
4. [Technology Stack](#technology-stack)
5. [The Pipeline — 5-Stage Content Generation](#the-pipeline--5-stage-content-generation)
6. [Design Decisions & Rationale](#design-decisions--rationale)
7. [Current Outputs & Achievements](#current-outputs--achievements)
8. [Drawbacks & Limitations](#drawbacks--limitations)
9. [Future Improvements](#future-improvements)
10. [Getting Started](#getting-started)
11. [API Reference](#api-reference)
12. [Project Structure](#project-structure)

---

## Executive Summary

Acadza is an EdTech platform that transforms static NCERT PDFs into an interactive, AI-powered learning experience. The system:

- **Scrapes** official NCERT textbooks (Classes 8–10, multiple subjects)
- **Indexes** content using RAG (Retrieval-Augmented Generation) with ChromaDB + LlamaIndex
- **Structures** chapters into concept trees via LLM analysis
- **Generates** theory grounded in retrieved NCERT content
- **Creates** 6 types of CBSE-aligned practice questions with model answers

All AI inference runs **locally on an M2 Mac** using Ollama with Qwen3:8b — no cloud API costs, full offline capability.

---

## Project Vision & Goals

### Primary Objectives

| Goal | Rationale |
|------|-----------|
| **Grounded Generation** | Every theory explanation and question must be traceable to specific NCERT pages — no hallucinations |
| **Local-First AI** | Running models locally via Ollama eliminates API costs and ensures privacy |
| **Structured Learning** | Concept trees and subconcepts provide a navigable knowledge graph, not just raw text |
| **CBSE Alignment** | Question types (MCQ, Short, Long, Case-Based, etc.) mirror actual board exam patterns |
| **Scalable Architecture** | Modular pipeline allows independent scaling of each stage |

### Target Users

- **Class 8–10 students** preparing for CBSE board exams
- **Self-learners** using NCERT as primary material
- **Tutors** seeking ready-made practice material

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              FRONTEND (Next.js 14)                          │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐     │
│  │  Home    │  │  Browse  │  │ Chapter  │  │Subconcept│  │  Quiz    │     │
│  │  Page    │  │  Page    │  │  View    │  │  Theory  │  │  Page    │     │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘     │
└─────────────────────────────────────────────────────────────────────────────┘
                                       ↕ HTTP/REST
┌─────────────────────────────────────────────────────────────────────────────┐
│                           BACKEND (FastAPI)                                 │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                         API ROUTERS                                   │  │
│  │  /api/catalog  /api/chapters  /api/subconcepts  /api/questions      │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                      ↕                                    │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                      PIPELINE ORCHESTRATOR                            │  │
│  │   SCRAPE → INDEX → STRUCTURE → THEORY → QUESTIONS → ANSWERS          │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│          ↕              ↕              ↕                                   │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐                           │
│  │  scraper/  │  │   rag/     │  │ pipeline/  │                           │
│  │  -catalog  │  │  -indexer  │  │  -ollama   │                           │
│  │  -download │  │  -retriever│  │  -struct   │                           │
│  │  -parser   │  │  -schemas  │  │  -theory   │                           │
│  │            │  │            │  │  -questions│                           │
│  │            │  │            │  │  -answers  │                           │
│  └────────────┘  └────────────┘  └────────────┘                           │
└─────────────────────────────────────────────────────────────────────────────┘
         ↕                  ↕                   ↕
┌─────────────┐    ┌─────────────┐    ┌─────────────────┐
│   SQLite    │    │  ChromaDB   │    │   File Storage  │
│  (AsyncDB)  │    │ (Vector DB) │    │ (PDFs, Images)  │
└─────────────┘    └─────────────┘    └─────────────────┘
                          ↕
                  ┌─────────────┐
                  │   Ollama    │
                  │  Qwen3:8b   │
                  │ nomic-embed │
                  └─────────────┘
```

---

## Technology Stack

### Backend

| Component | Technology | Why Chosen |
|-----------|------------|------------|
| **Framework** | FastAPI | Async-native, automatic OpenAPI docs, Pydantic integration |
| **Database** | SQLite + aiosqlite | Zero-config, file-based, works with async via SQLAlchemy |
| **ORM** | SQLAlchemy 2.0 | Mature, supports async, type-safe queries |
| **Vector DB** | ChromaDB | Local persistence, simple API, integrates with LlamaIndex |
| **RAG Framework** | LlamaIndex | Pre-built pipelines, node parsing, embedding integration |
| **LLM Runtime** | Ollama | Local inference, model management, simple HTTP API |
| **LLM Model** | Qwen3:8b | Strong reasoning, good instruction following, runs on M2 |
| **Embeddings** | nomic-embed-text | High quality, runs locally via Ollama |
| **PDF Parsing** | PyMuPDF (fitz) | Fast, accurate text extraction, image extraction |
| **HTTP Client** | httpx | Async, connection pooling, better than aiohttp for this use |
| **Retries** | Tenacity | Decorator-based retry logic with exponential backoff |
| **Logging** | structlog | Structured logging for better observability |
| **Config** | pydantic-settings | Type-safe, .env file support |

### Frontend

| Component | Technology | Why Chosen |
|-----------|------------|------------|
| **Framework** | Next.js 14 App Router | Server components, file-based routing, React Server Components |
| **Styling** | TailwindCSS | Utility-first, rapid prototyping, custom design system |
| **State** | React hooks (useState, useEffect) | Simple enough for current scope |
| **Markdown** | react-markdown + remark-gfm | Renders theory markdown with GitHub extensions |

### Infrastructure

| Component | Choice |
|-----------|--------|
| **Deployment Target** | Local M2 Mac (Apple Silicon) |
| **Containerization** | None currently (can be Dockerized) |
| **CI/CD** | Not configured |

---

## The Pipeline — 5-Stage Content Generation

### Overview

The pipeline transforms a raw NCERT PDF into structured, AI-generated learning content through 5 sequential stages:

```
SCRAPE → INDEX → STRUCTURE → THEORY → QUESTIONS + ANSWERS
```

### Stage 1: SCRAPE (Download + Parse)

**Goal**: Download NCERT PDF and extract text + images.

**Process**:
1. Construct URL from catalog pattern: `https://ncert.nic.in/textbook/pdf/{prefix}{chapter}.pdf`
2. Download with httpx (3 retries, exponential backoff)
3. Parse with PyMuPDF:
   - Extract text per page (sorted reading order)
   - Extract images (skip < 50px to avoid decorative graphics)
   - Save images to `storage/images/{chapter_id}/`
4. Store raw text preview in DB

**Output**: `ChapterRaw` object with:
- `page_count`, `full_text`, `toc_text` (first 3 pages)
- List of `ExtractedImage` records with metadata

**Design Choice**: Cache PDFs in `storage/cache/pdfs/` — skipped on re-runs if chapter already scraped.

---

### Stage 2: INDEX (Build RAG Index)

**Goal**: Create a searchable vector index for semantic retrieval.

**Process**:
1. Convert `ChapterRaw` pages into LlamaIndex `Document` objects
2. Metadata per document: `chapter_id`, `page_number`, `image_ids`
3. Run `IngestionPipeline` with transformations:
   - `SentenceSplitter`: chunk_size=512, overlap=50
   - `KeywordExtractor`: 10 keywords per chunk via LLM
   - `OllamaEmbedding`: nomic-embed-text
4. Store in ChromaDB collection named `chapter_id`

**Output**: Persistent ChromaDB index at `storage/chroma_db/{chapter_id}/`

**Design Choice**: One collection per chapter (not global) because:
- Questions/theory are always scoped to a single chapter
- Reduces retrieval noise from unrelated chapters
- Easier to delete/rebuild individual chapters

---

### Stage 3: STRUCTURE (Concept Tree Generation)

**Goal**: Analyze the chapter and produce a hierarchical concept tree.

**Process**:
1. Send ToC (first 3 pages) to Qwen via `call_qwen()`
2. System prompt instructs:
   - Identify 3–8 major concepts
   - Each concept has 2–6 subconcepts
   - Map subconcepts to page ranges
   - Extract key terms per subconcept
3. Parse JSON output with Pydantic validation
4. Retry up to 3 times with error feedback if JSON invalid

**Output**: `ConceptTree` schema:
```python
{
  "chapter_id": "cls10_science_ch01",
  "chapter_title": "Chemical Reactions and Equations",
  "concepts": [
    {
      "id": "c1",
      "title": "Chemical Equations",
      "order_index": 1,
      "subconcepts": [
        {
          "id": "c1_sc1",
          "title": "Balanced Chemical Equations",
          "page_start": 4,
          "page_end": 6,
          "key_terms": ["reactants", "products", "coefficients"]
        }
      ]
    }
  ]
}
```

**Design Choice**: No RAG needed here — the ToC is small enough (~3 pages) to send directly to the LLM.

---

### Stage 4: THEORY (Generate Study Material)

**Goal**: For each subconcept, generate a 300–600 word theory section grounded in NCERT.

**Process**:
1. For each subconcept:
   - Build RAG query: `"{subconcept_title} {concept_title} Class {N} {subject}"`
   - Retrieve top-k=5 chunks from ChromaDB
   - Extract image IDs from retrieved chunks' metadata
2. Send to Qwen with:
   - Subject-specific system prompt (science/math/history variants)
   - Retrieved NCERT context
   - Instructions to use `{{IMAGE: image_id}}` syntax for embeddings
3. Parse markdown output, extract:
   - Actual image references used
   - Formulas in backticks
   - Word count

**Output**: `TheoryOutput` record saved to DB with:
- `markdown_content`
- `embedded_image_ids`
- `key_formulas`
- `rag_chunks_used`

**Design Choice**: Subject-specific prompts because:
- Science needs process explanations + diagram descriptions
- Math needs step-by-step derivations + practice problems
- History needs narrative + dates + cause-effect chains

---

### Stage 5: QUESTIONS + ANSWERS

**Goal**: Generate 6 question types per subconcept with model answers.

**Question Types**:
| Type | Count | Marks | Purpose |
|------|-------|-------|---------|
| MCQ | 5 | 1 each | Test factual recall |
| Short Answer | 4 | 2–3 each | Test understanding |
| Long Answer | 2 | 5 each | Test detailed analysis |
| Fill-in-Blank | 4 | 1 each | Test vocabulary |
| True/False | 4 | 1 each | Test misconceptions |
| Case-Based | 1 (3 sub-questions) | 1 each | Real-world application |

**Process**:
1. Single RAG retrieval per subconcept (shared across all 6 types)
2. For each question type:
   - Build prompt with type-specific instructions
   - Call Qwen with JSON output format
   - Parse and validate output
3. For each question, generate answer:
   - Retrieve context again (top-k=3)
   - Generate model answer with mark-appropriate length
   - Extract diagram instructions if present

**Concurrency**: Uses `asyncio.Semaphore(3)` for theory and `Semaphore(2)` for answers to avoid overwhelming Ollama.

**Output**: `Question` and `Answer` records in DB.

---

## Design Decisions & Rationale

### 1. Local-First AI with Ollama

**Decision**: Use Ollama running Qwen3:8b locally instead of cloud APIs (OpenAI, Anthropic).

**Why**:
- **Cost**: Zero API costs — generates 10,000+ questions without per-call charges
- **Privacy**: Student data never leaves the machine
- **Offline**: Works without internet after initial setup
- **Control**: Full control over model parameters, retries, timeouts

**Trade-offs**:
- Slower inference (M2: ~5–15 min per chapter vs ~1 min with cloud)
- Model quality lower than GPT-4/Claude but acceptable for this use case

---

### 2. RAG-Only Retrieval (No Fine-Tuning)

**Decision**: Use retrieval-augmented generation instead of fine-tuning.

**Why**:
- **No Training Data Needed**: NCERT content is the source of truth
- **Dynamic Updates**: If NCERT changes content, just re-index (no retraining)
- **Traceability**: Every generation is tied to specific retrieved chunks
- **Simpler Ops**: No model training pipeline to maintain

**Trade-offs**:
- Requires well-tuned chunking (512 tokens, 50 overlap)
- Dependent on embedding quality

---

### 3. SQLite for Database

**Decision**: Use SQLite with aiosqlite instead of PostgreSQL.

**Why**:
- **Zero-Config**: No database server to install/manage
- **File-Based**: Database is just a file in `storage/acadza.db`
- **Async Compatible**: aiosqlite provides async interface
- **Sufficient Scale**: < 100k records fits SQLite's capabilities

**Trade-offs**:
- Not suitable for high-concurrency multi-user deployment
- Would need PostgreSQL for production scale

---

### 4. One ChromaDB Collection Per Chapter

**Decision**: Create a new ChromaDB collection for each chapter, not a global collection.

**Why**:
- **Scope Isolation**: Theory/questions for a chapter only need that chapter's content
- **Simpler Queries**: No need to filter by chapter_id in metadata
- **Easy Cleanup**: Delete collection to rebuild a chapter
- **Performance**: Smaller collections = faster retrieval

**Trade-offs**:
- Cross-chapter queries would require multi-collection retrieval (not needed currently)

---

### 5. Pydantic for All LLM Output Validation

**Decision**: Validate every LLM response with Pydantic schemas before DB write.

**Why**:
- **Early Failure**: Catch malformed JSON before it corrupts the DB
- **Type Safety**: Ensure correct types (int vs string, required fields)
- **Retry Logic**: Can retry generation with error feedback if validation fails

**Trade-offs**:
- Adds validation overhead (~100ms per response)

---

### 6. Bounded Concurrency for Subconcept Processing

**Decision**: Use `asyncio.Semaphore(3)` to limit parallel subconcept processing.

**Why**:
- **Ollama Load**: M2 can handle ~3 concurrent Qwen instances before throttling
- **Memory**: Each LLM call uses ~6GB VRAM; 3 parallel = ~18GB (M2 Max limit)
- **Throughput**: Faster than sequential, more stable than unbounded parallel

**Trade-offs**:
- Not fully utilizing all CPU/GPU cores
- Could tune based on hardware

---

### 7. Static File Serving for Images

**Decision**: Serve NCERT images via FastAPI `StaticFiles` mount at `/images`.

**Why**:
- **Simplicity**: No CDN or S3 bucket needed
- **Local**: Images stored alongside app in `storage/images/`
- **Fast**: Direct filesystem access, no network latency

**Trade-offs**:
- Doesn't scale to multi-server deployment
- No image optimization/compression

---

### 8. Pipeline Status Tracking Per Stage

**Decision**: Track status (pending/running/done/failed) for each pipeline stage separately.

**Why**:
- **Smart Resume**: If pipeline fails at stage 4, don't re-run stages 1–3
- **UI Feedback**: Frontend shows which stage is processing
- **Debugging**: Easier to identify which stage failed

**Trade-offs**:
- More columns in Chapter table
- Slightly more complex state management

---

## Current Outputs & Achievements

### What Works

| Feature | Status | Notes |
|---------|--------|-------|
| **NCERT Catalog** | Complete | 120+ chapters across Classes 8–10, 6 subjects |
| **PDF Download** | Working | Cached, retry-enabled, polite crawl delay |
| **Image Extraction** | Working | ~5–20 images per chapter, saved as PNG |
| **RAG Indexing** | Working | ChromaDB collections built in ~30s per chapter |
| **Concept Structuring** | Working | 3–8 concepts, 2–6 subconcepts each |
| **Theory Generation** | Working | 300–600 words, grounded in NCERT |
| **Question Generation** | Working | 6 types, ~20 questions per subconcept |
| **Answer Generation** | Working | Model answers with explanations |
| **Frontend UI** | Complete | Browse, chapter view, theory view, quiz page |
| **Pipeline API** | Working | Trigger via API, background task, status polling |

### Sample Output Metrics

For a typical 15-page Class 10 Science chapter:

| Metric | Value |
|--------|-------|
| Pages | 15–20 |
| Images Extracted | 12–18 |
| Concepts | 4–6 |
| Subconcepts | 15–25 |
| Theory Sections | 15–25 (one per subconcept) |
| Questions Generated | 300–500 |
| Answers Generated | 300–500 |
| ChromaDB Nodes | ~200–300 chunks |
| Pipeline Runtime | 8–15 minutes (M2) |

---

## Drawbacks & Limitations

### 1. **Single-User, Local-Only Deployment**

**Issue**: The system is designed to run on a single machine with local file storage.

**Impact**:
- No multi-user concurrency
- No remote access
- Database locks possible under load

**Root Cause**: SQLite + StaticFiles + local ChromaDB

---

### 2. **Slow Pipeline Runtime**

**Issue**: Full pipeline takes 8–15 minutes per chapter on M2.

**Impact**:
- User waits 10+ minutes after triggering a chapter
- Limits how quickly new content can be added

**Root Cause**:
- Sequential stage execution
- Qwen3:8b inference on M2 (~30–60 tokens/sec)
- ~50+ LLM calls per chapter (structure + theory + questions + answers)

---

### 3. **No Cross-Chapter RAG**

**Issue**: RAG retrieval is scoped to a single chapter's collection.

**Impact**:
- Can't generate questions that span multiple chapters
- Misses connections between related concepts (e.g., "Photosynthesis" in Class 8 vs Class 10)

**Root Cause**: One collection per chapter design

---

### 4. **Fragile LLM JSON Output**

**Issue**: LLM sometimes produces malformed JSON despite `format: json` in Ollama.

**Impact**:
- Pipeline stage fails and retries
- Occasional manual intervention needed

**Root Cause**: Qwen3:8b instruction following not perfect; markdown fences sometimes added

---

### 5. **No Image Caption Extraction**

**Issue**: NCERT images are extracted but captions are not reliably captured.

**Impact**:
- Images displayed without context in theory
- Missed learning opportunity (diagrams often explain processes)

**Root Cause**: PyMuPDF extracts image + text separately; no OCR or layout analysis for caption proximity

---

### 6. **Limited Question Diversity**

**Issue**: Questions generated per subconcept can feel repetitive.

**Impact**:
- Students see similar questions across subconcepts
- Less variety in difficulty progression

**Root Cause**:
- Shared RAG context for all 6 question types
- Temperature=0.2 for consistency reduces diversity

---

### 7. **No User Accounts or Progress Tracking**

**Issue**: Frontend has no authentication or user state.

**Impact**:
- Can't track which chapters a student completed
- No quiz score history
- No personalized recommendations

**Root Cause**: MVP scope — focused on content generation first

---

### 8. **Static Frontend Without Caching**

**Issue**: Frontend polls API every 8 seconds during pipeline execution.

**Impact**:
- Unnecessary API load
- No WebSocket for real-time updates

**Root Cause**: Simplicity — avoided WebSocket complexity

---

### 9. **No PDF Text Layout Preservation**

**Issue**: PyMuPDF extracts text in reading order but loses:
- Tables
- Superscripts/subscripts formatting
- Sidebars and boxed content

**Impact**:
- Chemical equations sometimes garbled
- Tables render as linear text

**Root Cause**: PyMuPDF `get_text("text")` doesn't preserve layout structure

---

### 10. **No Automated Testing**

**Issue**: No test suite for backend or frontend.

**Impact**:
- Manual regression testing required
- Risk of breaking changes going undetected

**Root Cause**: MVP development speed prioritized over test coverage

---

## Future Improvements

### Short-Term (1–4 Weeks)

#### 1. **Improve LLM JSON Reliability**
```python
# Add regex fallback to extract JSON from partial responses
# Add few-shot examples to system prompts
# Try Qwen2.5-Coder (better instruction following)
```

#### 2. **Add Image Caption Detection**
```python
# Use layout analysis (PyMuPDF drawboxes) to find text below images
# OCR with EasyOCR if caption is embedded in image
# Store caption in NCERTImage.caption field
```

#### 3. **Implement Chapter-Level Quiz Mode**
```python
# Random sampling: 10 questions from all subconcepts
# Shuffle MCQ options
# Score tracking + answer review at end
```

#### 4. **Add Progress Indicators**
```python
# Show "Stage 3/5: Generating theory..." with percentage
# WebSocket for real-time updates instead of polling
```

#### 5. **Optimize RAG Retrieval**
```python
# Add hybrid search (keyword + semantic)
# Tune chunk_size based on chapter type (math vs science)
# Add re-ranking step for top-k results
```

---

### Medium-Term (1–3 Months)

#### 6. **Cross-Chapter RAG**
```python
# Global ChromaDB collection with chapter_id metadata
# Multi-query retrieval for cross-chapter questions
# "Related concepts" sidebar in theory view
```

#### 7. **Upgrade to PostgreSQL**
```python
# Migrate from SQLite for multi-user support
# Add user accounts + auth (JWT tokens)
# Track quiz scores, bookmarks, progress
```

#### 8. **Parallelize Pipeline Stages**
```python
# Start theory generation for early subconcepts while later ones still indexing
# Speculative execution: start questions before all theory complete
```

#### 9. **Add Flashcard Mode**
```python
# Spaced repetition algorithm (Anki-style)
# Key terms from subconcepts as flashcards
# Image-based cards for diagram identification
```

#### 10. **Mobile-Responsive Frontend**
```python
# Optimize for phones (90% of Indian students use mobile)
# PWA support for offline access
# Hindi translation toggle (future localization)
```

---

### Long-Term (3–12 Months)

#### 11. **Cloud Deployment**
```python
# Dockerize backend + frontend
# Deploy to AWS/GCP or Indian cloud (for latency)
# Use managed vector DB (Pinecone, Weaviate Cloud)
```

#### 12. **Fine-Tune a Small Model**
```python
# Fine-tune Qwen1.5-4B on NCERT Q&A pairs
# Better instruction following than RAG-only
# Reduce inference latency
```

#### 13. **Multimodal RAG**
```python
# Use CLIP embeddings for image retrieval
# "Find diagrams related to photosynthesis"
# Generate image-based questions
```

#### 14. **Analytics Dashboard**
```python
# Track which chapters most accessed
# Identify difficult questions (high failure rate)
# A/B test question difficulty
```

#### 15. **Content Expansion**
```python
# Add Classes 6–7 and 11–12
# Include state board textbooks (UP Board, CBSE, ICSE)
# Add Hindi and regional language support
```

---

## Getting Started

### Prerequisites

```bash
# macOS with M1/M2 chip
# Python 3.11+
# Node.js 18+
# Ollama installed (https://ollama.ai)
```

### Install Dependencies

```bash
# 1. Clone repo
cd acadza

# 2. Set up backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Set up frontend
cd ../frontend
npm install

# 4. Download Ollama models
ollama pull qwen3:8b
ollama pull nomic-embed-text

# 5. Configure environment
cp .env.example .env
# Edit .env with your settings (defaults work for local dev)
```

### Run the Application

```bash
# Terminal 1: Start Ollama
ollama serve

# Terminal 2: Start Backend
cd backend
source .venv/bin/activate
uvicorn main:app --reload --port 8000

# Terminal 3: Start Frontend
cd frontend
npm run dev
```

Visit:
- Frontend: http://localhost:3000
- API Docs: http://localhost:8000/docs

### Trigger a Chapter Pipeline

```bash
curl -X POST http://localhost:8000/api/pipeline/trigger \
  -H "Content-Type: application/json" \
  -d '{
    "class_num": 10,
    "subject": "science",
    "chapter_num": 1
  }'
```

---

## API Reference

### Catalog

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/catalog` | GET | Full class/subject/chapter tree with status |

### Chapters

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/chapters/{id}` | GET | Chapter metadata + concept tree |
| `/api/chapters/{id}/progress` | GET | Pipeline progress by stage |

### Subconcepts

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/subconcepts/{id}/theory` | GET | Theory markdown + images |

### Questions

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/questions/{id}` | GET | Single question with answer |
| `/api/subconcepts/{id}/questions` | GET | All questions for subconcept |

### Pipeline

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/pipeline/trigger` | POST | Start pipeline for chapter |
| `/api/pipeline/jobs/{id}` | GET | Job status + stage log |

---

## Project Structure

```
acadza/
├── backend/
│   ├── api/
│   │   ├── routes/
│   │   │   ├── catalog.py       # Full catalog endpoint
│   │   │   ├── chapters.py      # Chapter metadata
│   │   │   ├── subconcepts.py   # Theory endpoint
│   │   │   ├── questions.py     # Questions + answers
│   │   │   └── pipeline.py      # Trigger + job status
│   │   └── deps.py              # DB dependency
│   │
│   ├── db/
│   │   ├── models.py            # SQLAlchemy models (7 tables)
│   │   ├── database.py          # Async engine, session factory
│   │   └── crud.py              # All database operations
│   │
│   ├── scraper/
│   │   ├── catalog.py           # NCERT URL catalog + helpers
│   │   ├── downloader.py        # PDF download with retry
│   │   └── pdf_parser.py        # PyMuPDF text + image extraction
│   │
│   ├── rag/
│   │   ├── indexer.py           # ChromaDB index building
│   │   ├── retriever.py         # Per-chapter retrieval
│   │   └── schemas.py           # RAG-related Pydantic models
│   │
│   ├── pipeline/
│   │   ├── orchestrator.py      # 5-stage pipeline execution
│   │   ├── ollama_client.py     # Qwen API wrapper
│   │   ├── structurer.py        # Concept tree generation
│   │   ├── theory.py            # Theory markdown generation
│   │   ├── questions.py         # Question generation (6 types)
│   │   └── answers.py           # Model answer generation
│   │
│   ├── utils/
│   │   ├── logger.py            # Structured logging setup
│   │   └── validators.py        # LLM JSON parsing + validation
│   │
│   ├── config.py                # Pydantic settings from .env
│   └── main.py                  # FastAPI app, middleware, routers
│
├── frontend/
│   ├── app/
│   │   ├── page.tsx             # Home page (hero + class cards)
│   │   ├── browse/
│   │   │   └── page.tsx         # Class/subject/chapter browser
│   │   ├── chapter/
│   │   │   └── [id]/
│   │   │       ├── page.tsx     # Chapter view + concept tree
│   │   │       └── quiz/
│   │   │           └── page.tsx # Quiz mode
│   │   └── subconcept/
│   │       └── [id]/
│   │           ├── page.tsx     # Theory view
│   │           └── questions/
│   │               └── page.tsx # Question list
│   │
│   ├── package.json
│   ├── tailwind.config.js
│   └── next.config.js
│
├── storage/                     # Runtime data (gitignored)
│   ├── acadza.db                # SQLite database
│   ├── chroma_db/               # ChromaDB collections
│   ├── images/                  # Extracted NCERT images
│   └── cache/pdfs/              # Downloaded PDF cache
│
├── .env                         # Environment variables
├── .env.example                 # Template for .env
└── CLAUDE.md                    # Developer notes + conventions
```

---

## License

This project is for educational purposes. NCERT content remains property of NCERT, Government of India.

---

## Acknowledgments

- **NCERT** for providing free, high-quality educational content
- **Ollama** team for local LLM runtime
- **LlamaIndex** for RAG tooling
- **Qwen** team for open-weight models

---

*Last Updated: March 2026*
