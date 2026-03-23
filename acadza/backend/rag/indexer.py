"""
Standalone CLI indexer — indexes a chapter by ID without running the full pipeline.
Usage: python -m rag.indexer cls10_science_ch01
"""
import asyncio
import sys
from pathlib import Path

from scraper.catalog import NCERT_CATALOG, get_chapter_url, get_chapter_id
from scraper.downloader import download_pdf
from scraper.pdf_parser import parse_pdf
from rag.ingestion import index_chapter
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


async def index_by_id(class_num: int, subject: str, chapter_num: int) -> None:
    chapter_id = get_chapter_id(class_num, subject, chapter_num)
    pdf_url = get_chapter_url(class_num, subject, chapter_num)

    logger.info(f"Indexing {chapter_id}")
    pdf_path = await download_pdf(pdf_url, chapter_id)
    chapter_raw = parse_pdf(pdf_path, chapter_id)
    await index_chapter(chapter_raw)
    logger.info(f"Done indexing {chapter_id}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: python -m rag.indexer <class_num> <subject> <chapter_num>")
        sys.exit(1)
    asyncio.run(index_by_id(int(sys.argv[1]), sys.argv[2], int(sys.argv[3])))
