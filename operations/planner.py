"""Create approval-gated filesystem operation plans.

The planner only validates paths and writes an audit record to SQLite.
It never renames, moves, copies, or deletes a user file.
"""

from pathlib import Path
from typing import Optional

from database import DatabaseManager
from database.models import OperationRecord


_ALLOWED_OPERATION_TYPES = {
    "rename",
    "move",
    "duplicate_move",
    "trash_move",
    "restore",
}


class OperationPlanner:
    """Validate and persist filesystem operations without executing them."""

    def __init__(self, database: DatabaseManager):
        self.database = database

    def plan(
        self,
        *,
        operation_type: str,
        source_path: str | Path,
        destination_path: str | Path,
        file_id: Optional[int] = None,
    ) -> OperationRecord:
        """Create a pending operation after validating its paths.

        Both paths are normalized to absolute paths. The source must be an
        existing regular file, the destination directory must already exist,
        and the destination must not already exist.

        For a rename, source and destination must share the same parent.
        Supplying file_id additionally verifies that the database currently
        tracks this source path for that record.
        """
        if operation_type not in _ALLOWED_OPERATION_TYPES:
            raise ValueError(
                f"Unsupported operation type: {operation_type}"
            )

        source = self._normalize_source(source_path)
        destination = self._normalize_destination(destination_path)

        if source == destination:
            raise ValueError("Source and destination paths are identical.")

        if operation_type == "rename" and source.parent != destination.parent:
            raise ValueError(
                "A rename must stay in the source file's current directory."
            )

        # A quarantine folder for duplicates may be created at execution time,
        # after approval; every other operation needs an existing directory.
        if operation_type != "duplicate_move" and not destination.parent.is_dir():
            raise FileNotFoundError(
                f"Destination directory does not exist: {destination.parent}"
            )

        if destination.exists():
            raise FileExistsError(
                f"Destination already exists: {destination}"
            )

        if file_id is not None:
            record = self.database.get_file(file_id)
            if record is None:
                raise KeyError(f"File record {file_id} does not exist.")

            tracked_path = Path(record.current_path).expanduser().resolve()
            if tracked_path != source:
                raise ValueError(
                    "The source path does not match the file's tracked location."
                )

        operation_id = self.database.record_operation(
            file_id=file_id,
            operation_type=operation_type,
            old_path=str(source),
            new_path=str(destination),
        )

        operation = self.database.get_operation(operation_id)
        if operation is None:
            raise RuntimeError(
                "The operation was recorded but could not be retrieved."
            )

        return operation

    @staticmethod
    def _normalize_source(path: str | Path) -> Path:
        source = Path(path).expanduser()

        if not source.exists():
            raise FileNotFoundError(f"Source file does not exist: {source}")

        if source.is_symlink():
            raise ValueError("Symbolic links are not supported for file operations.")

        if not source.is_file():
            raise ValueError(f"Source path is not a regular file: {source}")

        return source.resolve(strict=True)

    @staticmethod
    def _normalize_destination(path: str | Path) -> Path:
        destination = Path(path).expanduser()

        if not destination.name or destination.name in {".", ".."}:
            raise ValueError("A destination filename is required.")

        # Resolve the existing parent while allowing the final file not to exist.
        parent = destination.parent.resolve(strict=False)
        return parent / destination.name
