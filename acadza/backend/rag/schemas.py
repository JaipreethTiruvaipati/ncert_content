from pydantic import BaseModel
from typing import Optional


class RetrievedChunk(BaseModel):
    """Represents a single retrieved RAG chunk with metadata."""
    text: str
    page_number: Optional[int] = None
    image_ids: list[str] = []
    score: float = 0.0
    chapter_id: str = ""


class RAGContext(BaseModel):
    """Assembled context from multiple retrieved chunks."""
    context_text: str
    image_ids: list[str] = []
    chunks_used: int = 0
    chapter_id: str = ""
    query: str = ""
