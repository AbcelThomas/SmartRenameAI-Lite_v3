"""Small typed records returned by the persistence layer."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FileRecord:
    id: int
    original_name: str
    suggested_name: Optional[str]
    original_path: str
    current_path: str
    sha256: Optional[str]
    size_bytes: Optional[int]
    status: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class OperationRecord:
    id: int
    file_id: Optional[int]
    operation_type: str
    old_path: Optional[str]
    new_path: Optional[str]
    approval_status: str
    operation_status: str
    created_at: str
    completed_at: Optional[str]
    error_message: Optional[str]


@dataclass(frozen=True)
class DuplicateRecord:
    id: int
    original_file_id: int
    duplicate_file_id: int
    sha256: str
    status: str
    created_at: str
