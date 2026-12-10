import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager
from operations import OperationPlanner


class OperationPlannerTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.source_dir = self.root / "source"
        self.destination_dir = self.root / "destination"
        self.source_dir.mkdir()
        self.destination_dir.mkdir()

        self.source = self.source_dir / "notes.txt"
        self.source.write_text("Important notes", encoding="utf-8")

        self.db = DatabaseManager(self.root / "inventory.db")
        self.file_id = self.db.add_file(
            original_name=self.source.name,
            original_path=str(self.source),
            current_path=str(self.source),
        )
        self.planner = OperationPlanner(self.db)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_plan_creates_pending_operation_without_touching_file(self):
        destination = self.source_dir / "renamed_notes.txt"

        operation = self.planner.plan(
            operation_type="rename",
            source_path=self.source,
            destination_path=destination,
            file_id=self.file_id,
        )

        self.assertEqual(operation.approval_status, "pending")
        self.assertEqual(operation.operation_status, "planned")
        self.assertTrue(self.source.exists())
        self.assertFalse(destination.exists())

        tracked = self.db.get_file(self.file_id)
        assert tracked is not None
        self.assertEqual(tracked.current_path, str(self.source))

    def test_rename_cannot_change_directory(self):
        with self.assertRaises(ValueError):
            self.planner.plan(
                operation_type="rename",
                source_path=self.source,
                destination_path=self.destination_dir / "notes.txt",
                file_id=self.file_id,
            )

    def test_missing_source_is_rejected(self):
        with self.assertRaises(FileNotFoundError):
            self.planner.plan(
                operation_type="move",
                source_path=self.root / "missing.txt",
                destination_path=self.destination_dir / "missing.txt",
            )

    def test_existing_destination_is_rejected(self):
        destination = self.destination_dir / "notes.txt"
        destination.write_text("Do not overwrite", encoding="utf-8")

        with self.assertRaises(FileExistsError):
            self.planner.plan(
                operation_type="move",
                source_path=self.source,
                destination_path=destination,
            )

        self.assertEqual(
            destination.read_text(encoding="utf-8"),
            "Do not overwrite",
        )
        self.assertTrue(self.source.exists())

    def test_unknown_operation_type_is_rejected(self):
        with self.assertRaises(ValueError):
            self.planner.plan(
                operation_type="delete",
                source_path=self.source,
                destination_path=self.destination_dir / "notes.txt",
            )

    def test_file_id_must_match_source_path(self):
        other = self.source_dir / "other.txt"
        other.write_text("Other file", encoding="utf-8")

        with self.assertRaises(ValueError):
            self.planner.plan(
                operation_type="rename",
                source_path=other,
                destination_path=self.source_dir / "other_renamed.txt",
                file_id=self.file_id,
            )

    def test_move_plan_is_only_an_audit_record(self):
        destination = self.destination_dir / self.source.name

        operation = self.planner.plan(
            operation_type="move",
            source_path=self.source,
            destination_path=destination,
        )

        self.assertEqual(operation.operation_type, "move")
        self.assertEqual(operation.approval_status, "pending")
        self.assertTrue(self.source.exists())
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
