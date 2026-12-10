"""Turn one file into a validated filename suggestion.

This is the single place that knows the extract -> summarize -> name -> clean
sequence, so the command line, the pipeline, and the GUI all behave the same.
Model calls are injectable so the logic can be tested without Ollama.
"""

import time
import urllib.error
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from config import CODE_EXTS, DEFAULT_MODEL, EXAMPLE_NAMES, IMAGE_EXTS, MAX_WORDS
from engines.image_engine import ocr_image
from engines.text_engine import extract_text
from intelligence.analyzer import get_summary
from intelligence.filename_generator import get_name, shorten_name
from intelligence.validator import clean_name


class NamingError(RuntimeError):
    """The model backend failed (as opposed to a file simply being unusable)."""


@dataclass(frozen=True)
class NamingSettings:
    model: str = DEFAULT_MODEL
    code_model: str | None = None
    vision_model: str = DEFAULT_MODEL  # empty string disables image analysis
    one_step: bool = False
    use_ocr: bool = False


@dataclass(frozen=True)
class NamingResult:
    suggestion: str  # stem only, empty if unusable
    summary: str
    elapsed: float
    skip_reason: str = ""  # set when no model call was attempted


def suggest_name(
    path: Path,
    settings: NamingSettings,
    *,
    summarizer: Callable = get_summary,
    namer: Callable = get_name,
    shortener: Callable = shorten_name,
) -> NamingResult:
    extension = path.suffix.lower()
    is_image = extension in IMAGE_EXTS
    source = ""

    if is_image:
        if not settings.vision_model and not settings.use_ocr:
            return NamingResult("", "", 0.0, "image; vision and OCR are both disabled")
    else:
        try:
            source = extract_text(path).strip()
        except Exception as error:
            return NamingResult("", "", 0.0, f"could not read ({error.__class__.__name__})")
        if len(source) < 20:
            return NamingResult("", "", 0.0, "no extractable text or unsupported file type")

    started = time.time()
    try:
        summary, guard = "", source
        name_model = settings.model

        if is_image:
            if settings.use_ocr:
                ocr_text = ocr_image(path)
                if len(ocr_text) >= 20:
                    summary = summarizer(settings.model, "OCR text from image:\n" + ocr_text[:3000])
                    guard = ocr_text
            if not summary.strip() and settings.vision_model:
                summary = summarizer(settings.vision_model, "", path)
                if not summary.strip():
                    time.sleep(3)
                    summary = summarizer(settings.vision_model, "", path)
                guard = summary
                name_model = settings.vision_model
        elif settings.one_step:
            summary = source
        else:
            model = (settings.code_model or settings.model) if extension in CODE_EXTS else settings.model
            summary = summarizer(model, source)

        suggestion = ""
        if len(summary.strip()) >= 10:
            raw_name = namer(name_model, summary)
            suggestion = clean_name(raw_name, guard, extension, cap=False)
            if len(suggestion.split("_")) > MAX_WORDS:
                shortened = clean_name(shortener(name_model, suggestion), guard, extension, cap=True)
                suggestion = shortened or clean_name(raw_name, guard, extension, cap=True)

        if suggestion in EXAMPLE_NAMES:  # model parroted a few-shot example
            suggestion = ""
        return NamingResult(suggestion, summary, time.time() - started)

    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="ignore")
        raise NamingError(f"Ollama returned HTTP {error.code}: {detail}") from error
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as error:
        raise NamingError(f"Cannot reach Ollama ({error}). Is it running?") from error
