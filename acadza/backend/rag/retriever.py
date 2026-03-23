from pathlib import Path
import chromadb
from llama_index.core import VectorStoreIndex
from llama_index.core.postprocessor import SimilarityPostprocessor
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.vector_stores.chroma import ChromaVectorStore

from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


class NCERTRetriever:
    """
    Per-chapter RAG retriever backed by ChromaDB.
    Caches the loaded index AND embed_model in memory for fast repeated queries.
    """
    _index_cache: dict[str, VectorStoreIndex] = {}
    _embed_model_cache: OllamaEmbedding | None = None

    @classmethod
    def get_embed_model(cls) -> OllamaEmbedding:
        """Return cached embed_model to avoid re-initialization."""
        if cls._embed_model_cache is None:
            cls._embed_model_cache = OllamaEmbedding(
                model_name=settings.OLLAMA_MODEL_EMBEDDING,
                base_url=settings.OLLAMA_BASE_URL,
            )
        return cls._embed_model_cache

    @classmethod
    def get_index(cls, chapter_id: str) -> VectorStoreIndex:
        if chapter_id in cls._index_cache:
            return cls._index_cache[chapter_id]

        chroma_client = chromadb.PersistentClient(path=str(Path(settings.CHROMA_PATH)))
        chroma_collection = chroma_client.get_collection(chapter_id)
        vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
        embed_model = cls.get_embed_model()
        index = VectorStoreIndex.from_vector_store(
            vector_store=vector_store,
            embed_model=embed_model,
        )
        cls._index_cache[chapter_id] = index
        logger.info(f"Loaded index into memory: {chapter_id}")
        return index

    @classmethod
    def clear_cache(cls, chapter_id: str | None = None) -> None:
        """Clear one or all cached indices."""
        if chapter_id:
            cls._index_cache.pop(chapter_id, None)
        else:
            cls._index_cache.clear()

    @classmethod
    async def retrieve(
        cls,
        chapter_id: str,
        query: str,
        top_k: int = 5,
        similarity_cutoff: float = 0.5,
    ) -> tuple[str, list[str]]:
        """
        Retrieve relevant NCERT chunks from ChromaDB for a query.

        Returns:
            (context_text, image_ids_found_in_retrieved_chunks)
        """
        index = cls.get_index(chapter_id)
        # Retrieve exactly top_k nodes directly (no wasteful 2x retrieval)
        retriever = index.as_retriever(similarity_top_k=top_k)
        nodes = retriever.retrieve(query)

        # Apply similarity cutoff filter
        if similarity_cutoff > 0:
            nodes = [
                node for node in nodes
                if node.score is None or node.score >= similarity_cutoff
            ]

        context_parts: list[str] = []
        all_image_ids: list[str] = []

        for node in nodes:
            page_num = node.metadata.get("page_number", "?")
            image_ids = node.metadata.get("image_ids", [])
            if isinstance(image_ids, list):
                all_image_ids.extend(image_ids)
            context_parts.append(f"[NCERT Page {page_num}]\n{node.get_content()}")

        context = "\n\n---\n\n".join(context_parts) if context_parts else "No relevant content found."

        logger.debug(
            f"Retrieved {len(nodes)} chunks for '{query[:60]}...' "
            f"from {chapter_id}"
        )
        return context, list(set(all_image_ids))
