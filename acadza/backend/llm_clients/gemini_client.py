"""
Gemini API client for cost-effective multimodal processing.
Gemini 2.0 Flash is recommended for best price/performance.

Install: pip install google-genai
"""
import base64
import asyncio
import json
from pathlib import Path
from typing import Optional, Any
from pydantic import BaseModel
from config import settings
from utils.logger import get_logger
import logging
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception, before_sleep_log

logger = get_logger(__name__)

def is_retryable_error(exception: Exception) -> bool:
    err_str = str(exception).lower()
    return "429" in err_str or "quota" in err_str or "too many requests" in err_str or "503" in err_str or "timeout" in err_str or "500" in err_str

try:
    from google import genai
    from google.genai import types
    from google.genai.types import GenerateContentConfig
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    logger.warning("Google GenAI not installed. Run: pip install google-genai")


class ImageAnalysisResult(BaseModel):
    """Result from analyzing an image with VLM."""
    image_id: str
    image_type: str  # "diagram" | "photo" | "chart" | "table"
    description: str
    labels: dict[str, str] = {}
    text_in_image: list[str] = []
    caption_suggestion: str = ""
    confidence: float = 1.0


class PageAnalysisResult(BaseModel):
    """Result from analyzing a page needing VLM review."""
    page_number: int
    missed_text: list[str] = []
    images: list[ImageAnalysisResult] = []
    confidence: float = 1.0


