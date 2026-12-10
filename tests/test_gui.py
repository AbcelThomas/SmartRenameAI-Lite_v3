# pyright: reportOptionalMemberAccess=false, reportArgumentType=false, reportPossiblyUnboundVariable=false, reportAttributeAccessIssue=false
# (tests assert these values exist; strict Optional narrowing here would only add noise)
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QMessageBox
    HAVE_QT = True
except ImportError:  # GUI tests are optional
    HAVE_QT = False

from database import DatabaseManager
from intelligence.naming import NamingResult
from pipeline import SmartRenamePipeline


def fake_namer(path, settings):
    return NamingResult(f"gui_{path.stem}", "a test description", 0.0)


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from gui.main_window import MainWindow
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.folder = base / "docs"
        self.folder.mkdir()
        (self.folder / "a.txt").write_text("content that is long enough")
        db_path = base / "data" / "db.sqlite"
        self.window = MainWindow(
            pipeline_factory=lambda settings: SmartRenamePipeline(DatabaseManager(db_path), settings, name_function=fake_namer),
            db_path=db_path, installed_probe=lambda: None)

    def tearDown(self):
        self.window.close()
        self.tmp.cleanup()

    def _wait(self):
        thread = self.window._thread
        thread.wait(10000)
        for _ in range(5):
            self.app.processEvents()

    def test_proposals_start_unchecked_and_nothing_runs_without_approval(self):
        self.window.folder_edit.setText(str(self.folder))
        self.window.start_analysis()
        self._wait()
        self.assertEqual(self.window.table.rowCount(), 1)
        self.assertEqual(self.window.table.item(0, 0).checkState(), Qt.CheckState.Unchecked)
        self.assertEqual(self.window.table.item(0, 2).text(), "gui_a.txt")
        self.assertTrue((self.folder / "a.txt").exists())

    def test_checked_and_confirmed_change_is_applied(self):
        self.window.folder_edit.setText(str(self.folder))
        self.window.start_analysis()
        self._wait()
        self.window.table.item(0, 0).setCheckState(Qt.CheckState.Checked)

        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        self.window.approve_and_execute()
        self._wait()
        self.assertTrue((self.folder / "gui_a.txt").exists())
        self.assertFalse((self.folder / "a.txt").exists())
        self.assertEqual(self.window.history_table.rowCount(), 1)

    def test_dropdown_offers_the_five_models_and_image_choices(self):
        models = [self.window.model_combo.itemData(i) for i in range(self.window.model_combo.count())]
        self.assertEqual(models, ["qwen25-coder", "qwen35-4b", "gemma4-e4b", "phi4-mini", "qwen25vl-7b"])
        images = [self.window.image_combo.itemData(i) for i in range(self.window.image_combo.count())]
        self.assertEqual(images[0], "auto")
        self.assertEqual(images[-1], "off")
        self.assertNotIn("phi4-mini", images)  # text-only models cannot read images

    def test_selected_model_reaches_the_pipeline(self):
        seen = []
        db_path = Path(self.tmp.name) / "data" / "db.sqlite"

        def factory(settings):
            seen.append(settings)
            return SmartRenamePipeline(DatabaseManager(db_path), settings, name_function=fake_namer)

        self.window._pipeline_factory = factory
        self.window.model_combo.setCurrentIndex(self.window.model_combo.findData("phi4-mini"))
        self.window.folder_edit.setText(str(self.folder))
        self.window.start_analysis()
        self._wait()
        self.assertEqual(seen[0].model, "phi4-mini")
        self.assertEqual(seen[0].vision_model, "qwen2.5vl:7b")  # text-only model falls back for images

    def test_uninstalled_model_blocks_analysis_with_pull_hint(self):
        warnings = []
        QMessageBox.warning = staticmethod(lambda parent, title, text, *a, **k: warnings.append(text))
        self.window._installed_probe = lambda: {"qwen2.5vl:7b"}
        self.window.model_combo.setCurrentIndex(self.window.model_combo.findData("gemma4-e4b"))
        self.window.folder_edit.setText(str(self.folder))
        self.window.start_analysis()
        self.assertIsNone(self.window._thread)
        self.assertIn("ollama pull gemma4:e4b", warnings[0])

    def test_declining_confirmation_changes_nothing(self):
        self.window.folder_edit.setText(str(self.folder))
        self.window.start_analysis()
        self._wait()
        self.window.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.No)
        self.window.approve_and_execute()
        self.assertTrue((self.folder / "a.txt").exists())


if __name__ == "__main__":
    unittest.main()
