"""Deterministic cleanup and filename validation.

Everything a model returns is untrusted. ``clean_name`` reduces it to
lowercase ``[a-z0-9_]`` tokens, so a filename can never contain a path
separator, ``..`` or other special characters.
"""

import os
import re
from pathlib import Path
from typing import Iterable

from config import GENERIC_WORDS, MAX_WORDS, MIN_WORDS, STOPWORDS

# Hard ceiling for the stem (extension excluded). Keeps full paths short enough
# for Windows, even with a collision suffix appended.
MAX_STEM_CHARS = 80

# Device names Windows refuses as filenames regardless of extension.
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul"} | {
    f"{prefix}{number}" for prefix in ("com", "lpt") for number in range(1, 10)
}


def clean_name(name: str, source_text: str, extension: str = "", cap: bool = True) -> str:
    """Sanitize a model suggestion and make it concise without blind truncation."""
    name = str(name).lower().strip()
    # Remove a mistakenly included extension, then normalize punctuation.
    name = re.sub(r"\.[a-z0-9]{1,8}$", "", name)
    name = re.sub(r"[^a-z0-9]+", "_", name).strip("_")

    # Keep numbers only when they are supported by the source description.
    source_numbers = {
        number.lstrip("0") or "0" for number in re.findall(r"\d+", source_text)
    }

    tokens: list[str] = []
    for token in name.split("_"):
        if not token:
            continue
        if token.isdigit() and (token.lstrip("0") or "0") not in source_numbers:
            continue
        if token in STOPWORDS:
            continue
        # Avoid repeated adjacent words such as "flower_flower".
        if not tokens or tokens[-1] != token:
            tokens.append(token)

    # Generic words ("file", "script", ...) are dropped only while the name stays
    # descriptive. "file_organizer" must not collapse into the single word
    # "organizer" just because "file" is on the generic list.
    specific = [token for token in tokens if token not in GENERIC_WORDS]
    if len(specific) >= MIN_WORDS:
        tokens = specific
    elif not specific:
        tokens = []  # nothing but generic words: no reliable name
    # else: keep the generic word(s) so the name still has MIN_WORDS words

    # The caller requests an AI shorten pass first; this cap is the final
    # deterministic safety net.
    if cap:
        tokens = tokens[:MAX_WORDS]

    return enforce_filename_limits("_".join(tokens))


def enforce_filename_limits(stem: str) -> str:
    """Apply length and platform constraints to an already-clean stem."""
    if len(stem) > MAX_STEM_CHARS:
        stem = stem[:MAX_STEM_CHARS].rsplit("_", 1)[0] or stem[:MAX_STEM_CHARS]
    if stem in _WINDOWS_RESERVED:
        stem = f"{stem}_item"
    return stem


def unique_filename(
    name: str,
    extension: str,
    used: set[str],
    directory: str | Path | None = None,
    reserved: Iterable[str] = (),
) -> str:
    """Return a filename unique within this batch *and* on disk.

    ``used`` tracks names already handed out in the current batch. When
    ``directory`` is given, names that already exist there are avoided too.
    Comparison is case-insensitive so the result is safe on Windows and macOS.
    """
    taken = {item.casefold() for item in used} | {item.casefold() for item in reserved}
    folder = Path(directory) if directory is not None else None

    def is_taken(candidate: str) -> bool:
        if candidate.casefold() in taken:
            return True
        return folder is not None and os.path.lexists(folder / candidate)

    candidate = name
    counter = 2
    while is_taken(candidate + extension):
        candidate = f"{name}_{counter}"
        counter += 1
    used.add(candidate + extension)
    return candidate + extension
