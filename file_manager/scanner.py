"""Safe filesystem scanner; it never modifies files."""

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DEFAULT_EXCLUDED_DIRS = {".git", ".venv", "venv", "__pycache__", "duplicates", "trash"}


@dataclass(frozen=True)
class ScannedFile:
    """Metadata collected for one regular file."""

    path: Path
    name: str
    extension: str
    size_bytes: int
    modified_time: float


class FileScanner:
    """Recursively discover regular files without following symlinks."""

    def __init__(
        self,
        *,
        excluded_dirs: Iterable[str] | None = None,
        include_hidden: bool = True,
    ) -> None:
        names = DEFAULT_EXCLUDED_DIRS if excluded_dirs is None else excluded_dirs
        self.excluded_dirs = {name.casefold() for name in names}
        self.include_hidden = include_hidden
        self.errors: list[str] = []

    def scan(
        self,
        folder: str | Path,
        *,
        recursive: bool = True,
    ) -> list[ScannedFile]:
        """Return files in stable path order; record inaccessible entries."""
        root = Path(folder).expanduser().resolve()
        if not root.exists():
            raise FileNotFoundError(f"Folder does not exist: {root}")
        if not root.is_dir():
            raise NotADirectoryError(f"Not a directory: {root}")

        self.errors = []
        discovered: list[ScannedFile] = []
        pending = [root]

        while pending:
            current = pending.pop()
            try:
                entries = sorted(
                    current.iterdir(),
                    key=lambda item: item.name.casefold(),
                    reverse=True,
                )
            except OSError as exc:
                self.errors.append(f"{current}: {exc}")
                continue

            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir():
                        hidden_ok = self.include_hidden or not entry.name.startswith(".")
                        if recursive and entry.name.casefold() not in self.excluded_dirs and hidden_ok:
                            pending.append(entry)
                        continue
                    if not entry.is_file():
                        continue
                    if not self.include_hidden and entry.name.startswith("."):
                        continue

                    stat = entry.stat()
                    discovered.append(
                        ScannedFile(
                            path=entry,
                            name=entry.name,
                            extension=entry.suffix.lower(),
                            size_bytes=stat.st_size,
                            modified_time=stat.st_mtime,
                        )
                    )
                except OSError as exc:
                    self.errors.append(f"{entry}: {exc}")

        return sorted(discovered, key=lambda item: str(item.path).casefold())
