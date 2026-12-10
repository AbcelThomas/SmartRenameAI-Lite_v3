"""Tests for safe scanning, hashing, and database inventory."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager
from file_manager import FileScanner, InventoryService, calculate_sha256


class TemporaryWorkspace(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()


class FileScannerTests(TemporaryWorkspace):
    def test_scans_files_recursively_in_stable_order(self) -> None:
        (self.root / "b.txt").write_text("B", encoding="utf-8")
        nested = self.root / "folder"
        nested.mkdir()
        (nested / "a.jpg").write_bytes(b"image")
        results = FileScanner().scan(self.root)
        self.assertEqual([item.name for item in results], ["b.txt", "a.jpg"])
        self.assertEqual(results[0].size_bytes, 1)
        self.assertEqual(results[1].extension, ".jpg")

    def test_skips_excluded_directories(self) -> None:
        excluded = self.root / ".venv"
        excluded.mkdir()
        (excluded / "ignored.py").write_text("pass", encoding="utf-8")
        (self.root / "kept.txt").write_text("ok", encoding="utf-8")
        results = FileScanner().scan(self.root)
        self.assertEqual([item.name for item in results], ["kept.txt"])

    def test_non_recursive_scan_only_reads_root(self) -> None:
        (self.root / "root.txt").write_text("root", encoding="utf-8")
        nested = self.root / "nested"
        nested.mkdir()
        (nested / "inside.txt").write_text("inside", encoding="utf-8")
        results = FileScanner().scan(self.root, recursive=False)
        self.assertEqual([item.name for item in results], ["root.txt"])

    def test_missing_root_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            FileScanner().scan(self.root / "missing")


class Sha256Tests(TemporaryWorkspace):
    def test_hash_matches_standard_sha256(self) -> None:
        payload = b"SmartRenameAI Lite" * 1000
        target = self.root / "sample.bin"
        target.write_bytes(payload)
        expected = hashlib.sha256(payload).hexdigest()
        self.assertEqual(calculate_sha256(target, chunk_size=127), expected)

    def test_identical_files_have_identical_hashes(self) -> None:
        first = self.root / "first.txt"
        second = self.root / "second.txt"
        first.write_bytes(b"same content")
        second.write_bytes(b"same content")
        self.assertEqual(calculate_sha256(first), calculate_sha256(second))

    def test_missing_file_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            calculate_sha256(self.root / "missing.txt")

    def test_invalid_chunk_size_raises(self) -> None:
        target = self.root / "sample.txt"
        target.write_text("data", encoding="utf-8")
        with self.assertRaises(ValueError):
            calculate_sha256(target, chunk_size=0)


class InventoryServiceTests(TemporaryWorkspace):
    def setUp(self) -> None:
        super().setUp()
        self.scan_root = self.root / "input"
        self.scan_root.mkdir()
        self.db = DatabaseManager(self.root / "state" / "inventory.db")

    def test_indexes_files_and_detects_exact_duplicates(self) -> None:
        (self.scan_root / "first.txt").write_text("same bytes", encoding="utf-8")
        (self.scan_root / "second.txt").write_text("same bytes", encoding="utf-8")
        (self.scan_root / "different.txt").write_text("other bytes", encoding="utf-8")

        result = InventoryService(self.db).index_folder(self.scan_root, recursive=False)

        self.assertEqual(result.files_seen, 3)
        self.assertEqual(result.files_indexed, 3)
        self.assertEqual(len(result.duplicate_pairs), 1)
        self.assertEqual(len(self.db.list_duplicates()), 1)
        self.assertEqual(len(self.db.list_files()), 3)

    def test_repeated_inventory_does_not_duplicate_database_records_or_links(self) -> None:
        (self.scan_root / "a.txt").write_text("identical", encoding="utf-8")
        (self.scan_root / "b.txt").write_text("identical", encoding="utf-8")
        service = InventoryService(self.db)

        first = service.index_folder(self.scan_root, recursive=False)
        second = service.index_folder(self.scan_root, recursive=False)

        self.assertEqual(len(first.duplicate_pairs), 1)
        self.assertEqual(len(second.duplicate_pairs), 0)
        self.assertEqual(len(self.db.list_files()), 2)
        self.assertEqual(len(self.db.list_duplicates()), 1)

    def test_inventory_does_not_create_filesystem_operations(self) -> None:
        (self.scan_root / "keep.txt").write_text("do not move", encoding="utf-8")
        original = self.scan_root / "keep.txt"

        InventoryService(self.db).index_folder(self.scan_root, recursive=False)

        self.assertTrue(original.exists())
        self.assertEqual(self.db.list_operations(), [])


if __name__ == "__main__":
    unittest.main()
