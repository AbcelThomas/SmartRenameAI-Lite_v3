"""Quick smoke test — run as: python smoke_test.py"""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)

from gui.command_centre.theme import STYLESHEET
app.setStyleSheet(STYLESHEET)
from gui.command_centre.main_window import CommandCentreWindow
from gui.command_centre.settings_dialog import load_settings
from pathlib import Path
from pipeline import Proposal

w = CommandCentreWindow()

# Panel A
w._panel_a.update_metrics(1247, 1238, 23, 12, 89, "02:14:37")
w._panel_a.update_ollama(True, "qwen3-vl:8b-instruct")
w._panel_a.update_database(True)
w._panel_a.update_scan_mode(True)
w._panel_a.update_task("Analyzing Files…", 0.68)
print("Panel A: OK")

# Panel B
w._panel_b.update_state("ANALYZING", 0.68)
w._panel_b.update_model("qwen3-vl:8b-instruct")
w._panel_b.update_ollama(True)
w._panel_b.update_response_time(482)
w._panel_b.update_cpu(24.0)
w._panel_b.update_gpu(37.0)
w._panel_b.update_queue(3)
w._panel_b.update_eta("00:01:24")
print("Panel B: OK")

# Panel C
w._panel_c.update_folder("D:/Photos/SmartRename")
w._panel_c.update_scan_progress("completed", 1.0)
w._panel_c.update_counts(1238, 12)
w._panel_c.add_activity("Scan complete: 1,247 files")
w._panel_c.add_activity("Indexed 1,238 files")
w._panel_c.add_activity("12 duplicates found")
w._panel_c.add_activity("Analysis finished")
print("Panel C: OK")

# Log terminal
for sev, cat, msg in [
    ("INFO",    "SYSTEM",   "Application started"),
    ("INFO",    "OLLAMA",   "Connected to Ollama"),
    ("SUCCESS", "SCAN",     "Scan completed: 1,247 files"),
    ("INFO",    "INDEX",    "Indexing finished"),
    ("WARNING", "FILE",     "Large file skipped: video.mp4"),
    ("SUCCESS", "EXECUTE",  "Operation completed"),
]:
    w._log(sev, cat, msg)
print("Log terminal: OK")

# Settings
s = load_settings()
assert "model" in s and "ollama_host" in s, "Settings keys missing"
print(f"Settings: OK  (model={s['model']})")

# Workspace proposals
props = [
    Proposal(1, Path("document.pdf"), operation_id=1, operation_type="rename",
             new_path=Path("annual_report.pdf"), summary="Annual company report 2024"),
    Proposal(2, Path("img001.jpg"), note="already well named"),
]
w._workspace_panel.update_proposals(props)
print("Workspace: OK")

# Tab switching
for i in range(5):
    w._tabs.setCurrentIndex(i)
print("Tab switching: OK")

# DB operations
w._refresh_state()
w._refresh_history()
w._refresh_duplicates()
print("DB operations: OK")

# Settings dialog
from gui.command_centre.settings_dialog import SettingsDialog
dlg = SettingsDialog(s, ["qwen3-vl:8b-instruct", "qwen2.5vl:7b"])
# Don't exec (needs display), just instantiate
print("Settings dialog: OK")

# Panel animations toggle
w._panel_a.set_animations_enabled(False)
w._panel_b.set_animations_enabled(False)
w._panel_c.set_animations_enabled(False)
w._panel_a.set_animations_enabled(True)
w._panel_b.set_animations_enabled(True)
w._panel_c.set_animations_enabled(True)
print("Animation toggle: OK")

w.close()
print()
print("=" * 44)
print("  ALL SMOKE TESTS PASSED")
print("=" * 44)
