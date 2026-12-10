"""Catalogue of the local Ollama models SmartRenameAI Lite offers.

The user picks a model by key (``gemma4-e4b``), by Ollama tag, or by label.
Any other string is treated as a custom Ollama tag, so the app still works with
models that are not listed here.
"""

from dataclasses import dataclass
from typing import Callable

from engines.ollama_client import fetch_capabilities, is_installed
from intelligence.naming import NamingSettings

CapabilityProbe = Callable[[str], "set[str] | None"]


@dataclass(frozen=True)
class ModelSpec:
    key: str            # short id used by the CLI and GUI
    label: str          # shown to the user
    tag: str            # exact Ollama model tag ("ollama pull <tag>")
    vision: bool | None  # can read images? None = unknown (custom tag)
    note: str = ""


MODELS: tuple[ModelSpec, ...] = (
    ModelSpec(
        "qwen25-coder", "Qwen2.5-Coder 3B", "qwen2.5-coder:3b", False,
        "Text and code only. Qwen2.5-Coder has no 4B build (sizes: 0.5, 1.5, 3, 7, 14, 32B); "
        "3B is the closest. Use tag qwen2.5-coder:7b for more accuracy."),
    ModelSpec(
        "qwen35-4b", "Qwen3.5 4B", "qwen3.5:4b", True,
        "Multimodal. Tag assumed: confirm it exists with `ollama pull qwen3.5:4b`."),
    ModelSpec(
        "gemma4-e4b", "Gemma 4 E4B", "gemma4:e4b", True,
        "Multimodal. Tag assumed: confirm it exists with `ollama pull gemma4:e4b`."),
    ModelSpec(
        "phi4-mini", "Phi-4 Mini", "phi4-mini", False,
        "Text only (about 3.8B parameters)."),
    ModelSpec(
        "qwen25vl-7b", "Qwen2.5-VL 7B", "qwen2.5vl:7b", True,
        "Vision-language model; the most dependable choice for images and screenshots."),
)

DEFAULT_MODEL_KEY = "qwen25vl-7b"
DEFAULT_VISION_TAG = "qwen2.5vl:7b"  # fallback for images when the chosen model is text-only
IMAGE_AUTO, IMAGE_OFF = "auto", "off"


def find_model(name: str) -> ModelSpec:
    """Resolve a key, tag or label; unknown names become a custom Ollama tag."""
    wanted = name.strip().lower()
    for spec in MODELS:
        if wanted in {spec.key.lower(), spec.tag.lower(), spec.label.lower()}:
            return spec
    return ModelSpec(name.strip(), name.strip(), name.strip(), None, "Custom Ollama tag.")


def vision_models() -> list[ModelSpec]:
    return [spec for spec in MODELS if spec.vision]


def supports_vision(spec: ModelSpec, probe: CapabilityProbe = fetch_capabilities) -> bool:
    """Ask Ollama first (most accurate), fall back to the catalogue flag."""
    capabilities = probe(spec.tag)
    if capabilities is not None:
        return "vision" in capabilities
    return bool(spec.vision)


def settings_for(
    model: str = DEFAULT_MODEL_KEY,
    image_model: str = IMAGE_AUTO,
    code_model: str | None = None,
    *,
    one_step: bool = False,
    use_ocr: bool = False,
    probe: CapabilityProbe = fetch_capabilities,
) -> NamingSettings:
    """Turn the user's choices into concrete Ollama tags.

    image_model: "auto" uses the main model if it can see images, otherwise
    Qwen2.5-VL 7B; "off" skips images; anything else is looked up as a model.
    """
    spec = find_model(model)
    choice = (image_model or "").strip()
    if choice.lower() in {"", IMAGE_OFF, "none"}:
        vision_tag = ""
    elif choice.lower() == IMAGE_AUTO:
        vision_tag = spec.tag if supports_vision(spec, probe) else DEFAULT_VISION_TAG
    else:
        vision_tag = find_model(choice).tag
    return NamingSettings(
        model=spec.tag,
        code_model=find_model(code_model).tag if code_model else None,
        vision_model=vision_tag,
        one_step=one_step,
        use_ocr=use_ocr,
    )


def missing_models(settings: NamingSettings, installed: set[str] | None) -> list[str]:
    """Tags the chosen settings need for text/code that Ollama does not have."""
    needed = [tag for tag in (settings.model, settings.code_model) if tag]
    return [tag for tag in needed if is_installed(tag, installed) is False]


def describe_models(installed: set[str] | None) -> str:
    lines = [f"{'KEY':<14}{'OLLAMA TAG':<20}{'IMAGES':<8}INSTALLED"]
    for spec in MODELS:
        state = {True: "yes", False: "no", None: "unknown"}[is_installed(spec.tag, installed)]
        lines.append(f"{spec.key:<14}{spec.tag:<20}{'yes' if spec.vision else 'no':<8}{state}")
        lines.append(f"{'':<14}{spec.note}")
    lines.append("\nAny other value is used as a raw Ollama tag, e.g. --model llama3.2:3b")
    return "\n".join(lines)
