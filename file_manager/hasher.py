"""Streaming SHA-256 utilities for duplicate detection."""

import hashlib
from pathlib import Path

DEFAULT_CHUNK_SIZE = 1024 * 1024


def calculate_sha256(
    file_path: str | Path,
    *,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> str:
    """Calculate SHA-256 without loading the entire file into memory."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")

    path = Path(file_path).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"File does not exist: {path}")
    if not path.is_file():
        raise IsADirectoryError(f"Not a regular file: {path}")

    digest = hashlib.sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()
