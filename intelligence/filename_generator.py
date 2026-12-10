"""Generate balanced filenames from content descriptions."""

from config import NAME_PROMPT, SHORTEN_PROMPT
from engines.ollama_client import chat_json


def get_name(model: str, description: str) -> str:
    response = chat_json(model, NAME_PROMPT, f"Description: {description}")
    return str(response.get("filename") or response.get("raw") or "").strip()


def shorten_name(model: str, name: str) -> str:
    response = chat_json(model, SHORTEN_PROMPT, f"Filename: {name}")
    return str(response.get("filename") or response.get("raw") or "").strip()
