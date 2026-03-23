from pydantic_settings import BaseSettings
from pydantic import Field
from pathlib import Path
from functools import lru_cache


class Settings(BaseSettings):
    # Ollama / AI
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL_GENERATION: str = "qwen2.5:7b"
    OLLAMA_MODEL_EMBEDDING: str = "nomic-embed-text"
    OLLAMA_TEMPERATURE: float = 0.2
    OLLAMA_MAX_TOKENS: int = 4096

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
    ALLOWED_ORIGINS: str = "http://localhost:3000"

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
