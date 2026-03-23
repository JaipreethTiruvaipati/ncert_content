from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path
from functools import lru_cache


class Settings(BaseSettings):
    # Embeddings (local - via HuggingFace)
    EMBEDDING_MODEL: str = "BAAI/bge-m3"

    # Cloud LLM (Gemini)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    GEMINI_TEMPERATURE: float = 0.2
    GEMINI_MAX_TOKENS: int = 8192

    # Cost limits
    MAX_COST_PER_CHAPTER: float = 0.50

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./storage/acadza.db"

    # Storage paths
    STORAGE_BASE: str = "./storage"
    CHROMA_PATH: str = "./storage/chroma_db"
    IMAGES_PATH: str = "./storage/images"
    PDF_CACHE_PATH: str = "./storage/cache/pdfs"

    # App
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: str = "http://localhost:3000,http://localhost:3001,http://localhost:3002"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    def ensure_dirs(self) -> None:
        """Create all storage directories if they don't exist."""
        for path_str in [
            self.STORAGE_BASE,
            self.CHROMA_PATH,
            self.IMAGES_PATH,
            self.PDF_CACHE_PATH,
        ]:
            Path(path_str).mkdir(parents=True, exist_ok=True)


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
