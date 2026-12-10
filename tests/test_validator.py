# pyright: reportOptionalMemberAccess=false, reportArgumentType=false, reportPossiblyUnboundVariable=false, reportAttributeAccessIssue=false
# (tests assert these values exist; strict Optional narrowing here would only add noise)
import tempfile
import unittest
from pathlib import Path

from intelligence.validator import MAX_STEM_CHARS, clean_name, unique_filename


class CleanNameTests(unittest.TestCase):
    def test_path_traversal_is_neutralised(self):
        name = clean_name("../../etc/passwd", "")
        self.assertNotIn("/", name)
        self.assertNotIn(".", name)

    def test_unsupported_numbers_removed_but_supported_kept(self):
        self.assertEqual(clean_name("invoice_2024_9999", "Invoice from 2024"), "invoice_2024")

    def test_generic_words_kept_when_name_would_become_one_word(self):
        self.assertEqual(clean_name("file_organizer", ""), "file_organizer")

    def test_generic_words_dropped_when_name_stays_descriptive(self):
        self.assertEqual(clean_name("script_kmeans_clustering", ""), "kmeans_clustering")

    def test_only_generic_words_gives_no_name(self):
        self.assertEqual(clean_name("document", ""), "")

    def test_windows_reserved_names_are_avoided(self):
        self.assertNotEqual(clean_name("con", ""), "con")

    def test_length_limit(self):
        long_name = "_".join(["abcdefghij"] * 20)
        self.assertLessEqual(len(clean_name(long_name, "", cap=False)), MAX_STEM_CHARS)

    def test_extension_is_stripped(self):
        self.assertEqual(clean_name("budget_report.pdf", ""), "budget_report")


class UniqueFilenameTests(unittest.TestCase):
    def test_batch_collisions_get_suffix_case_insensitively(self):
        used: set[str] = set()
        first = unique_filename("notes_summary", ".txt", used)
        second = unique_filename("NOTES_SUMMARY", ".TXT", used)
        self.assertEqual(first, "notes_summary.txt")
        self.assertEqual(second, "NOTES_SUMMARY_2.TXT")

    def test_existing_files_on_disk_are_avoided(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "notes_summary.txt").write_text("x")
            result = unique_filename("notes_summary", ".txt", set(), directory=folder)
            self.assertEqual(result, "notes_summary_2.txt")


if __name__ == "__main__":
    unittest.main()
