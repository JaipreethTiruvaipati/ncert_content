from pathlib import Path
import chromadb
from llama_index.core import Document, VectorStoreIndex, StorageContext
from llama_index.core.ingestion import IngestionPipeline
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.extractors import KeywordExtractor
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.llms.ollama import Ollama
from llama_index.vector_stores.chroma import ChromaVectorStore

from scraper.pdf_parser import ChapterRaw
from config import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def build_llama_documents(chapter_raw: ChapterRaw) -> list[Document]:
    """
    Convert ChapterRaw into LlamaIndex Documents — one per page,
    with rich metadata for filtered retrieval.
    """
    documents = []
    for page in chapter_raw.pages:
        if not page.text.strip():
            continue
        metadata = {
            "chapter_id": chapter_raw.chapter_id,
            "page_number": page.page_number,
            "image_ids": page.image_ids,
            "source": "ncert_official",
        }
        doc = Document(
            text=page.text,
            metadata=metadata,
            excluded_embed_metadata_keys=["image_ids"],
            excluded_llm_metadata_keys=[],
        )
        documents.append(doc)
    return documents


async def index_chapter(chapter_raw: ChapterRaw) -> None:
    """
    Build and persist a ChromaDB index for a chapter using LlamaIndex
    IngestionPipeline with chunking, keyword extraction, and Ollama embeddings.
    Skips re-indexing if the collection already exists.
    """
    collection_name = chapter_raw.chapter_id
    chroma_path = Path(settings.CHROMA_PATH)
    chroma_path.mkdir(parents=True, exist_ok=True)

    chroma_client = chromadb.PersistentClient(path=str(chroma_path))
    existing_names = [c.name for c in chroma_client.list_collections()]

    if collection_name in existing_names:
        logger.info(f"Index already exists for {collection_name} — skipping")
        return

    logger.info(f"Building RAG index for {collection_name}...")

    embed_model = OllamaEmbedding(
        model_name=settings.OLLAMA_MODEL_EMBEDDING,
        base_url=settings.OLLAMA_BASE_URL,
    )
    llm = Ollama(
        model=settings.OLLAMA_MODEL_GENERATION,
        base_url=settings.OLLAMA_BASE_URL,
        temperature=0.1,
        request_timeout=180.0,
    )

    chroma_collection = chroma_client.get_or_create_collection(collection_name)
    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_ctx = StorageContext.from_defaults(vector_store=vector_store)

    documents = build_llama_documents(chapter_raw)

    pipeline = IngestionPipeline(
        transformations=[
            SentenceSplitter(
                chunk_size=512,
                chunk_overlap=50,
            ),
            KeywordExtractor(llm=llm, keywords=10),
            embed_model,
        ],
        vector_store=vector_store,
    )

    nodes = await pipeline.arun(documents=documents, show_progress=True)
    logger.info(f"Indexed {len(nodes)} nodes for {collection_name}")
