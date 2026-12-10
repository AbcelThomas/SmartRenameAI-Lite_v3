"""Approval workflow for planned filesystem operations.

This module records decisions only. It never mutates the filesystem.
"""

from database import DatabaseManager
from database.models import OperationRecord


class ApprovalManager:
    """Expose pending operations and record explicit user decisions."""

    def __init__(self, database: DatabaseManager):
        self.database = database

    def list_pending(self) -> list[OperationRecord]:
        """Return operations awaiting a user decision."""
        return [
            operation
            for operation in self.database.list_operations()
            if operation.approval_status == "pending"
            and operation.operation_status == "planned"
        ]

    def get_pending(self, operation_id: int) -> OperationRecord:
        """Return one pending operation or raise a clear error."""
        operation = self.database.get_operation(operation_id)

        if operation is None:
            raise KeyError(f"Operation {operation_id} does not exist.")

        if (
            operation.approval_status != "pending"
            or operation.operation_status != "planned"
        ):
            raise ValueError(
                f"Operation {operation_id} is not awaiting approval."
            )

        return operation

    def approve(self, operation_id: int) -> OperationRecord:
        """Record an explicit approval; does not execute the operation."""
        self.get_pending(operation_id)
        self.database.set_operation_approval(operation_id, True)
        approved = self.database.get_operation(operation_id)

        if approved is None:
            raise RuntimeError("Approved operation could not be retrieved.")

        return approved

    def reject(self, operation_id: int) -> OperationRecord:
        """Record an explicit rejection; does not execute the operation."""
        self.get_pending(operation_id)
        self.database.set_operation_approval(operation_id, False)
        rejected = self.database.get_operation(operation_id)

        if rejected is None:
            raise RuntimeError("Rejected operation could not be retrieved.")

        return rejected
