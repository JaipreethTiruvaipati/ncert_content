#!/usr/bin/env python3
"""
Live progress demo for NCERT pipeline processing.
Run this script to see real-time progress updates in the terminal.

Usage:
    python run_pipeline_demo.py [class_num] [subject] [chapter_num]

Example:
    python run_pipeline_demo.py 8 science 1
"""

import asyncio
import sys
import uuid
from datetime import datetime

from scraper.catalog import get_chapter_id, get_chapter_url, NCERT_CATALOG
from scraper.downloader import download_pdf
from scraper.pdf_parser import parse_pdf
from rag.ingestion import index_chapter
from pipeline.structurer import structure_chapter
from pipeline.theory import generate_theory
from pipeline.questions import generate_questions_for_subconcept
from pipeline.answers import generate_answers
from db.database import AsyncSessionLocal, create_all_tables
from db import crud
from utils.logger import get_logger

logger = get_logger(__name__)

# ANSI color codes for live progress
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
CYAN = "\033[96m"
RED = "\033[91m"
BOLD = "\033[1m"
RESET = "\033[0m"
CLEAR_LINE = "\033[2K"
CURSOR_UP = "\033[1A"


class LiveProgress:
    """Live progress tracker with terminal updates."""

    def __init__(self, chapter_id: str, chapter_title: str):
        self.chapter_id = chapter_id
        self.chapter_title = chapter_title
        self.start_time = None
        self.stage_times = {}
        self.subconcept_progress = {}

    def start(self):
        self.start_time = datetime.now()
        print(f"\n{BOLD}{BLUE}{'='*60}{RESET}")
        print(f"{BOLD}NCERT Pipeline - Live Progress{RESET}")
        print(f"{BOLD}{BLUE}{'='*60}{RESET}")
        print(f"Chapter: {CYAN}{self.chapter_title}{RESET}")
        print(f"Chapter ID: {self.chapter_id}")
        print(f"Started: {self.start_time.strftime('%H:%M:%S')}")
        print(f"{BOLD}{BLUE}{'='*60}{RESET}\n")

    def update_stage(self, stage: str, status: str, detail: str = ""):
        timestamp = datetime.now().strftime("%H:%M:%S")
        elapsed = datetime.now() - self.start_time if self.start_time else None
        elapsed_str = f"({elapsed.total_seconds():.1f}s)" if elapsed else ""

        if status == "start":
            self.stage_times[stage] = datetime.now()
            icon = f"{YELLOW}⟳{RESET}"
            print(f"  {icon} {BOLD}{stage.upper()}{RESET} started {elapsed_str}")
        elif status == "done":
            start = self.stage_times.get(stage)
            duration = f"{(datetime.now() - start).total_seconds():.1f}s" if start else "?"
            icon = f"{GREEN}✓{RESET}"
            print(f"  {icon} {BOLD}{stage.upper()}{RESET} completed in {CYAN}{duration}{RESET}")
        elif status == "fail":
            icon = f"{RED}✗{RESET}"
            print(f"  {icon} {BOLD}{stage.upper()}{RESET} FAILED: {RED}{detail}{RESET}")

    def subconcept_start(self, idx: int, total: int, title: str):
        print(f"    {BLUE}↳{RESET} Subconcept {idx}/{total}: {title}")

    def subconcept_done(self, idx: int, theory_words: int, questions: int, answers: int, duration: float):
        icon = f"{GREEN}✓{RESET}"
        print(f"      {icon} Done: {theory_words} words | {questions} Qs | {answers} As ({duration:.1f}s)")

    def finish(self, success: bool, total_time: float, stats: dict):
        print(f"\n{BOLD}{BLUE}{'='*60}{RESET}")
        if success:
            print(f"{BOLD}{GREEN}Pipeline COMPLETE!{RESET}")
        else:
            print(f"{BOLD}{RED}Pipeline FAILED{RESET}")
        print(f"Total time: {CYAN}{total_time:.1f}s ({total_time/60:.1f} min){RESET}")
        print(f"Subconcepts: {stats.get('subconcepts', 0)}")
        print(f"Theory generated: {stats.get('theory_words', 0):,} words")
        print(f"Questions: {stats.get('questions', 0)}")
        print(f"Answers: {stats.get('answers', 0)}")
        print(f"{BOLD}{BLUE}{'='*60}{RESET}\n")


