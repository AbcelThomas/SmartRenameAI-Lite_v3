"""Read-only database/filesystem consistency checks.

Nothing here modifies the database or any file; it only reports.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from .db_manager import DatabaseManager


@dataclass(frozen=True)
class ConsistencyIssue:
    severity: str  # "error" | "warning"
    kind: str
    detail: str


def check_consistency(
    database: DatabaseManager,
    *,
    verify_hashes: bool = False,
) -> list[ConsistencyIssue]:
    """Return every inconsistency found; an empty list means healthy.

    ``verify_hashes`` re-reads every tracked file, so it is opt-in.
    """
    issues: list[ConsistencyIssue] = []

    connection = database._connect()
    try:
        integrity = [row[0] for row in connection.execute("PRAGMA integrity_check")]
        if integrity != ["ok"]:
            issues.extend(ConsistencyIssue("error", "sqlite_integrity", line) for line in integrity)

        for row in connection.execute("PRAGMA foreign_key_check"):
            issues.append(ConsistencyIssue(
                "error", "foreign_key", f"table {row[0]} row {row[1]} violates a foreign key"))

        for row in connection.execute(
            """
            SELECT d.id, d.sha256, a.sha256 AS a_hash, b.sha256 AS b_hash
            FROM duplicates d
            JOIN files a ON a.id = d.original_file_id
            JOIN files b ON b.id = d.duplicate_file_id
            WHERE d.sha256 <> IFNULL(a.sha256, '') OR d.sha256 <> IFNULL(b.sha256, '')
            """
        ):
            issues.append(ConsistencyIssue(
                "warning", "duplicate_hash_mismatch",
                f"duplicate relationship {row['id']} no longer matches its files' hashes "
                "(a file changed since indexing; re-index)"))
    finally:
        connection.close()

    for op in database.list_operations():
        if op.operation_status == "in_progress":
            issues.append(ConsistencyIssue(
                "error", "interrupted_operation",
                f"operation {op.id} is in_progress; run recovery"))

    for record in database.list_files():
        if record.status in {"trashed", "error"}:
            continue
        path = Path(record.current_path)
        if not os.path.lexists(path):
            issues.append(ConsistencyIssue(
                "warning", "missing_file",
                f"file {record.id} is tracked at {path} but does not exist"))
            continue
        if verify_hashes and record.sha256:
            from file_manager.hasher import calculate_sha256
            try:
                if calculate_sha256(path) != record.sha256:
                    issues.append(ConsistencyIssue(
                        "warning", "hash_mismatch",
                        f"file {record.id} at {path} changed since it was indexed"))
            except OSError as exc:
                issues.append(ConsistencyIssue(
                    "warning", "unreadable_file", f"file {record.id}: {exc}"))

    return issues
