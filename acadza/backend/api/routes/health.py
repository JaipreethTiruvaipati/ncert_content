from pathlib import Path
import httpx
from fastapi import APIRouter
from config import settings

router = APIRouter()


@router.get("/api/health")
async def health_check():
    """
    Health check — verifies Ollama connectivity, ChromaDB path, and DB.
    Returns status for each dependency.
    """
    result = {
        "service": "Acadza API",
        "ollama": "unknown",
        "chromadb": "unknown",
        "db": "unknown",
        "models_available": [],
    }

    # Check Ollama
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            response.raise_for_status()
            tags_data = response.json()
            models = [m["name"] for m in tags_data.get("models", [])]
            result["ollama"] = "ok"
            result["models_available"] = models
    except Exception as e:
        result["ollama"] = f"error: {str(e)[:100]}"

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
