# pyright: reportOptionalMemberAccess=false, reportArgumentType=false, reportPossiblyUnboundVariable=false, reportAttributeAccessIssue=false
# (tests assert these values exist; strict Optional narrowing here would only add noise)
import tempfile
import unittest
from pathlib import Path

from database import DatabaseManager
from intelligence.naming import NamingError, NamingResult
from pipeline import DUPLICATES_DIRNAME, SmartRenamePipeline


def fake_namer(path: Path, settings) -> NamingResult:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if "unreadable" in text:
        return NamingResult("", "", 0.0, "no extractable text")
    return NamingResult(f"renamed_{path.stem}", f"summary of {path.name}", 0.01)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.folder = base / "docs"
        self.folder.mkdir()
        self.db = DatabaseManager(base / "data" / "db.sqlite")
        self.pipeline = SmartRenamePipeline(self.db, name_function=fake_namer)

    def tearDown(self):
        self.tmp.cleanup()

    def _write(self, name, text="some content that is long enough"):
        path = self.folder / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_analysis_never_touches_files(self):
        original = self._write("a.txt")
        report = self.pipeline.analyze_folder(self.folder)
        self.assertEqual(len(report.actionable), 1)
        self.assertTrue(original.exists())
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["a.txt"])

    def test_unapproved_operations_do_not_execute(self):
        original = self._write("a.txt")
        self.pipeline.analyze_folder(self.folder)
        self.assertEqual(self.pipeline.execute_approved(), [])
        self.assertTrue(original.exists())

    def test_full_flow_renames_only_approved(self):
        a, b = self._write("a.txt", "alpha content that is long enough"), self._write("b.txt", "beta content that is long enough")
        report = self.pipeline.analyze_folder(self.folder)
        by_name = {p.path.name: p for p in report.actionable}
        self.pipeline.approve(by_name["a.txt"].operation_id)
        self.pipeline.reject(by_name["b.txt"].operation_id)

        results = self.pipeline.execute_approved()
        self.assertEqual([r.ok for r in results], [True])
        self.assertFalse(a.exists())
        self.assertTrue((self.folder / "renamed_a.txt").exists())
        self.assertTrue(b.exists())
        record = self.db.get_file_by_path(str(self.folder.resolve() / "renamed_a.txt"))
        self.assertEqual(record.status, "renamed")

    def test_existing_file_is_never_overwritten(self):
        self._write("a.txt", "alpha content that is long enough")
        blocker = self._write("renamed_a.txt", "must survive, long enough content")
        # The blocker is itself analysed, so approve only a.txt's operation.
        report = self.pipeline.analyze_folder(self.folder)
        target = next(p for p in report.actionable if p.path.name == "a.txt")
        self.assertEqual(target.new_path.name, "renamed_a_2.txt")
        self.pipeline.approve(target.operation_id)
        self.pipeline.execute_approved()
        self.assertEqual(blocker.read_text(encoding="utf-8"), "must survive, long enough content")

    def test_rerun_supersedes_stale_pending_operations(self):
        self._write("a.txt")
        first = self.pipeline.analyze_folder(self.folder).actionable[0]
        second = self.pipeline.analyze_folder(self.folder).actionable[0]
        self.assertEqual(first.operation_id, second.operation_id)

    def test_duplicates_are_flagged_and_optionally_quarantined(self):
        self._write("a.txt", "identical content, long enough")
        self._write("b.txt", "identical content, long enough")
        report = self.pipeline.analyze_folder(self.folder)
        notes = [p.note for p in report.proposals if p.operation_id is None]
        self.assertTrue(any("duplicate" in note for note in notes))

    def test_move_duplicates_creates_folder_only_after_approval(self):
        self._write("a.txt", "identical content, long enough")
        self._write("b.txt", "identical content, long enough")
        report = self.pipeline.analyze_folder(self.folder, move_duplicates=True)
        move = next(p for p in report.actionable if p.operation_type == "duplicate_move")
        self.assertFalse((self.folder / DUPLICATES_DIRNAME).exists())
        self.pipeline.approve(move.operation_id)
        self.assertTrue(all(r.ok for r in self.pipeline.execute_approved()))
        self.assertTrue((self.folder / DUPLICATES_DIRNAME).is_dir())

    def test_unusable_files_are_reported_not_planned(self):
        self._write("c.txt", "unreadable file content here")
        report = self.pipeline.analyze_folder(self.folder)
        self.assertEqual(report.actionable, [])
        self.assertIn("skipped", report.proposals[0].note)

    def test_backend_failure_is_surfaced(self):
        def broken(path, settings):
            raise NamingError("Cannot reach Ollama")
        pipeline = SmartRenamePipeline(self.db, name_function=broken)
        self._write("a.txt")
        report = pipeline.analyze_folder(self.folder)
        self.assertEqual(report.actionable, [])
        self.assertIn("AI backend error", report.proposals[0].note)

    def test_non_recursive_ignores_subfolders(self):
        sub = self.folder / "sub"
        sub.mkdir()
        (sub / "deep.txt").write_text("deep content that is long enough")
        self._write("top.txt")
        flat = self.pipeline.analyze_folder(self.folder, recursive=False)
        self.assertEqual([p.path.name for p in flat.proposals], ["top.txt"])


if __name__ == "__main__":
    unittest.main()
