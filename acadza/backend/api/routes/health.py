from pathlib import Path
import httpx
from fastapi import APIRouter
from config import settings

router = APIRouter()


@router.get("/api/health")
async def health_check():
    """
    Health check — verifies Gemini API, ChromaDB path, and DB.
    Returns status for each dependency.
    """
    result = {
        "service": "Acadza API",
        "gemini": "unknown",
        "chromadb": "unknown",
        "db": "unknown",
    }

    # Check Gemini API
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}",
                params={"key": settings.GEMINI_API_KEY},
            )
            response.raise_for_status()
            result["gemini"] = "ok"
    except Exception as e:
        result["gemini"] = f"error: {str(e)[:100]}"

    # Check ChromaDB path
    chroma_path = Path(settings.CHROMA_PATH)
    result["chromadb"] = "ok" if chroma_path.exists() else "path_missing"

    # Check DB
    try:
        from db.database import AsyncSessionLocal
        from sqlalchemy import text
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        result["db"] = "ok"
    except Exception as e:
        result["db"] = f"error: {str(e)[:100]}"

    return result
