import httpx
import asyncio
from pathlib import Path
from tenacity import retry, stop_after_attempt, wait_exponential, before_sleep_log
import logging

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    before_sleep=before_sleep_log(logging.getLogger(__name__), logging.WARNING),
)
async def download_pdf(url: str, chapter_id: str) -> Path:
    """
    Download an NCERT PDF to the cache directory.
    Returns the local path to the downloaded file.
    Skips download if file is already cached.
    The orchestrator deletes the file after indexing.
    """
    cache_dir = Path(settings.PDF_CACHE_PATH)
    cache_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = cache_dir / f"{chapter_id}.pdf"

    if pdf_path.exists() and pdf_path.stat().st_size > 0:
        logger.info(f"PDF already cached: {chapter_id}")
        return pdf_path

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 Acadza-Bot/1.0"
        ),
        "Accept": "application/pdf,*/*",
    }

    logger.info(f"Downloading PDF: {url}")
    await asyncio.sleep(2)  # Polite crawl delay

    async with httpx.AsyncClient(
        timeout=90.0,
        follow_redirects=True,
        headers=headers,
    ) as client:
        response = await client.get(url)
        response.raise_for_status()

        content = response.content
        if len(content) < 1024:
            raise ValueError(f"PDF suspiciously small ({len(content)} bytes) for {chapter_id}")

        pdf_path.write_bytes(content)
        logger.info(
            f"Downloaded PDF: {chapter_id} "
            f"({len(content) / 1024:.1f} KB)"
        )
        return pdf_path
