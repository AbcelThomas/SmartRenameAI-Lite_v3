# pyright: reportOptionalMemberAccess=false, reportArgumentType=false, reportPossiblyUnboundVariable=false, reportAttributeAccessIssue=false
# (tests assert these values exist; strict Optional narrowing here would only add noise)
import os
import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager, check_consistency
from file_manager.hasher import calculate_sha256
from operations import ApprovalManager, OperationPlanner, RecoveryService


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = DatabaseManager(self.root / "db.sqlite")
        self.source = self.root / "old.txt"
        self.source.write_text("data", encoding="utf-8")
        self.destination = self.root / "new.txt"
        self.file_id = self.db.add_file(
            original_name="old.txt", original_path=str(self.source),
            current_path=str(self.source), sha256=calculate_sha256(self.source))
        op = OperationPlanner(self.db).plan(
            operation_type="rename", source_path=self.source,
            destination_path=self.destination, file_id=self.file_id)
        ApprovalManager(self.db).approve(op.id)
        self.op_id = op.id
        self.db.update_operation_status(self.op_id, "in_progress")  # simulate crash point

    def tearDown(self):
        self.tmp.cleanup()

    def _status(self):
        return self.db.get_operation(self.op_id).operation_status

    def test_crash_before_filesystem_change_marks_failed(self):
        (action,) = RecoveryService(self.db).recover()
        self.assertEqual(action.outcome, "failed")
        self.assertEqual(self._status(), "failed")
        self.assertTrue(self.source.exists())

    def test_crash_after_move_completes_and_updates_record(self):
        os.rename(self.source, self.destination)
        (action,) = RecoveryService(self.db).recover()
        self.assertEqual(action.outcome, "completed")
        record = self.db.get_file(self.file_id)
        self.assertEqual(record.current_path, str(self.destination))
        self.assertEqual(record.status, "renamed")

    def test_crash_between_link_and_unlink_finishes_forward(self):
        os.link(self.source, self.destination)
        (action,) = RecoveryService(self.db).recover()
        self.assertEqual(action.outcome, "completed")
        self.assertFalse(self.source.exists())
        self.assertEqual(self.destination.read_text(encoding="utf-8"), "data")

    def test_conflicting_files_need_manual_review_and_nothing_is_deleted(self):
        self.destination.write_text("different", encoding="utf-8")
        (action,) = RecoveryService(self.db).recover()
        self.assertEqual(action.outcome, "needs_review")
        self.assertEqual(self._status(), "in_progress")
        self.assertTrue(self.source.exists() and self.destination.exists())

    def test_nothing_to_recover_when_healthy(self):
        RecoveryService(self.db).recover()
        self.assertEqual(RecoveryService(self.db).recover(), [])


class ConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = DatabaseManager(self.root / "db.sqlite")

    def tearDown(self):
        self.tmp.cleanup()

    def test_healthy_database_reports_nothing(self):
        path = self.root / "f.txt"
        path.write_text("x")
        self.db.add_file(original_name="f.txt", original_path=str(path),
                         current_path=str(path), sha256=calculate_sha256(path))
        self.assertEqual(check_consistency(self.db, verify_hashes=True), [])

    def test_missing_and_changed_files_are_reported(self):
        gone, changed = self.root / "gone.txt", self.root / "changed.txt"
        for p in (gone, changed):
            p.write_text("x")
        for p in (gone, changed):
            self.db.add_file(original_name=p.name, original_path=str(p),
                             current_path=str(p), sha256=calculate_sha256(p))
        gone.unlink()
        changed.write_text("tampered")
        kinds = {i.kind for i in check_consistency(self.db, verify_hashes=True)}
        self.assertEqual(kinds, {"missing_file", "hash_mismatch"})

    def test_interrupted_operation_is_flagged(self):
        path = self.root / "f.txt"
        path.write_text("x")
        file_id = self.db.add_file(original_name="f.txt", original_path=str(path), current_path=str(path))
        op = OperationPlanner(self.db).plan(
            operation_type="rename", source_path=path,
            destination_path=self.root / "g.txt", file_id=file_id)
        ApprovalManager(self.db).approve(op.id)
        self.db.update_operation_status(op.id, "in_progress")
        kinds = [i.kind for i in check_consistency(self.db)]
        self.assertIn("interrupted_operation", kinds)


if __name__ == "__main__":
    unittest.main()
