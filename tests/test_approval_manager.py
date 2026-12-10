import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager
from operations import ApprovalManager, OperationPlanner


class ApprovalManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "notes.txt"
        self.source.write_text("Important notes", encoding="utf-8")
        self.db = DatabaseManager(self.root / "inventory.db")
        self.file_id = self.db.add_file(
            original_name=self.source.name,
            original_path=str(self.source),
            current_path=str(self.source),
        )
        self.planner = OperationPlanner(self.db)
        self.approvals = ApprovalManager(self.db)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_plan(self, name="renamed.txt"):
        return self.planner.plan(
            operation_type="rename",
            source_path=self.source,
            destination_path=self.root / name,
            file_id=self.file_id,
        )

    def test_lists_only_pending_planned_operations(self):
        pending = self._make_plan()
        approved = self._make_plan("approved_name.txt")
        self.approvals.approve(approved.id)
        result = self.approvals.list_pending()
        self.assertEqual([item.id for item in result], [pending.id])

    def test_approval_records_decision_without_touching_file(self):
        operation = self._make_plan()
        approved = self.approvals.approve(operation.id)
        self.assertEqual(approved.approval_status, "approved")
        self.assertEqual(approved.operation_status, "planned")
        self.assertTrue(self.source.exists())
        self.assertFalse((self.root / "renamed.txt").exists())

    def test_rejection_records_decision_without_touching_file(self):
        operation = self._make_plan()
        rejected = self.approvals.reject(operation.id)
        self.assertEqual(rejected.approval_status, "rejected")
        self.assertTrue(self.source.exists())
        self.assertFalse((self.root / "renamed.txt").exists())

    def test_unknown_operation_is_rejected(self):
        with self.assertRaises(KeyError):
            self.approvals.approve(9999)
        with self.assertRaises(KeyError):
            self.approvals.reject(9999)

    def test_decision_cannot_be_changed_or_repeated(self):
        operation = self._make_plan()
        self.approvals.approve(operation.id)
        with self.assertRaises(ValueError):
            self.approvals.approve(operation.id)
        with self.assertRaises(ValueError):
            self.approvals.reject(operation.id)

    def test_approved_operation_can_be_started_only_through_guarded_status(self):
        operation = self._make_plan()
        self.approvals.approve(operation.id)
        self.db.update_operation_status(operation.id, "in_progress")
        current = self.db.get_operation(operation.id)
        assert current is not None
        self.assertEqual(current.operation_status, "in_progress")
        self.assertTrue(self.source.exists())


if __name__ == "__main__":
    unittest.main()