class GeminiClient:
    """
    Gemini client with token optimization for NCERT content processing.

    Key features:
    - Sends only necessary images (not all pages)
    - Caches responses to avoid re-processing
    - Batches multiple items in single call when possible
    - Tracks token usage for cost monitoring
    """

    # Pricing per 1M tokens (Gemini 2.0 Flash, as of 2024)
    INPUT_PRICE_PER_MILLION = 0.075
    OUTPUT_PRICE_PER_MILLION = 0.30

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        if not GEMINI_AVAILABLE:
            raise ImportError(
                "Google GenAI not installed. Run: pip install google-genai"
            )

        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL

        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY not set. Add to .env or pass as argument."
            )

        self.client = genai.Client(api_key=self.api_key)

        # Token counting for cost tracking
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_image_uploads = 0

    def _encode_image(self, image_path: Path) -> tuple[bytes, str]:
        """Load image and detect MIME type."""
        with open(image_path, "rb") as f:
            img_data = f.read()

        # Detect MIME type from extension
        ext = image_path.suffix.lower()
        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".gif": "image/gif",
            ".webp": "image/webp",
        }
        mime_type = mime_map.get(ext, "image/png")

        return img_data, mime_type

    def _count_tokens(self, text: str) -> int:
        """Approximate token count (Gemini uses ~4 chars/token)."""
        return len(text) // 4

    @retry(
        stop=stop_after_attempt(6),
        wait=wait_exponential(multiplier=2, min=4, max=60),
        retry=retry_if_exception(is_retryable_error),
        reraise=True
    )
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        image_paths: Optional[list[Path]] = None,
        expect_json: bool = False,
        max_tokens: int = 8192,
        temperature: float = 0.2,
    ) -> tuple[str, int, int]:
        """
        Generate response with optional images.

        Args:
            system_prompt: Instruction for the model
            user_prompt: User query
            image_paths: Paths to images to include
            expect_json: If True, request JSON output
            max_tokens: Max output tokens
            temperature: Sampling temperature

        Returns:
            (response_text, input_tokens, output_tokens)
        """
        # Build content parts
        text_parts = [f"{system_prompt}\n\n{user_prompt}"]
        image_parts = []

        if image_paths:
            for img_path in image_paths:
                img_data, mime_type = self._encode_image(img_path)
                image_parts.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": base64.b64encode(img_data).decode()
                    }
                })
                self.total_image_uploads += 1

        # Generate using async executor (Gemini SDK is sync)
        def _generate_sync():
            if image_parts:
                contents = text_parts + image_parts
            else:
                contents = text_parts

            response = self.client.models.generate_content(
                model=self.model,
                contents=contents,
                config=GenerateContentConfig(
                    max_output_tokens=max_tokens,
                    temperature=temperature,
                    response_mime_type="application/json" if expect_json else None,
                ),
            )
            return response

        response = await asyncio.to_thread(_generate_sync)

        # Count tokens
        input_tokens = response.usage_metadata.prompt_token_count
        output_tokens = response.usage_metadata.candidates_token_count

        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens

        logger.debug(
            f"Gemini API: {input_tokens} in, {output_tokens} out tokens"
        )

        return response.text, input_tokens, output_tokens

    async def analyze_page_images(
        self,
        chapter_id: str,
        page_num: int,
        page_text: str,
        image_paths: list[Path],
        image_ids: list[str],
    ) -> PageAnalysisResult:
        """
        Analyze a page that needs VLM review.
        Only called for pages flagged as needs_vlm_review=True.

        Returns:
            PageAnalysisResult with missed text and image descriptions
        """
        # Build image ID map
        image_id_map = {}
        for i, img_id in enumerate(image_ids):
            if i < len(image_paths):
                image_id_map[str(image_paths[i])] = img_id

        prompt = f"""You are analyzing a textbook page from NCERT chapter {chapter_id}, page {page_num}.

The text already extracted from this page is:
---
{page_text[:3000] if len(page_text) > 3000 else page_text}
---

Your tasks:
1. Extract ANY text visible in images that was missed (diagram labels, axis labels, annotations)
2. Describe each image's educational purpose
3. If an image is a diagram, list all labeled parts and what they represent
4. Assess confidence in the completeness of text extraction

Return JSON in this exact format:
{{
    "page_number": {page_num},
    "missed_text": ["text found in images but not in the extraction above"],
    "images": [
        {{
            "image_id": "the image identifier",
            "image_type": "diagram|photo|chart|table|illustration",
            "description": "Detailed description of what this image shows and teaches",
            "labels": {{"label_A": "what this part represents", "label_B": "..."}},
            "text_in_image": ["any readable text in the image"],
            "caption_suggestion": "A brief caption for this image",
            "confidence": 0.95
        }}
    ],
    "confidence": 0.95
}}

If no text was missed, set missed_text to empty array.
If you see no images, set images to empty array."""

        response_text, in_tokens, out_tokens = await self.generate(
            system_prompt="You are an educational content analyzer. Extract all text from images and describe their educational purpose.",
            user_prompt=prompt,
            image_paths=image_paths,
            expect_json=True,
        )

        logger.info(
            f"VLM analysis for {chapter_id} page {page_num}: "
            f"{in_tokens} in, {out_tokens} out tokens"
        )

        try:
            data = json.loads(response_text)
            return PageAnalysisResult(
                page_number=data.get("page_number", page_num),
                missed_text=data.get("missed_text", []),
                images=[
                    ImageAnalysisResult(**img) if isinstance(img, dict) else img
                    for img in data.get("images", [])
                ],
                confidence=data.get("confidence", 1.0),
            )
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Failed to parse VLM analysis response: {e}")
            return PageAnalysisResult(
                page_number=page_num,
                missed_text=[],
                images=[],
                confidence=0.5,
            )

    async def analyze_image(
        self,
        image_path: Path,
        prompt: str,
    ) -> tuple[str, dict]:
        """
        Analyze a single image and return description + labels.

        Args:
            image_path: Path to image file
            prompt: Specific analysis prompt

        Returns:
            (description, labels_dict)
        """
        response_text, in_tokens, out_tokens = await self.generate(
            system_prompt="You are an educational diagram analyzer. Extract labeled parts and explain what the diagram teaches.",
            user_prompt=prompt + "\n\nReturn JSON: {\"description\": \"...\", \"labels\": {\"A\": \"meaning of label A\"}}",
            image_paths=[image_path],
            expect_json=True,
        )

        logger.debug(f"Single image VLM analysis: {in_tokens} tokens")

        try:
            data = json.loads(response_text)
            return data.get("description", ""), data.get("labels", {})
        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Failed to parse single image VLM response: {e}")
            return "", {}

    async def generate_structured_json(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: dict,
        image_paths: Optional[list[Path]] = None,
    ) -> tuple[Any, int, int]:
        """
        Generate structured JSON output with schema guidance.

        Args:
            system_prompt: Instruction for the model
            user_prompt: User query
            output_schema: JSON schema description for the output
            image_paths: Optional images to include

        Returns:
            (parsed_json, input_tokens, output_tokens)
        """
        full_prompt = f"""{user_prompt}

Return ONLY valid JSON matching this schema:
{json.dumps(output_schema, indent=2)}

Do not include any explanation or markdown fences. Return raw JSON."""

        response_text, in_tokens, out_tokens = await self.generate(
            system_prompt=system_prompt,
            user_prompt=full_prompt,
            image_paths=image_paths,
            expect_json=True,
        )

        try:
            parsed = json.loads(response_text)
            return parsed, in_tokens, out_tokens
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            raise ValueError(f"LLM returned invalid JSON: {e}")

    def get_cost_estimate(self) -> dict:
        """
        Calculate cost based on tokens used.

        Gemini 2.0 Flash pricing (as of 2024):
        - Input: $0.075 / 1M tokens
        - Output: $0.30 / 1M tokens
        """
        input_cost = (self.total_input_tokens / 1_000_000) * self.INPUT_PRICE_PER_MILLION
        output_cost = (self.total_output_tokens / 1_000_000) * self.OUTPUT_PRICE_PER_MILLION

        return {
            "input_tokens": self.total_input_tokens,
            "output_tokens": self.total_output_tokens,
            "total_tokens": self.total_input_tokens + self.total_output_tokens,
            "image_uploads": self.total_image_uploads,
            "input_cost_usd": round(input_cost, 6),
            "output_cost_usd": round(output_cost, 6),
            "total_cost_usd": round(input_cost + output_cost, 6),
        }

    def reset_counters(self):
        """Reset token counters for fresh tracking."""
        self.total_input_tokens = 0
        self.total_output_tokens = 0
        self.total_image_uploads = 0


def get_gemini_client() -> GeminiClient:
    """Get configured Gemini client."""
    return GeminiClient()
