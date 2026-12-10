"""Recover operations that were interrupted mid-execution.

The executor writes ``in_progress`` before touching the filesystem and only
writes ``completed`` afterwards. A crash, power loss, or killed process can
therefore leave an ``in_progress`` row. This service inspects the real
filesystem state and settles each row truthfully. It never overwrites or
deletes user data: the only deletion it performs removes the old *name* of a
file whose new hard link already references identical data.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from database import DatabaseManager
from file_manager.hasher import calculate_sha256

from .executor import _FILE_STATUSES


@dataclass(frozen=True)
class RecoveryAction:
    operation_id: int
    outcome: str  # completed | failed | needs_review
    detail: str


class RecoveryService:
    def __init__(self, database: DatabaseManager):
        self.database = database

    def find_interrupted(self):
        return [
            op for op in self.database.list_operations()
            if op.operation_status == "in_progress"
        ]

    def recover(self) -> list[RecoveryAction]:
        return [self._settle(op) for op in self.find_interrupted()]

    # ------------------------------------------------------------------
    def _settle(self, op) -> RecoveryAction:
        if not op.old_path or not op.new_path:
            return self._fail(op.id, "Operation has no recorded paths.")

        source, destination = Path(op.old_path), Path(op.new_path)
        src_exists = os.path.lexists(source)
        dst_exists = os.path.lexists(destination)

        if not src_exists and dst_exists:
            return self._complete(op, destination, "Move had finished; database updated.")

        if src_exists and not dst_exists:
            return self._fail(op.id, "Interrupted before any filesystem change; file untouched.")

        if src_exists and dst_exists:
            try:
                same = os.path.samefile(source, destination)
            except OSError:
                same = False
            if same:
                # Hard link created but the old name was not yet removed.
                # Finish the approved operation forward.
                source.unlink()
                return self._complete(op, destination, "Removed leftover old name; move completed.")
            return self._review(
                op.id,
                "Source and destination are different files; manual review required.",
            )

        return self._review(op.id, "Neither path exists; manual review required.")

    def _complete(self, op, destination: Path, detail: str) -> RecoveryAction:
        if op.file_id is not None:
            record = self.database.get_file(op.file_id)
            if record is not None:
                if record.sha256:
                    try:
                        if calculate_sha256(destination) != record.sha256:
                            detail += " WARNING: content hash differs from the indexed hash."
                    except OSError as exc:
                        detail += f" (could not verify hash: {exc})"
                self.database.update_file(
                    op.file_id,
                    current_path=str(destination),
                    status=_FILE_STATUSES[op.operation_type],
                )
        self.database.update_operation_status(op.id, "completed")
        return RecoveryAction(op.id, "completed", detail)

    def _fail(self, operation_id: int, detail: str) -> RecoveryAction:
        self.database.update_operation_status(operation_id, "failed", error_message=detail)
        return RecoveryAction(operation_id, "failed", detail)

    def _review(self, operation_id: int, detail: str) -> RecoveryAction:
        # Left in_progress on purpose: a human must look. Reported every run.
        return RecoveryAction(operation_id, "needs_review", detail)
