"""Execute approved file operations without overwriting existing files.

The first executor deliberately uses same-volume hard links for atomic,
no-overwrite moves. Cross-volume moves are rejected safely; copy-based
cross-volume support will be added only with a separately tested protocol.
"""

import errno
import os
from pathlib import Path

from database import DatabaseManager
from database.models import OperationRecord
from file_manager.hasher import calculate_sha256


_FILE_STATUSES = {
    "rename": "renamed",
    "move": "moved",
    "duplicate_move": "duplicate",
    "trash_move": "trashed",
    "restore": "moved",
}


def _hard_links_unsupported(error: OSError) -> bool:
    """True when a filesystem (exFAT, FAT32, some network shares) has no hard links.

    Cross-volume failures (EXDEV) are deliberately NOT treated this way: those
    stay rejected rather than silently degrading to a copy.
    """
    if getattr(error, "winerror", None) in (1, 50):  # INVALID_FUNCTION, NOT_SUPPORTED
        return True
    return error.errno in {
        errno.EPERM,
        errno.ENOSYS,
        getattr(errno, "ENOTSUP", errno.EPERM),
        getattr(errno, "EOPNOTSUPP", errno.EPERM),
    }


class SafeFileExecutor:
    """Execute one approved operation with a no-overwrite filesystem step."""

    def __init__(self, database: DatabaseManager):
        self.database = database

    def execute(self, operation_id: int) -> OperationRecord:
        """Execute an approved, planned operation and return its final record.

        This implementation supports regular files on the same filesystem.
        It never overwrites a destination. A crash after the filesystem move
        but before the database commit leaves the operation in_progress for
        explicit recovery rather than falsely reporting completion.
        """
        operation = self.database.get_operation(operation_id)
        if operation is None:
            raise KeyError(f"Operation {operation_id} does not exist.")

        if operation.approval_status != "approved":
            raise PermissionError("The operation has not been approved.")

        if operation.operation_status != "planned":
            raise ValueError("Only approved, planned operations can execute.")

        if not operation.old_path or not operation.new_path:
            raise ValueError("The operation is missing a source or destination.")

        source = Path(operation.old_path)
        destination = Path(operation.new_path)

        if operation.operation_type == "duplicate_move":
            # Approved by the user; the quarantine folder is created on demand.
            destination.parent.mkdir(parents=False, exist_ok=True)

        self._validate_paths(source, destination)

        file_record = None
        if operation.file_id is not None:
            file_record = self.database.get_file(operation.file_id)
            if file_record is None:
                raise KeyError(
                    f"File record {operation.file_id} does not exist."
                )
            if Path(file_record.current_path) != source:
                raise ValueError(
                    "The source no longer matches the file's tracked location."
                )
            if file_record.sha256:
                current_hash = calculate_sha256(source)
                if current_hash != file_record.sha256:
                    raise ValueError(
                        "The source file changed after it was indexed; "
                        "re-index it before executing this operation."
                    )

        # Persist intent before touching the filesystem.
        self.database.update_operation_status(operation_id, "in_progress")

        destination_created = False
        try:
            renamed_directly = False
            try:
                # os.link creates the destination atomically and fails if it exists.
                # It also fails across filesystems; that limitation is intentional.
                os.link(source, destination)
                destination_created = True
            except OSError as link_error:
                if not _hard_links_unsupported(link_error):
                    raise
                # Same-volume filesystem without hard links (e.g. exFAT USB
                # drive). Re-check, then use a plain same-volume rename.
                if os.path.lexists(destination):
                    raise FileExistsError(
                        f"Destination already exists; refusing to overwrite: "
                        f"{destination}"
                    ) from link_error
                os.rename(source, destination)
                renamed_directly = True

            if not renamed_directly:
                if not os.path.samefile(source, destination):
                    raise RuntimeError(
                        "The destination does not reference the original file."
                    )
                source.unlink()

        except Exception as exc:
            if destination_created:
                try:
                    if source.exists() and os.path.samefile(source, destination):
                        destination.unlink()
                    else:
                        # The original path is no longer safely identifiable.
                        raise RuntimeError(
                            "Could not safely roll back the temporary destination."
                        )
                except Exception as rollback_error:
                    raise RuntimeError(
                        "Execution failed and automatic rollback was unsafe. "
                        "The operation remains in_progress for recovery."
                    ) from rollback_error

            # No filesystem change remains, so this operation can be marked failed.
            self.database.update_operation_status(
                operation_id,
                "failed",
                error_message=str(exc),
            )
            raise

        # If either database write fails here, preserve in_progress for recovery:
        # the filesystem move has already happened and must not be misreported.
        if file_record is not None:
            self.database.update_file(
                file_record.id,
                current_path=str(destination),
                status=_FILE_STATUSES[operation.operation_type],
            )

        self.database.update_operation_status(operation_id, "completed")

        completed = self.database.get_operation(operation_id)
        if completed is None:
            raise RuntimeError(
                "The operation completed but its audit record could not be read."
            )
        return completed

    @staticmethod
    def _validate_paths(source: Path, destination: Path) -> None:
        """Revalidate both paths immediately before execution."""
        if source.is_symlink():
            raise ValueError("Symbolic-link sources are not supported.")
        if not source.exists() or not source.is_file():
            raise FileNotFoundError(
                f"The source is no longer an existing regular file: {source}"
            )
        if not destination.parent.is_dir():
            raise FileNotFoundError(
                f"Destination directory does not exist: {destination.parent}"
            )
        # lexists also detects dangling symlinks, which Path.exists misses.
        if os.path.lexists(destination):
            raise FileExistsError(
                f"Destination already exists; refusing to overwrite: {destination}"
            )
