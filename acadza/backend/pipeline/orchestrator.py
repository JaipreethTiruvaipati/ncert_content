import asyncio
import uuid
from pathlib import Path
from datetime import datetime

from scraper.catalog import get_chapter_url, get_chapter_id
from scraper.downloader import download_pdf
from scraper.pdf_parser import parse_pdf
from rag.ingestion import index_chapter
from pipeline.structurer import structure_chapter, SubconceptSchema
from pipeline.theory import generate_theory
from pipeline.questions import generate_questions_for_subconcept
from pipeline.answers import generate_answers
from llm_clients.gemini_client import get_gemini_client
from db.database import AsyncSessionLocal
from db import crud
from utils.logger import get_logger

logger = get_logger(__name__)


async def run_pipeline(
    class_num: int,
    subject: str,
    chapter_num: int,
    job_id: str,
) -> None:
    """
    Full 5-stage pipeline for one NCERT chapter, executed in sequence.
    Pipeline status is tracked in DB per stage — allows smart resume if interrupted.

    Stages:
      1. SCRAPE  — Download PDF + parse text/images via PyMuPDF
      2. INDEX   — Build ChromaDB vector index via LlamaIndex + HuggingFace embeddings
      3. STRUCTURE — Generate concept tree via Gemini
      4. THEORY  — Generate theory per subconcept (RAG + Gemini)
      5. QUESTIONS + ANSWERS — Generate all question types + model answers via Gemini
    """
    chapter_id = get_chapter_id(class_num, subject, chapter_num)
    pdf_url = get_chapter_url(class_num, subject, chapter_num)
    chapter_metadata = {"class_num": class_num, "subject": subject}

    async def get_db():
        return AsyncSessionLocal()

    async def update_status(stage: str, status: str, error: str = None):
        async with AsyncSessionLocal() as db:
            await crud.update_pipeline_status(db, chapter_id, stage, status, error)
            await crud.update_job(db, job_id, stage=stage, error=error)

    logger.info(f"[{chapter_id}] Pipeline starting (job={job_id})")

    # Initialize Gemini client for cost tracking
    gemini = get_gemini_client()

    try:
        # ── STAGE 1: SCRAPE ──────────────────────────────────────────────────
        async with AsyncSessionLocal() as db:
            chapter = await crud.get_chapter(db, chapter_id)

        chapter_raw = None
        pdf_path = Path(f"./storage/cache/pdfs/{chapter_id}.pdf")

        if chapter and chapter.status_scrape == "done":
            logger.info(f"[{chapter_id}] Stage 1 already done — skipping scrape")
            # Check if we need chapter_raw for subsequent stages
            # Re-parse from cached PDF if available
            if not pdf_path.exists():
                # PDF was deleted after previous indexing, need to re-download
                logger.info(f"[{chapter_id}] PDF not in cache, will re-download if needed for later stages")
            else:
                # Parse cached PDF to have chapter_raw available
                chapter_raw = parse_pdf(pdf_path, chapter_id)
        else:
            logger.info(f"[{chapter_id}] Stage 1: Downloading PDF")
            await update_status("scrape", "running")
            pdf_path = await download_pdf(pdf_url, chapter_id)
            chapter_raw = parse_pdf(pdf_path, chapter_id)
            async with AsyncSessionLocal() as db:
                await crud.upsert_chapter(db, chapter_id, class_num, subject, chapter_num, pdf_url, chapter_raw)
                await crud.save_images(db, chapter_raw.images)
            await update_status("scrape", "done")

        # ── STAGE 1.5: VLM ANALYSIS (for pages with text overlays) ───────────
        # Analyze images flagged with needs_vlm_review=True to extract diagram labels and descriptions
        pages_needing_vlm = [p for p in chapter_raw.pages if p.needs_vlm_review]
        if pages_needing_vlm and chapter_raw.images:
            # Check if already done by counting ones missing descriptions in DB
            async with AsyncSessionLocal() as db:
                db_images = await crud.get_images_for_chapter(db, chapter_id)
                db_img_map = {img.id: img.description for img in db_images} if db_images else {}
                
            images_to_analyze = []
            for page in pages_needing_vlm:
                for img in chapter_raw.images:
                    if img.page_number == page.page_number and img.has_text_overlay:
                        if not db_img_map.get(img.image_id):  # Only if description is empty
                            images_to_analyze.append(img)
            
            if images_to_analyze:
                logger.info(f"[{chapter_id}] Analyzing {len(images_to_analyze)} images with VLM")

                # Build image paths list for VLM analysis
                image_paths = [Path("storage/images") / img.image_path for img in images_to_analyze]

                # Call VLM analysis for each image
                for img, img_path in zip(images_to_analyze, image_paths):
                    try:
                        description, labels = await gemini.analyze_image(
                            image_path=img_path,
                            prompt=f"Analyze this educational diagram from an NCERT textbook. Provide: 1) A brief description of what the diagram shows, 2) Any labeled parts or text visible in the image."
                        )
                        img.description = description
                        img.diagram_labels = labels
                        logger.info(f"  ✓ {img.image_id}: {description[:80]}...")
                    except Exception as e:
                        logger.warning(f"  ✗ {img.image_id} VLM analysis failed: {e}")

                # Save updated image records to DB
                async with AsyncSessionLocal() as db:
                    await crud.save_images(db, images_to_analyze)
        else:
            logger.info(f"[{chapter_id}] Stage 1.5: No VLM analysis needed or already done")

        # ── STAGE 2: INDEX (RAG) ─────────────────────────────────────────────
        async with AsyncSessionLocal() as db:
            chapter = await crud.get_chapter(db, chapter_id)

        if chapter and chapter.status_index == "done":
            logger.info(f"[{chapter_id}] Stage 2 already done — skipping index")
        else:
            logger.info(f"[{chapter_id}] Stage 2: Building RAG index")
            await update_status("index", "running")
            # Ensure chapter_raw is available
            if chapter_raw is None:
                if pdf_path.exists():
                    chapter_raw = parse_pdf(pdf_path, chapter_id)
                else:
                    pdf_path = await download_pdf(pdf_url, chapter_id)
                    chapter_raw = parse_pdf(pdf_path, chapter_id)
            await index_chapter(chapter_raw)
            await update_status("index", "done")

        # ── STAGE 3: STRUCTURE ───────────────────────────────────────────────
        async with AsyncSessionLocal() as db:
            chapter = await crud.get_chapter(db, chapter_id)

        if chapter and chapter.status_structure == "done":
            logger.info(f"[{chapter_id}] Stage 3 already done — loading concept tree from DB")
            async with AsyncSessionLocal() as db:
                concepts = await crud.get_concepts_for_chapter(db, chapter_id)
        else:
            logger.info(f"[{chapter_id}] Stage 3: Structuring concepts")
            await update_status("structure", "running")
            # Ensure chapter_raw is available for structuring
            if chapter_raw is None:
                if pdf_path.exists():
                    chapter_raw = parse_pdf(pdf_path, chapter_id)
                else:
                    pdf_path = await download_pdf(pdf_url, chapter_id)
                    chapter_raw = parse_pdf(pdf_path, chapter_id)
            concept_tree = await structure_chapter(chapter_raw)
            async with AsyncSessionLocal() as db:
                await crud.save_concept_tree(db, concept_tree)
            await update_status("structure", "done")
            logger.info(f"[{chapter_id}] Structured {len(concept_tree.concepts)} concepts")

        # ── STAGES 4 + 5: THEORY + QUESTIONS + ANSWERS ───────────────────────
        async with AsyncSessionLocal() as db:
            chapter = await crud.get_chapter(db, chapter_id)

        if chapter and chapter.status_theory == "done":
            logger.info(f"[{chapter_id}] Stages 4-5 already done — skipping generation")
        else:
            logger.info(f"[{chapter_id}] Stages 4–5: Theory + Questions + Answers")
            await update_status("theory", "running")

            # Determine which source to use for concepts
            # Use concept_tree from stage 3 if available, else load from DB
            if 'concept_tree' in locals():
                all_concepts = concept_tree.concepts
                use_schema = True
                logger.info(f"[{chapter_id}] Using concept_tree from Stage 3")
            else:
                # Load from DB
                async with AsyncSessionLocal() as db:
                    all_concepts = await crud.get_concepts_for_chapter(db, chapter_id)
                use_schema = False
                logger.info(f"[{chapter_id}] Loading concepts from DB")

            # Collect all subconcepts first for parallel processing
            all_subconcepts = []
            for concept_data in all_concepts:
                if use_schema:
                    concept_id_full = f"{chapter_id}_{concept_data.id}"
                    concept_title = concept_data.title
                    subconcepts_list = concept_data.subconcepts
                else:
                    concept_id_full = concept_data.id
                    concept_title = concept_data.title
                    async with AsyncSessionLocal() as db:
                        subconcepts_list = await crud.get_subconcepts_for_concept(db, concept_id_full)

                for sc in subconcepts_list:
                    if use_schema:
                        sc_id = f"{concept_id_full}_{sc.id}"
                        sc_title = sc.title
                        sc_obj = SubconceptSchema(
                            id=sc.id,
                            title=sc.title,
                            order_index=sc.order_index if hasattr(sc, 'order_index') else 0,
                            page_start=sc.page_start,
                            page_end=sc.page_end,
                            key_terms=sc.key_terms,
                        )
                    else:
                        sc_id = sc.id
                        sc_title = sc.title
                        sc_obj = SubconceptSchema(
                            id=sc.id.split("_")[-1],
                            title=sc.title,
                            order_index=sc.order_index if hasattr(sc, 'order_index') else 0,
                            page_start=sc.page_start or 1,
                            page_end=sc.page_end or 1,
                            key_terms=sc.key_terms or [],
                        )
                    all_subconcepts.append((sc_id, sc_title, sc_obj, concept_title))

            # Process subconcepts in parallel with bounded concurrency
            semaphore = asyncio.Semaphore(2)  # Max 2 subconcepts concurrently

            async def process_subconcept(sc_id, sc_title, sc_obj, concept_title):
                async with semaphore:
                    try:
                        # Theory generation
                        theory = await generate_theory(sc_obj, concept_title, chapter_metadata, chapter_id)
                        theory.subconcept_id = sc_id
                        async with AsyncSessionLocal() as db:
                            await crud.save_theory(db, theory)

                        # Questions (all 8 types, with type-specific RAG)
                        questions = await generate_questions_for_subconcept(
                            sc_id, sc_title, chapter_id, chapter_metadata,
                            key_terms=sc_obj.key_terms,  # Pass key terms for better RAG
                        )
                        async with AsyncSessionLocal() as db:
                            await crud.save_questions(db, questions)

                        # Answers (now using bounded concurrency internally)
                        answers = await generate_answers(questions, chapter_id)
                        async with AsyncSessionLocal() as db:
                            await crud.save_answers(db, answers)

                        logger.info(f"[{chapter_id}] ✓ {sc_title}")
                    except Exception as e:
                        logger.error(f"[{chapter_id}] ✗ {sc_title} failed: {e}")
                        raise

            await asyncio.gather(*[
                process_subconcept(sc_id, sc_title, sc_obj, concept_title)
                for sc_id, sc_title, sc_obj, concept_title in all_subconcepts
            ])

            await update_status("theory", "done")
            await update_status("questions", "done")
            await update_status("answers", "done")

        # ── PIPELINE COMPLETE: Log cost summary ──────────────────────────────
        cost_estimate = gemini.get_cost_estimate()
        logger.info(
            f"[{chapter_id}] Pipeline COMPLETE — "
            f"Input tokens: {cost_estimate['input_tokens']:,}, "
            f"Output tokens: {cost_estimate['output_tokens']:,}, "
            f"Estimated cost: ${cost_estimate['total_cost_usd']:.4f}"
        )

        async with AsyncSessionLocal() as db:
            await crud.complete_job(db, job_id)

        logger.info(f"[{chapter_id}] ✅ Pipeline COMPLETE")

    except Exception as e:
        logger.error(f"[{chapter_id}] ❌ Pipeline FAILED: {e}")
        await update_status("error", "failed", str(e))
        async with AsyncSessionLocal() as db:
            await crud.fail_job(db, job_id, str(e))
        raise
