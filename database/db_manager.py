
"""SQLite persistence layer for SmartRenameAI Lite.

Responsibilities:
- Store file metadata.
- Track file locations and SHA-256 hashes.
- Maintain duplicate relationships.
- Maintain an operation audit log.
- Enforce mandatory user approval.

This module NEVER performs filesystem operations.
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from .models import (
    DuplicateRecord,
    FileRecord,
    OperationRecord,
)


_SCHEMA_VERSION = 1

_MIGRATION = (
    Path(__file__).parent
    / "migrations"
    / "001_initial.sql"
)


def _now() -> str:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatabaseManager:
    """Manages SQLite database operations safely."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path).expanduser().resolve()

        self.db_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.initialize()

    # =====================================================
    # CONNECTION MANAGEMENT
    # =====================================================

    def _connect(self) -> sqlite3.Connection:
        """Create a new SQLite connection."""

        connection = sqlite3.connect(
            str(self.db_path),
            timeout=10,
        )

        connection.row_factory = sqlite3.Row

        connection.execute(
            "PRAGMA foreign_keys = ON"
        )

        connection.execute(
            "PRAGMA busy_timeout = 10000"
        )

        return connection

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:
        """Open, commit or rollback, and always close a connection."""

        connection = self._connect()

        try:
            yield connection
            connection.commit()

        except Exception:
            connection.rollback()
            raise

        finally:
            connection.close()

    @staticmethod
    def _get_inserted_id(
        cursor: sqlite3.Cursor,
    ) -> int:
        """Safely retrieve the ID of an inserted record."""

        inserted_id = cursor.lastrowid

        if inserted_id is None:
            raise RuntimeError(
                "SQLite did not return an inserted record ID."
            )

        return inserted_id

    # =====================================================
    # DATABASE INITIALIZATION
    # =====================================================

    def initialize(self) -> None:
        """Initialize the schema and check its version."""

        if not _MIGRATION.is_file():
            raise FileNotFoundError(
                f"Database migration not found: {_MIGRATION}"
            )

        connection = self._connect()

        try:
            version = connection.execute(
                "PRAGMA user_version"
            ).fetchone()

            if version is None:
                raise RuntimeError(
                    "Unable to read SQLite schema version."
                )

            current_version = version[0]

            if current_version > _SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database version {current_version} is newer "
                    f"than supported version {_SCHEMA_VERSION}."
                )

            if current_version < _SCHEMA_VERSION:
                migration_sql = _MIGRATION.read_text(
                    encoding="utf-8"
                )

                connection.executescript(
                    "BEGIN IMMEDIATE;\n"
                    + migration_sql
                    + f"\nPRAGMA user_version = {_SCHEMA_VERSION};\n"
                    + "COMMIT;"
                )

        except Exception:
            if connection.in_transaction:
                connection.rollback()
            raise

        finally:
            connection.close()

    # =====================================================
    # DATABASE ROW CONVERSION
    # =====================================================

    @staticmethod
    def _file(
        row: Optional[sqlite3.Row],
    ) -> Optional[FileRecord]:
        """Convert a database row into a FileRecord."""

        if row is None:
            return None

        return FileRecord(**dict(row))

    @staticmethod
    def _operation(
        row: Optional[sqlite3.Row],
    ) -> Optional[OperationRecord]:
        """Convert a database row into an OperationRecord."""

        if row is None:
            return None

        return OperationRecord(**dict(row))

    @staticmethod
    def _duplicate(
        row: Optional[sqlite3.Row],
    ) -> Optional[DuplicateRecord]:
        """Convert a database row into a DuplicateRecord."""

        if row is None:
            return None

        return DuplicateRecord(**dict(row))

    # =====================================================
    # FILE MANAGEMENT
    # =====================================================

    def add_file(
        self,
        *,
        original_name: str,
        original_path: str,
        current_path: Optional[str] = None,
        suggested_name: Optional[str] = None,
        sha256: Optional[str] = None,
        size_bytes: Optional[int] = None,
        status: str = "scanned",
    ) -> int:
        """Insert file metadata and return its database ID."""

        if not original_name or not original_path:
            raise ValueError(
                "original_name and original_path are required."
            )

        if size_bytes is not None:
            if (
                not isinstance(size_bytes, int)
                or isinstance(size_bytes, bool)
                or size_bytes < 0
            ):
                raise ValueError(
                    "size_bytes must be a non-negative integer."
                )

        timestamp = _now()

        with self._session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO files (
                    original_name,
                    suggested_name,
                    original_path,
                    current_path,
                    sha256,
                    size_bytes,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    original_name,
                    suggested_name,
                    str(original_path),
                    str(
                        current_path
                        if current_path is not None
                        else original_path
                    ),
                    sha256,
                    size_bytes,
                    status,
                    timestamp,
                    timestamp,
                ),
            )

            return self._get_inserted_id(cursor)

    def get_file(
        self,
        file_id: int,
    ) -> Optional[FileRecord]:
        """Retrieve a file by its database ID."""

        with self._session() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM files
                WHERE id = ?
                """,
                (file_id,),
            ).fetchone()

            return self._file(row)

    def get_file_by_path(
        self,
        path: str,
    ) -> Optional[FileRecord]:
        """Retrieve a file using its current path."""

        with self._session() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM files
                WHERE current_path = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (str(path),),
            ).fetchone()

            return self._file(row)

    def find_files_by_hash(
        self,
        sha256: str,
    ) -> list[FileRecord]:
        """Find files with an identical SHA-256 hash."""

        with self._session() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM files
                WHERE sha256 = ?
                ORDER BY id
                """,
                (sha256,),
            ).fetchall()

            return [
                FileRecord(**dict(row))
                for row in rows
            ]

    def list_files(
        self,
        *,
        status: Optional[str] = None,
    ) -> list[FileRecord]:
        """List all files, optionally filtering by status."""

        with self._session() as connection:
            if status is None:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM files
                    ORDER BY id
                    """
                ).fetchall()

            else:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM files
                    WHERE status = ?
                    ORDER BY id
                    """,
                    (status,),
                ).fetchall()

            return [
                FileRecord(**dict(row))
                for row in rows
            ]

    def update_file(
        self,
        file_id: int,
        **fields: object,
    ) -> None:
        """Update approved metadata fields only."""

        allowed_fields = {
            "suggested_name",
            "current_path",
            "sha256",
            "size_bytes",
            "status",
        }

        unknown_fields = set(fields) - allowed_fields

        if unknown_fields:
            raise ValueError(
                "Unsupported file fields: "
                + ", ".join(sorted(unknown_fields))
            )

        if not fields:
            return

        size_bytes = fields.get("size_bytes")

        if size_bytes is not None:
            if (
                not isinstance(size_bytes, int)
                or isinstance(size_bytes, bool)
                or size_bytes < 0
            ):
                raise ValueError(
                    "size_bytes must be a non-negative integer."
                )

        fields["updated_at"] = _now()

        assignments = ", ".join(
            f"{field} = ?"
            for field in fields
        )

        values = list(fields.values()) + [file_id]

        with self._session() as connection:
            cursor = connection.execute(
                f"""
                UPDATE files
                SET {assignments}
                WHERE id = ?
                """,
                values,
            )

            if cursor.rowcount == 0:
                raise KeyError(
                    f"File record {file_id} does not exist."
                )

    # =====================================================
    # OPERATION AUDIT LOG
    # =====================================================

    def record_operation(
        self,
        *,
        operation_type: str,
        file_id: Optional[int] = None,
        old_path: Optional[str] = None,
        new_path: Optional[str] = None,
        approval_status: str = "pending",
        operation_status: str = "planned",
    ) -> int:
        """Create an operation awaiting explicit user approval."""

        allowed_operations = {
            "rename",
            "move",
            "duplicate_move",
            "trash_move",
            "restore",
        }

        if operation_type not in allowed_operations:
            raise ValueError(
                f"Unsupported operation type: {operation_type}"
            )

        if approval_status != "pending":
            raise ValueError(
                "New operations must start with pending approval."
            )

        if operation_status != "planned":
            raise ValueError(
                "New operations must start with planned status."
            )

        with self._session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO operations (
                    file_id,
                    operation_type,
                    old_path,
                    new_path,
                    approval_status,
                    operation_status,
                    created_at
                )
                VALUES (?, ?, ?, ?, 'pending', 'planned', ?)
                """,
                (
                    file_id,
                    operation_type,
                    old_path,
                    new_path,
                    _now(),
                ),
            )

            return self._get_inserted_id(cursor)

    def set_operation_approval(
        self,
        operation_id: int,
        approved: bool,
    ) -> None:
        """Record the user's explicit approval or rejection."""

        if not isinstance(approved, bool):
            raise TypeError(
                "approved must be a boolean."
            )

        approval_status = (
            "approved" if approved else "rejected"
        )

        with self._session() as connection:
            cursor = connection.execute(
                """
                UPDATE operations
                SET approval_status = ?
                WHERE id = ?
                AND operation_status = 'planned'
                AND approval_status = 'pending'
                """,
                (
                    approval_status,
                    operation_id,
                ),
            )

            if cursor.rowcount == 0:
                raise KeyError(
                    f"Pending operation {operation_id} "
                    "does not exist or has already been decided."
                )

    def update_operation_status(
        self,
        operation_id: int,
        status: str,
        *,
        error_message: Optional[str] = None,
    ) -> None:
        """Update an operation using validated state transitions."""

        allowed_statuses = {
            "in_progress",
            "completed",
            "failed",
            "rolled_back",
        }

        if status not in allowed_statuses:
            raise ValueError(
                f"Unsupported operation status: {status}"
            )

        with self._session() as connection:
            row = connection.execute(
                """
                SELECT approval_status, operation_status
                FROM operations
                WHERE id = ?
                """,
                (operation_id,),
            ).fetchone()

            if row is None:
                raise KeyError(
                    f"Operation {operation_id} does not exist."
                )

            current_status = row["operation_status"]
            approval_status = row["approval_status"]

            if status == "in_progress":
                if (
                    approval_status != "approved"
                    or current_status != "planned"
                ):
                    raise ValueError(
                        "Only an approved, planned operation can start."
                    )

            elif status == "completed":
                if current_status != "in_progress":
                    raise ValueError(
                        "Only an in-progress operation can be completed."
                    )

            elif status == "rolled_back":
                if current_status != "completed":
                    raise ValueError(
                        "Only a completed operation can be rolled back."
                    )

            elif status == "failed":
                if current_status not in {
                    "planned",
                    "in_progress",
                }:
                    raise ValueError(
                        "Only a planned or in-progress "
                        "operation can fail."
                    )

            completed_at = (
                _now()
                if status in {
                    "completed",
                    "failed",
                    "rolled_back",
                }
                else None
            )

            connection.execute(
                """
                UPDATE operations
                SET operation_status = ?,
                    error_message = ?,
                    completed_at = ?
                WHERE id = ?
                """,
                (
                    status,
                    error_message,
                    completed_at,
                    operation_id,
                ),
            )

    def get_operation(
        self,
        operation_id: int,
    ) -> Optional[OperationRecord]:
        """Retrieve an operation by its ID."""

        with self._session() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM operations
                WHERE id = ?
                """,
                (operation_id,),
            ).fetchone()

            return self._operation(row)

    def list_operations(
        self,
        *,
        file_id: Optional[int] = None,
    ) -> list[OperationRecord]:
        """List operations, optionally filtering by file ID."""

        with self._session() as connection:
            if file_id is None:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM operations
                    ORDER BY id
                    """
                ).fetchall()

            else:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM operations
                    WHERE file_id = ?
                    ORDER BY id
                    """,
                    (file_id,),
                ).fetchall()

            return [
                OperationRecord(**dict(row))
                for row in rows
            ]

    # =====================================================
    # DUPLICATE MANAGEMENT
    # =====================================================

    def record_duplicate(
        self,
        *,
        original_file_id: int,
        duplicate_file_id: int,
        sha256: str,
    ) -> int:
        """Record a relationship between two duplicate files."""

        if original_file_id == duplicate_file_id:
            raise ValueError(
                "A file cannot be a duplicate of itself."
            )

        if not sha256:
            raise ValueError(
                "sha256 is required."
            )

        with self._session() as connection:
            cursor = connection.execute(
                """
                INSERT INTO duplicates (
                    original_file_id,
                    duplicate_file_id,
                    sha256,
                    created_at
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    original_file_id,
                    duplicate_file_id,
                    sha256,
                    _now(),
                ),
            )

            return self._get_inserted_id(cursor)

    def list_duplicates(
        self,
        *,
        status: Optional[str] = None,
    ) -> list[DuplicateRecord]:
        """List duplicate relationships."""

        with self._session() as connection:
            if status is None:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM duplicates
                    ORDER BY id
                    """
                ).fetchall()

            else:
                rows = connection.execute(
                    """
                    SELECT *
                    FROM duplicates
                    WHERE status = ?
                    ORDER BY id
                    """,
                    (status,),
                ).fetchall()

            return [
                DuplicateRecord(**dict(row))
                for row in rows
            ]
