"""Turn extracted file content into a concise description."""

from pathlib import Path

from config import SUMMARY_PROMPT
from engines.image_engine import load_image_b64
from engines.ollama_client import chat_json


_last_raw_response: dict = {}


def get_summary(model: str, digest: str, image_path: Path | None = None) -> str:
    user_prompt = (
        "This is an image or screenshot. Read any visible text and describe what it shows."
        if image_path else f"File content:\n\n{digest}"
    )
    image_data = load_image_b64(image_path) if image_path else None

    global _last_raw_response
    response = chat_json(model, SUMMARY_PROMPT, user_prompt, image_data)
    _last_raw_response = response
    return str(response.get("summary") or response.get("raw") or "").strip()


def get_last_raw_response() -> dict:
    """Expose the last summary response for diagnostics."""
    return _last_raw_response.copy()
