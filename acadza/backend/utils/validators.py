import json
import re
from typing import Any
from pydantic import BaseModel, ValidationError
from utils.logger import get_logger

logger = get_logger(__name__)


def strip_json_fences(raw: str) -> str:
    """Remove markdown code fences that LLMs often wrap JSON in."""
    raw = raw.strip()
    # Remove ```json ... ``` or ``` ... ```
    if raw.startswith("```"):
        lines = raw.split("\n")
        # Remove first line (```json or ```) and last line (```)
        if lines[-1].strip() == "```":
            lines = lines[1:-1]
        else:
            lines = lines[1:]
        raw = "\n".join(lines)
    return raw.strip()


def parse_llm_json(raw: str) -> Any:
    """Parse JSON from an LLM response, stripping any markdown fences."""
    cleaned = strip_json_fences(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        # Try to extract JSON object/array with regex as fallback
        match = re.search(r'(\{.*\}|\[.*\])', cleaned, re.DOTALL)
        if match:
            return json.loads(match.group(1))
        raise ValueError(f"Could not parse JSON from LLM output: {e}\nRaw: {raw[:300]}")


def validate_llm_output(raw: str, model: type[BaseModel]) -> BaseModel:
    """
    Parse JSON from LLM response and validate against a Pydantic model.
    Raises ValueError with a helpful message on failure.
    """
    data = parse_llm_json(raw)
    try:
        return model(**data) if isinstance(data, dict) else model.model_validate(data)
    except ValidationError as e:
        logger.warning("LLM output failed Pydantic validation", errors=str(e), raw=raw[:300])
        raise ValueError(f"LLM output validation failed: {e}")
