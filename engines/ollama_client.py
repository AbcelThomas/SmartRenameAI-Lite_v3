"""Small shared client for the local Ollama chat API."""

import json
import urllib.request

from config import OLLAMA_URL

_BASE_URL = OLLAMA_URL.rsplit("/api/", 1)[0]


def list_installed(timeout: float = 1.5) -> set[str] | None:
    """Names of models installed in Ollama, or None if Ollama cannot be reached."""
    try:
        with urllib.request.urlopen(f"{_BASE_URL}/api/tags", timeout=timeout) as response:
            data = json.loads(response.read())
    except (OSError, ValueError):
        return None
    return {entry["name"] for entry in data.get("models", []) if "name" in entry}


def is_installed(tag: str, installed: set[str] | None) -> bool | None:
    """True/False if known; None when the installed list is unavailable."""
    if installed is None:
        return None
    if tag in installed or f"{tag}:latest" in installed:
        return True
    if ":" not in tag:
        return any(name.split(":")[0] == tag for name in installed)
    return False


def fetch_capabilities(tag: str, timeout: float = 3.0) -> set[str] | None:
    """Capabilities Ollama reports for a model (e.g. {'completion', 'vision'}), or None."""
    request = urllib.request.Request(
        f"{_BASE_URL}/api/show",
        data=json.dumps({"model": tag}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read())
    except (OSError, ValueError):
        return None
    capabilities = data.get("capabilities")
    return set(capabilities) if isinstance(capabilities, list) else None


def chat_json(model: str, system: str, user: str, image_b64: str | None = None) -> dict:
    """Send a non-streaming chat request and return its JSON response."""
    message: dict[str, object] = {"role": "user", "content": user}
    if image_b64:
        message["images"] = [image_b64]

    payload = {
        "model": model,
        "stream": False,
        "format": "json",
        # Several newer models (Qwen3.5, Gemma 4, ...) reason before answering by default.
        # Naming needs a short JSON reply, so ask for no thinking; models without a
        # thinking mode ignore the flag.
        "think": False,
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": system},
            message,
        ],
    }

    request = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )

    with urllib.request.urlopen(request, timeout=600) as response:
        content = json.loads(response.read())["message"]["content"]

    try:
        result = json.loads(content)
        return result if isinstance(result, dict) else {"raw": content}
    except json.JSONDecodeError:
        return {"raw": content}
