# pyright: reportOptionalMemberAccess=false, reportArgumentType=false
# pyright: reportPossiblyUnboundVariable=false, reportAttributeAccessIssue=false
"""
GUI integration tests for the V3 Command Centre.

Tests run headless via QT_QPA_PLATFORM=offscreen.
Ollama probe, uptime ticker, and periodic refresh are all patched out
so no network or timer threads are started during unit tests.

No real files are renamed or moved.
"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

from database import DatabaseManager
from intelligence.naming import NamingResult
from pipeline import SmartRenamePipeline


def _fake_namer(path: Path, settings) -> NamingResult:
    return NamingResult(f"renamed_{path.stem}", "stub description", 0.01)


# ---------------------------------------------------------------------------
# Patches applied to every test: suppress threads and timers that need Ollama
# ---------------------------------------------------------------------------
_PATCHES = [
    # Suppress the Ollama probe thread from actually dialling out
    mock.patch(
        "gui.command_centre.workers.OllamaProbeThread.start",
        return_value=None,
    ),
    # Suppress the uptime ticker
    mock.patch(
        "gui.command_centre.workers.UptimeThread.start",
        return_value=None,
    ),
    # Suppress the 15-second periodic refresh timer
    mock.patch(
        "PyQt6.QtCore.QTimer.start",
        return_value=None,
    ),
]


@unittest.skipUnless(HAVE_QT, "PyQt6 not installed")
class CommandCentreWindowTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.tmp   = tempfile.TemporaryDirectory()
        base       = Path(self.tmp.name)
        self.folder = base / "docs"
        self.folder.mkdir()
        (self.folder / "report.txt").write_text("Annual sales report content.")
        (self.folder / "photo.jpg").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 100)
        db_path = base / "db.sqlite"

        # Start all patches
        self._active_patches = [p.start() for p in _PATCHES]

        from gui.command_centre.main_window import CommandCentreWindow
        # Override DB path so each test gets a fresh isolated DB
        with mock.patch("gui.command_centre.main_window.DEFAULT_DB_PATH", str(db_path)):
            self.window = CommandCentreWindow()

    def tearDown(self) -> None:
        self.window.close()
        for p in _PATCHES:
            try:
                p.stop()
            except RuntimeError:
                pass
        self.tmp.cleanup()

    # ── Panel existence ───────────────────────────────────────────────────────

    def test_all_four_panels_created(self) -> None:
        from gui.command_centre.panel_a import SystemOverviewPanel
        from gui.command_centre.panel_b import AICoreMonitor
        from gui.command_centre.panel_c import FileOperationsPanel
        from gui.command_centre.log_panel import LogTerminal

        self.assertIsInstance(self.window._panel_a, SystemOverviewPanel)
        self.assertIsInstance(self.window._panel_b, AICoreMonitor)
        self.assertIsInstance(self.window._panel_c, FileOperationsPanel)
        self.assertIsInstance(self.window._log_terminal, LogTerminal)

    def test_workspace_panel_created(self) -> None:
        from gui.command_centre.workspace import FileWorkspacePanel
        self.assertIsInstance(self.window._workspace_panel, FileWorkspacePanel)

    def test_database_connected(self) -> None:
        self.assertIsNotNone(self.window._db)

    def test_five_tabs_exist(self) -> None:
        self.assertEqual(self.window._tabs.count(), 5)

    # ── Metric updates ────────────────────────────────────────────────────────

    def test_panel_a_metrics_update_without_crash(self) -> None:
        self.window._panel_a.update_metrics(
            scanned=1247, indexed=1238, pending=23,
            duplicates=12, operations=89, uptime="02:14:37",
        )
        self.app.processEvents()

    def test_panel_b_all_states_without_crash(self) -> None:
        for state in ("IDLE", "CONNECTING", "MODEL READY",
                      "ANALYZING", "GENERATING", "COMPLETED",
                      "WARNING", "ERROR"):
            self.window._panel_b.update_state(state, 0.5)
        self.app.processEvents()

    def test_panel_c_all_scan_states(self) -> None:
        for s in ("idle", "scanning", "completed", "error"):
            self.window._panel_c.update_scan_progress(s, 1.0)
        self.app.processEvents()

    # ── Log terminal ──────────────────────────────────────────────────────────

    def test_log_all_severity_levels_without_crash(self) -> None:
        for sev in ("INFO", "SUCCESS", "WARNING", "ERROR", "DEBUG"):
            self.window._log(sev, "TEST", f"Message at {sev}")
        self.app.processEvents()

    # ── Proposals: approval is always opt-in ─────────────────────────────────

    def test_proposals_start_unchecked(self) -> None:
        from pipeline import Proposal
        proposals = [
            Proposal(1, self.folder / "report.txt", operation_id=1,
                     operation_type="rename",
                     new_path=self.folder / "annual_sales_report.txt",
                     summary="Annual sales report"),
            Proposal(2, self.folder / "photo.jpg", note="already well named"),
        ]
        self.window._workspace_panel.update_proposals(proposals)
        self.app.processEvents()

        table = self.window._workspace_panel._table
        self.assertEqual(table.rowCount(), 2)
        item = table.item(0, 0)
        self.assertIsNotNone(item)
        self.assertEqual(item.checkState(), Qt.CheckState.Unchecked)

    def test_no_operations_execute_without_approval(self) -> None:
        """Nothing checked → execute_approved must find no approved ops."""
        from pipeline import Proposal
        proposals = [
            Proposal(1, self.folder / "report.txt", operation_id=1,
                     operation_type="rename",
                     new_path=self.folder / "renamed_report.txt",
                     summary="A report"),
        ]
        self.window._workspace_panel.update_proposals(proposals)
        self.window._pipeline = SmartRenamePipeline(
            self.window._db, name_function=_fake_namer
        )
        # Execute with nothing approved — should show "Nothing to Execute" info
        with mock.patch(
            "PyQt6.QtWidgets.QMessageBox.information",
            return_value=None,
        ):
            self.window._execute_approved()
        self.app.processEvents()
        self.assertTrue((self.folder / "report.txt").exists())

    # ── Ollama toggle button ──────────────────────────────────────────────────

    def test_ollama_toggle_button_initial_state(self) -> None:
        btn = self.window._panel_a._ollama_toggle_btn
        self.assertIsNotNone(btn)
        self.assertIn("START", btn.text())
        self.assertTrue(btn.isEnabled())

    def test_ollama_toggle_state_machine(self) -> None:
        p = self.window._panel_a

        p.set_toggle_starting()
        self.assertFalse(p._ollama_toggle_btn.isEnabled())
        self.assertIn("STARTING", p._ollama_toggle_btn.text())

        p.set_toggle_running()
        self.assertTrue(p._ollama_toggle_btn.isEnabled())
        self.assertIn("STOP", p._ollama_toggle_btn.text())

        p.set_toggle_stopped()
        self.assertTrue(p._ollama_toggle_btn.isEnabled())
        self.assertIn("START", p._ollama_toggle_btn.text())

        p.set_toggle_error()
        self.assertTrue(p._ollama_toggle_btn.isEnabled())
        self.assertIn("START", p._ollama_toggle_btn.text())

    def test_toggle_callback_start_direction(self) -> None:
        calls: list = []
        self.window._panel_a.set_ollama_toggle_callback(
            lambda start: calls.append(start)
        )
        self.window._panel_a.set_toggle_stopped()
        self.window._panel_a._ollama_toggle_btn.click()
        self.assertEqual(calls, [True])

    def test_toggle_callback_stop_direction(self) -> None:
        calls: list = []
        self.window._panel_a.set_ollama_toggle_callback(
            lambda start: calls.append(start)
        )
        self.window._panel_a.set_toggle_running()
        self.window._panel_a._ollama_toggle_btn.click()
        self.assertEqual(calls, [False])

    # ── Settings dialog model dropdown ────────────────────────────────────────

    def test_settings_dialog_model_dropdown_populated(self) -> None:
        from gui.command_centre.settings_dialog import SettingsDialog, _DEFAULTS
        installed = ["qwen2.5vl:7b", "llama3.2:3b"]
        dlg = SettingsDialog(dict(_DEFAULTS), installed)
        self.assertGreater(dlg._model_combo.count(), 0)
        texts = [dlg._model_combo.itemText(i) for i in range(dlg._model_combo.count())]
        bullet = [t for t in texts if t.startswith("●")]
        self.assertEqual(len(bullet), len(installed))

    def test_settings_dialog_saves_chosen_model(self) -> None:
        from gui.command_centre.settings_dialog import SettingsDialog, _DEFAULTS
        dlg = SettingsDialog(dict(_DEFAULTS), ["qwen2.5vl:7b"])
        dlg._model_combo.setCurrentIndex(0)
        dlg._save()
        self.assertEqual(dlg.settings["model"], "qwen2.5vl:7b")

    def test_settings_dialog_saves_models_path(self) -> None:
        from gui.command_centre.settings_dialog import SettingsDialog, _DEFAULTS
        dlg = SettingsDialog(dict(_DEFAULTS), [])
        dlg._models_path_edit.setText("E:\\OllamaModels")
        dlg._model_combo.setCurrentText("qwen2.5vl:7b")
        dlg._save()
        self.assertEqual(dlg.settings["ollama_models_path"], "E:\\OllamaModels")

    # ── Tab switching ─────────────────────────────────────────────────────────

    def test_all_tabs_accessible_without_crash(self) -> None:
        for i in range(self.window._tabs.count()):
            self.window._tabs.setCurrentIndex(i)
            self.app.processEvents()

    # ── DB operations ─────────────────────────────────────────────────────────

    def test_refresh_state_with_empty_db(self) -> None:
        self.window._refresh_state()
        self.app.processEvents()

    def test_refresh_history_with_empty_db(self) -> None:
        self.window._refresh_history()
        self.app.processEvents()

    def test_refresh_duplicates_with_empty_db(self) -> None:
        self.window._refresh_duplicates()
        self.app.processEvents()

    # ── Health tab ────────────────────────────────────────────────────────────

    def test_health_check_with_empty_db(self) -> None:
        self.window._run_health(deep=False)
        self.app.processEvents()

    def test_recovery_with_no_interrupted_ops(self) -> None:
        self.window._run_recovery()
        self.app.processEvents()

    # ── Animation toggle ──────────────────────────────────────────────────────

    def test_animation_toggle_does_not_crash(self) -> None:
        for enabled in (False, True):
            self.window._panel_a.set_animations_enabled(enabled)
            self.window._panel_b.set_animations_enabled(enabled)
            self.window._panel_c.set_animations_enabled(enabled)
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