async def run_pipeline_with_progress(
    class_num: int,
    subject: str,
    chapter_num: int,
) -> None:
    """Run the full pipeline with live terminal progress updates."""

    chapter_id = get_chapter_id(class_num, subject, chapter_num)
    pdf_url = get_chapter_url(class_num, subject, chapter_num)
    chapter_metadata = {"class_num": class_num, "subject": subject}

    # Get display title
    subject_title = NCERT_CATALOG.get(class_num, {}).get(subject, {}).get("title", subject)
    chapter_title = f"Class {class_num} - {subject_title} - Chapter {chapter_num}"

    progress = LiveProgress(chapter_id, chapter_title)
    stats = {"subconcepts": 0, "theory_words": 0, "questions": 0, "answers": 0}
    all_errors = []

    try:
        # Initialize DB
        await create_all_tables()
        job_id = str(uuid.uuid4())

        progress.start()
        pipeline_start = datetime.now()

        # ── STAGE 1: SCRAPE ──────────────────────────────────────────────────
        progress.update_stage("scrape", "start")
        pdf_path = await download_pdf(pdf_url, chapter_id)
        chapter_raw = parse_pdf(pdf_path, chapter_id)
        async with AsyncSessionLocal() as db:
            await crud.upsert_chapter(db, chapter_id, class_num, subject, chapter_num, pdf_url, chapter_raw)
            await crud.save_images(db, chapter_raw.images)
        progress.update_stage("scrape", "done")

        # ── STAGE 2: INDEX ───────────────────────────────────────────────────
        progress.update_stage("index", "start")
        await index_chapter(chapter_raw)
        progress.update_stage("index", "done")

        # ── STAGE 3: STRUCTURE ───────────────────────────────────────────────
        progress.update_stage("structure", "start")
        concept_tree = await structure_chapter(chapter_raw)
        async with AsyncSessionLocal() as db:
            await crud.save_concept_tree(db, concept_tree)
        progress.update_stage("structure", "done")

        # ── STAGES 4 + 5: THEORY + QUESTIONS + ANSWERS ───────────────────────
        progress.update_stage("theory_questions_answers", "start")

        # Collect all subconcepts
        all_subconcepts = []
        for concept in concept_tree.concepts:
            concept_id_full = f"{chapter_id}_{concept.id}"
            for sc in concept.subconcepts:
                sc_id = f"{concept_id_full}_{sc.id}"
                from pipeline.structurer import SubconceptSchema
                sc_obj = SubconceptSchema(
                    id=sc.id,
                    title=sc.title,
                    order_index=sc.order_index if hasattr(sc, 'order_index') else 0,
                    page_start=sc.page_start,
                    page_end=sc.page_end,
                    key_terms=sc.key_terms,
                )
                all_subconcepts.append((sc_id, sc.title, sc_obj, concept.title))

        total_sub = len(all_subconcepts)
        print(f"\n  {CYAN}Processing {total_sub} subconcepts in parallel (batch size: 3){RESET}\n")

        # Process with bounded concurrency
        semaphore = asyncio.Semaphore(3)

        async def process_subconcept_with_progress(sc_id, sc_title, sc_obj, concept_title, idx):
            async with semaphore:
                sub_start = datetime.now()
                progress.subconcept_start(idx, total_sub, sc_title)

                try:
                    # Theory
                    theory = await generate_theory(sc_obj, concept_title, chapter_metadata, chapter_id)
                    theory.subconcept_id = sc_id
                    async with AsyncSessionLocal() as db:
                        await crud.save_theory(db, theory)

                    # Questions
                    questions = await generate_questions_for_subconcept(
                        sc_id, sc_title, chapter_id, chapter_metadata
                    )
                    async with AsyncSessionLocal() as db:
                        await crud.save_questions(db, questions)

                    # Answers
                    answers = await generate_answers(questions, chapter_id)
                    async with AsyncSessionLocal() as db:
                        await crud.save_answers(db, answers)

                    sub_duration = (datetime.now() - sub_start).total_seconds()
                    progress.subconcept_done(
                        idx, theory.word_count, len(questions), len(answers), sub_duration
                    )

                    # Update stats
                    stats["subconcepts"] += 1
                    stats["theory_words"] += theory.word_count
                    stats["questions"] += len(questions)
                    stats["answers"] += len(answers)

                except Exception as e:
                    all_errors.append(f"{sc_title}: {e}")
                    print(f"      {RED}✗{RESET} Failed: {e}")

        # Run all subconcepts concurrently
        await asyncio.gather(*[
            process_subconcept_with_progress(sc_id, sc_title, sc_obj, concept_title, idx + 1)
            for idx, (sc_id, sc_title, sc_obj, concept_title) in enumerate(all_subconcepts)
        ])

        progress.update_stage("theory_questions_answers", "done")

        # Mark complete
        async with AsyncSessionLocal() as db:
            await crud.complete_job(db, job_id)

        total_time = (datetime.now() - pipeline_start).total_seconds()
        progress.finish(True, total_time, stats)

    except Exception as e:
        total_time = (datetime.now() - pipeline_start).total_seconds() if 'pipeline_start' in locals() else 0
        progress.finish(False, total_time, stats)
        print(f"{RED}Fatal error: {e}{RESET}")
        raise


if __name__ == "__main__":
    # Defaults: Class 8 Science Chapter 1
    class_num = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    subject = sys.argv[2] if len(sys.argv) > 2 else "science"
    chapter_num = int(sys.argv[3]) if len(sys.argv) > 3 else 1

    print(f"\n{YELLOW}Starting pipeline for:{RESET}")
    print(f"  Class: {class_num}")
    print(f"  Subject: {subject}")
    print(f"  Chapter: {chapter_num}\n")

    asyncio.run(run_pipeline_with_progress(class_num, subject, chapter_num))
