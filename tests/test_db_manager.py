
import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager


class DatabaseManagerTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db = DatabaseManager(Path(self.temp_dir.name) / "test.db")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_file_round_trip_and_hash_lookup(self):
        file_id = self.db.add_file(
            original_name="notes.txt",
            original_path="F:/docs/notes.txt",
            sha256="a" * 64,
            size_bytes=120,
        )

        record = self.db.get_file(file_id)

        assert record is not None
        self.assertEqual(record.original_name, "notes.txt")

        self.assertEqual(
            len(self.db.find_files_by_hash("a" * 64)), 1
        )

        self.db.update_file(
            file_id,
            suggested_name="binary_search_notes.txt",
            status="suggested",
        )

        updated_record = self.db.get_file(file_id)

        assert updated_record is not None
        self.assertEqual(updated_record.status, "suggested")

    def test_operation_requires_pending_approval_then_records_decision(self):
        file_id = self.db.add_file(
            original_name="a.txt",
            original_path="F:/a.txt",
        )

        operation_id = self.db.record_operation(
            file_id=file_id,
            operation_type="rename",
            old_path="F:/a.txt",
            new_path="F:/a_renamed.txt",
        )

        operation = self.db.get_operation(operation_id)

        assert operation is not None
        self.assertEqual(operation.approval_status, "pending")

        self.db.set_operation_approval(operation_id, True)

        updated_operation = self.db.get_operation(operation_id)

        assert updated_operation is not None
        self.assertEqual(updated_operation.approval_status, "approved")

        # Database approval must not execute filesystem operations.
        self.assertFalse(Path("F:/a_renamed.txt").exists())

    def test_operation_cannot_start_without_approval(self):
        operation_id = self.db.record_operation(
            operation_type="move",
            old_path="F:/a.txt",
            new_path="F:/Trash/a.txt",
        )

        with self.assertRaises(ValueError):
            self.db.update_operation_status(
                operation_id, "in_progress"
            )

        self.db.set_operation_approval(operation_id, True)

        self.db.update_operation_status(
            operation_id, "in_progress"
        )

        self.db.update_operation_status(
            operation_id, "completed"
        )

        operation = self.db.get_operation(operation_id)

        assert operation is not None
        self.assertEqual(operation.operation_status, "completed")

    def test_duplicate_relationship(self):
        first = self.db.add_file(
            original_name="one",
            original_path="F:/one",
            sha256="b" * 64,
        )

        second = self.db.add_file(
            original_name="two",
            original_path="F:/two",
            sha256="b" * 64,
        )

        duplicate_id = self.db.record_duplicate(
            original_file_id=first,
            duplicate_file_id=second,
            sha256="b" * 64,
        )

        duplicates = self.db.list_duplicates()

        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0].id, duplicate_id)

    def test_rejects_unsupported_update_field(self):
        file_id = self.db.add_file(
            original_name="a",
            original_path="F:/a",
        )

        with self.assertRaises(ValueError):
            self.db.update_file(
                file_id,
                original_name="changed",
            )


if __name__ == "__main__":
    unittest.main()
