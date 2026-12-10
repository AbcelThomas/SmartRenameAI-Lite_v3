"""Coordinates scanning, hashing, and SQLite indexing without file mutations."""

from dataclasses import dataclass
from pathlib import Path

from database import DatabaseManager
from database.models import FileRecord

from .hasher import calculate_sha256
from .scanner import FileScanner


@dataclass(frozen=True)
class InventoryResult:
    """Summary of one inventory run."""

    files_seen: int
    files_indexed: int
    duplicate_pairs: tuple[tuple[int, int], ...]
    errors: tuple[str, ...]


class InventoryService:
    """Build or refresh the database inventory for a selected folder."""

    def __init__(
        self,
        database: DatabaseManager,
        scanner: FileScanner | None = None,
    ) -> None:
        self.database = database
        self.scanner = scanner or FileScanner()

    def index_folder(
        self,
        folder: str | Path,
        *,
        recursive: bool = True,
    ) -> InventoryResult:
        """Scan and hash files, then persist metadata and duplicate links.

        Files are only read. No rename, move, trash, or delete operation is
        performed. Files that cannot be hashed are reported and skipped.
        """
        scanned = self.scanner.scan(folder, recursive=recursive)
        errors = list(self.scanner.errors)
        indexed: list[FileRecord] = []

        for item in scanned:
            try:
                digest = calculate_sha256(item.path)
                existing = self.database.get_file_by_path(str(item.path))

                if existing is None:
                    file_id = self.database.add_file(
                        original_name=item.name,
                        original_path=str(item.path),
                        current_path=str(item.path),
                        sha256=digest,
                        size_bytes=item.size_bytes,
                    )
                else:
                    file_id = existing.id
                    self.database.update_file(
                        file_id,
                        sha256=digest,
                        size_bytes=item.size_bytes,
                    )

                record = self.database.get_file(file_id)
                if record is not None:
                    indexed.append(record)
                else:
                    errors.append(f"{item.path}: database record disappeared")
            except (OSError, ValueError, KeyError) as exc:
                errors.append(f"{item.path}: {exc}")

        existing_pairs = {
            (item.original_file_id, item.duplicate_file_id)
            for item in self.database.list_duplicates()
        }
        first_by_hash: dict[str, FileRecord] = {}
        new_pairs: list[tuple[int, int]] = []

        for record in indexed:
            if not record.sha256:
                continue
            original = first_by_hash.get(record.sha256)
            if original is None:
                first_by_hash[record.sha256] = record
                continue

            pair = (original.id, record.id)
            if pair not in existing_pairs:
                try:
                    self.database.record_duplicate(
                        original_file_id=original.id,
                        duplicate_file_id=record.id,
                        sha256=record.sha256,
                    )
                    existing_pairs.add(pair)
                    new_pairs.append(pair)
                except Exception as exc:
                    errors.append(
                        f"Duplicate relationship {pair[0]}->{pair[1]}: {exc}"
                    )

        return InventoryResult(
            files_seen=len(scanned),
            files_indexed=len(indexed),
            duplicate_pairs=tuple(new_pairs),
            errors=tuple(errors),
        )
