import json
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from config import settings
from utils.logger import get_logger
from utils.validators import strip_json_fences

logger = get_logger(__name__)

# Shared HTTP client with connection pooling for Ollama requests
# Limits concurrent connections to avoid overwhelming local Ollama instance
_http_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    """Return cached async client with connection pooling."""
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(
            base_url=settings.OLLAMA_BASE_URL,
            timeout=300.0,
            limits=httpx.Limits(
                max_keepalive_connections=10,
                max_connections=20,
                keepalive_expiry=30.0,
            ),
        )
    return _http_client


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=20))
async def call_qwen(
    system_prompt: str,
    user_prompt: str,
    expect_json: bool = False,
) -> str:
    """
    Central Ollama caller — ALL pipeline stages go through here.
    Uses qwen3:8b via Ollama's /api/chat endpoint.
    5-minute timeout for slow M2 inference.
    Strips markdown fences when expect_json=True.
    Uses shared HTTP client with connection pooling for efficiency.
    """
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    payload: dict = {
        "model": settings.OLLAMA_MODEL_GENERATION,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": settings.OLLAMA_TEMPERATURE,
            "num_predict": settings.OLLAMA_MAX_TOKENS,
        },
    }

    if expect_json:
        payload["format"] = "json"

    client = get_http_client()
    response = await client.post("/api/chat", json=payload)
    response.raise_for_status()
    result = response.json()
    content: str = result["message"]["content"]

    if expect_json:
        content = strip_json_fences(content)

    return content
