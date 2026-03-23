# Acadza Setup Guide - Gemini Cloud LLM

This guide covers setting up the Acadza backend with Gemini 2.0 Flash for theory, question, and answer generation.

## Prerequisites

- Python 3.11+
- Google Cloud account with Gemini API access

## Step 1: Install Dependencies

```bash
cd acadza/backend
pip install -r requirements.txt
```

**Key dependencies:**
- `google-genai>=0.2.0` - Gemini API client
- `pdfplumber>=0.11.0` - Enhanced table extraction from PDFs
- `llama-index-embeddings-huggingface>=0.2.0` - Local embeddings (no Ollama needed)
- `sentence-transformers>=2.2.0` - HuggingFace embedding models

## Step 2: Configure API Key

1. Get your Gemini API key from [Google AI Studio](https://makersuite.google.com/app/apikey)

2. Create `.env` file in `backend/` directory:

```bash
# Copy the example
cp .env.example .env

# Edit and add your API key
nano .env
```

3. Add your API key:

```env
GEMINI_API_KEY=your_actual_api_key_here
GEMINI_MODEL=gemini-2.0-flash
```

## Step 3: Verify Setup

```bash
cd backend
python -c "from llm_clients.gemini_client import get_gemini_client; c = get_gemini_client(); print('Gemini client initialized successfully!')"
```

If you see `Gemini client initialized successfully!`, the setup is complete.

## Step 4: Test Pipeline

Run a test with a single chapter first to verify everything works:

```bash
# Trigger pipeline for Class 8 Science Chapter 1
curl -X POST http://localhost:8000/api/pipeline/trigger \
  -H "Content-Type: application/json" \
  -d '{
    "class_num": 8,
    "subject": "science",
    "chapter_num": 1
  }'
```

## Token Optimization Features

The system includes several optimizations to reduce API costs:

### 1. Text Cleaning
- Removes NCERT headers, footers, page numbers
- Saves ~10-15% tokens per chapter
- Preserves formulas and equations

### 2. Markdown Tables
- Converts PDF tables to markdown format
- 30% more token-efficient than raw text
- Better structured for LLM understanding

### 3. Selective Image Upload
- Only sends images with `has_text_overlay=True` to VLM
- Local image classification filters decorative images
- Saves ~60-80% on image API calls

### 4. Shared RAG Context
- Single retrieval for all 6 question types
- Reuses same context for theory generation
- Reduces redundant API calls

### 5. Bounded Concurrency
- Semaphore limits parallel API calls
- Prevents rate limit hits
- Configurable via `max_concurrent` parameter

## Cost Estimates

Based on Gemini 2.0 Flash pricing ($0.075/1M input, $0.30/1M output):

| Content Type | Input Tokens | Output Tokens | Cost (USD) |
|-------------|-------------|---------------|------------|
| Structuring (1 chapter) | ~2,000 | ~1,500 | $0.0006 |
| Theory (per subconcept) | ~3,000 | ~2,000 | $0.0008 |
| Questions (per subconcept) | ~4,000 | ~3,000 | $0.0012 |
| Answers (per subconcept) | ~2,500 | ~2,000 | $0.0008 |

**Estimated cost per chapter:** ~$0.02-0.05 (varies by content complexity)
**Estimated cost for all 120 NCERT chapters:** ~$2.40-6.00

## Setup Checklist

- [ ] Install dependencies with `pip install -r requirements.txt`
- [ ] Get Gemini API key from Google AI Studio
- [ ] Add `GEMINI_API_KEY` to `.env`
- [ ] Test Gemini client initialization
- [ ] Run test pipeline on single chapter
- [ ] Verify theory generation with image placeholders
- [ ] Check question/answer quality
- [ ] Review cost tracking in logs

## Troubleshooting

### Error: "GEMINI_API_KEY not set"
- Ensure `.env` file exists in `backend/` directory
- Check that `GEMINI_API_KEY` has no extra spaces or quotes
- Restart the server after modifying `.env`

### Error: "Google GenAI not installed"
- Run `pip install google-genai`
- Verify installation: `pip show google-genai`
- Check Python version compatibility (3.11+)

### Error: "API key invalid"
- Verify API key at https://makersuite.google.com/app/apikey
- Check for typos in `.env` file
- Ensure API is enabled for your Google Cloud project

### Pipeline runs but no images in output
- Check `storage/images/` directory for saved images
- Verify frontend is replacing `{{IMAGE: image_id}}` placeholders
- Check logs for VLM analysis results

## Architecture Overview

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│   Frontend  │────▶│  FastAPI     │────▶│  Gemini Cloud   │
│  (Next.js)  │     │  (Backend)   │     │  (LLM)          │
└─────────────┘     └──────────────┘     └─────────────────┘
                          │
                          ├────▶ ChromaDB (RAG vectors)
                          ├────▶ SQLite (Metadata)
                          └────▶ Storage (Images, PDFs)
```

**Pipeline Stages:**
1. **SCRAPE** - Download PDF, extract text/images with PyMuPDF
2. **INDEX** - Build ChromaDB vector index with HuggingFace embeddings
3. **STRUCTURE** - Generate concept tree via Gemini
4. **THEORY** - Generate theory per subconcept (RAG + Gemini)
5. **QUESTIONS** - Generate 6 CBSE question types via Gemini
6. **ANSWERS** - Generate model answers via Gemini

## Next Steps

1. **Monitor costs**: Check token usage logs after each pipeline run
2. **Tune prompts**: Adjust temperature and max_tokens for optimal output
3. **Add more chapters**: Scale to full NCERT catalog gradually
4. **Frontend updates**: Ensure image placeholder replacement works correctly

## Support

For issues or questions:
- Check logs in `storage/logs/`
- Review Gemini API documentation: https://ai.google.dev/docs
- See pipeline details in `docs/pipeline.md`
