# ACADZA — NCERT AI Learning Platform

## STARTUP
Acadza is an EdTech startup building an AI-powered NCERT study platform
for Class 8–10 students in India. The system scrapes NCERT PDFs, indexes
them with LlamaIndex RAG, and generates theory + questions via local Qwen
running in Ollama. Every generation is grounded in retrieved NCERT content.

## STACK
- Backend: Python FastAPI (fully async, no sync DB calls)
- AI Runtime: Ollama (localhost:11434) — qwen3:8b for generation
- Embeddings: nomic-embed-text via Ollama
- RAG: LlamaIndex IngestionPipeline + ChromaDB (local files)
- PDF Parsing: PyMuPDF (import fitz)
- Database: SQLite via SQLAlchemy async (aiosqlite)
- Frontend: Next.js 14 App Router + TailwindCSS
- Images: Served via FastAPI StaticFiles from storage/images/

## CRITICAL CONVENTIONS
1. ALL Ollama calls go through backend/pipeline/ollama_client.py ONLY
2. ALL RAG retrieval goes through backend/rag/retriever.py ONLY
3. NEVER send full chapter text to Qwen — always retrieve chunks first
4. NEVER hardcode paths — use config.py which reads from .env
5. ALL LLM JSON outputs must be validated with Pydantic before DB write
6. ChromaDB collection per chapter: collection name = chapter_id
7. Images saved as: storage/images/{chapter_id}/{image_id}.png
8. Pipeline status tracked in DB — check before re-running any stage
9. Use async/await everywhere — Ollama is slow, never block the event loop
10. Delete PDFs from storage/cache/pdfs/ after indexing is complete

## NCERT URL PATTERN (Confirmed Working)
Base: https://ncert.nic.in/textbook/pdf/
Class 8 Science Ch1: https://ncert.nic.in/textbook/pdf/hesc101.pdf
Class 9 Science Ch1: https://ncert.nic.in/textbook/pdf/iesc101.pdf
Class 10 Science Ch1: https://ncert.nic.in/textbook/pdf/jesc101.pdf
Class 8 Math Ch1: https://ncert.nic.in/textbook/pdf/hemh101.pdf
Class 9 Math Ch1: https://ncert.nic.in/textbook/pdf/iemh101.pdf
Class 10 Math Ch1: https://ncert.nic.in/textbook/pdf/jemh101.pdf
Pattern: {class_prefix}{subject_code}{class_num}{chapter_zero_padded}.pdf
Class prefixes: h=8, i=9, j=10
Subject codes: sc=science, mh=math, ss=social_science, en=english

## COMMANDS
cd backend && uvicorn main:app --reload --port 8000
cd frontend && npm run dev
ollama serve
ollama list  # verify qwen3:8b and nomic-embed-text are installed

## DOCS
Pipeline details: @docs/pipeline.md
DB schema: @docs/db-schema.md
API reference: @docs/api.md
NCERT URL catalog: @docs/ncert-catalog.md
