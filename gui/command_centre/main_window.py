"""
SmartRenameAI Lite V3 — Command Centre Main Window
Four-panel HOMESTEAD sci-fi layout wired to the existing backend.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMainWindow,
    QMessageBox, QProgressBar, QSplitter, QStatusBar,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
    QAbstractItemView, QHeaderView, QPushButton,
)

from config import DEFAULT_DB_PATH
from database import DatabaseManager, check_consistency
from engines.ollama_client import list_installed
from intelligence.model_registry import settings_for
from intelligence.naming import NamingSettings
from operations import RecoveryService
from pipeline import AnalysisReport, Proposal, SmartRenamePipeline

from . import theme
from .log_panel import LogTerminal
from .panel_a import SystemOverviewPanel
from .panel_b import AICoreMonitor
from .panel_c import FileOperationsPanel
from .settings_dialog import SettingsDialog, load_settings, save_settings
from .widgets import AngularPanel, OperationHistoryBar, SegmentedProgressBar
from .workspace import FileWorkspacePanel
from .workers import (
    AnalyzeThread, ExecuteThread, OllamaProbeThread, OllamaServeThread,
    ScanThread, UptimeThread,
)


class CommandCentreWindow(QMainWindow):
    """Main application window."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("SmartRenameAI Lite  v3.0  — Command Centre")
        self.resize(1400, 860)

        # ── State ──────────────────────────────────────────────────────────────
        self._settings     = load_settings()
        self._db_path      = Path(DEFAULT_DB_PATH)
        self._db: Optional[DatabaseManager] = None
        self._pipeline: Optional[SmartRenamePipeline] = None
        self._proposals: list[Proposal] = []
        self._folder: Optional[Path] = None
        self._ollama_online = False
        self._installed_models: list[str] = []
        self._start_time    = time.monotonic()

        # Worker references (kept alive to prevent GC)
        self._probe_thread:   Optional[OllamaProbeThread]  = None
        self._scan_thread:    Optional[ScanThread]         = None
        self._analyze_thread: Optional[AnalyzeThread]      = None
        self._execute_thread: Optional[ExecuteThread]      = None
        self._uptime_thread:  Optional[UptimeThread]       = None
        self._serve_thread:   Optional[OllamaServeThread]  = None   # NEW

        self._build_ui()
        self._init_db()
        self._start_uptime()
        self._probe_ollama()

        # Periodic refresh every 15 s
        self._refresh_timer = QTimer(self)
        self._refresh_timer.timeout.connect(self._periodic_refresh)
        self._refresh_timer.start(15_000)

        self._log("INFO", "SYSTEM", "Application started")

    # ── Database ──────────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        try:
            self._db = DatabaseManager(self._db_path)
            self._panel_a.update_database(True)
            self._log("INFO", "DATABASE", f"Connected: {self._db_path}")
        except Exception as exc:
            self._panel_a.update_database(False)
            self._log("ERROR", "DATABASE", f"Connection failed: {exc}")

    def _db_or_warn(self) -> Optional[DatabaseManager]:
        if self._db is None:
            self._status("No database. Use Scan first.")
        return self._db

    # ── Build UI ──────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(6, 6, 6, 4)
        root_layout.setSpacing(4)

        # ── Top navigation bar ────────────────────────────────────────────────
        nav = self._build_nav()
        root_layout.addWidget(nav)

        # ── Tab area: Dashboard / Workspace / History / Duplicates ────────────
        self._tabs = QTabWidget()
        self._tabs.setTabPosition(QTabWidget.TabPosition.North)
        self._tabs.currentChanged.connect(self._on_tab_changed)

        # Tab 0 — Command Centre dashboard (four panels)
        self._tabs.addTab(self._build_dashboard(), "COMMAND CENTRE")

        # Tab 1 — File Workspace
        self._workspace_panel = FileWorkspacePanel()
        self._workspace_panel.set_callbacks(
            on_approve=self._approve_proposals,
            on_reject=self._reject_proposals,
            on_execute=self._execute_approved,
            on_refresh=self._refresh_state,
        )
        self._tabs.addTab(self._workspace_panel, "FILE WORKSPACE")

        # Tab 2 — History
        self._tabs.addTab(self._build_history_tab(), "HISTORY")

        # Tab 3 — Duplicates
        self._tabs.addTab(self._build_duplicates_tab(), "DUPLICATES")

        # Tab 4 — Health / Recovery
        self._tabs.addTab(self._build_health_tab(), "HEALTH & RECOVERY")

        root_layout.addWidget(self._tabs, 1)

        # ── Global progress bar ───────────────────────────────────────────────
        self._global_progress = QProgressBar()
        self._global_progress.setValue(0)
        self._global_progress.setFixedHeight(6)
        root_layout.addWidget(self._global_progress)

        # ── Status bar ────────────────────────────────────────────────────────
        status = QStatusBar()
        self.setStatusBar(status)
        self._status_model_lbl = QLabel("Model: —")
        self._status_model_lbl.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        status.addPermanentWidget(self._status_model_lbl)
        self._status("Ready — no file operation occurs without your explicit approval.")

    def _build_nav(self) -> QWidget:
        nav = QWidget()
        nav.setFixedHeight(36)
        nav.setStyleSheet(
            f"background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER_MID};"
        )
        hbox = QHBoxLayout(nav)
        hbox.setContentsMargins(10, 0, 10, 0)
        hbox.setSpacing(8)

        logo = QLabel("◈  SMARTRENAMEAI LITE  v3.0")
        logo.setStyleSheet(
            f"color: {theme.CYAN}; font-family: 'Orbitron', 'Rajdhani', sans-serif; "
            "font-size: 11px; font-weight: 700; letter-spacing: 2px;"
        )
        hbox.addWidget(logo)
        hbox.addStretch()

        nav_buttons = [
            ("DASHBOARD",     lambda: self._tabs.setCurrentIndex(0)),
            ("FILE WORKSPACE", lambda: self._tabs.setCurrentIndex(1)),
            ("HISTORY",       lambda: self._tabs.setCurrentIndex(2)),
            ("DUPLICATES",    lambda: self._tabs.setCurrentIndex(3)),
            ("HEALTH",        lambda: self._tabs.setCurrentIndex(4)),
        ]
        for label, callback in nav_buttons:
            btn = QPushButton(label)
            btn.setFixedHeight(26)
            btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; "
                f"color: {theme.TEXT_SEC}; font-size: 10px; letter-spacing: 1px; "
                f"padding: 0 10px; }}"
                f"QPushButton:hover {{ color: {theme.CYAN_EL}; "
                f"border-bottom: 2px solid {theme.CYAN}; }}"
            )
            btn.clicked.connect(callback)
            hbox.addWidget(btn)

        # Settings button
        self._settings_btn = QPushButton("⚙ SETTINGS")
        self._settings_btn.setFixedHeight(26)
        self._settings_btn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {theme.BORDER_MID}; "
            f"color: {theme.TEXT_SEC}; font-size: 10px; padding: 0 10px; }}"
            f"QPushButton:hover {{ border-color: {theme.CYAN}; color: {theme.CYAN}; }}"
        )
        self._settings_btn.clicked.connect(self._open_settings)
        hbox.addWidget(self._settings_btn)

        return nav

    def _build_dashboard(self) -> QWidget:
        """Four-panel command-centre layout matching the reference image."""
        page = QWidget()
        page.setStyleSheet(f"background: {theme.BG};")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Top row: Panel A | Panel B
        top_splitter = QSplitter(Qt.Orientation.Horizontal)

        self._panel_a = SystemOverviewPanel()
        self._panel_b = AICoreMonitor()

        # Wire the Ollama serve toggle
        self._panel_a.set_ollama_toggle_callback(self._on_ollama_serve_toggle)

        # Wrap in dark containers
        top_splitter.addWidget(self._wrap(self._panel_a))
        top_splitter.addWidget(self._wrap(self._panel_b))
        top_splitter.setStretchFactor(0, 1)
        top_splitter.setStretchFactor(1, 1)

        # Bottom row: Panel C | Panel D
        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)

        self._panel_c = FileOperationsPanel()
        self._panel_c.connect_actions(
            on_select_folder=self._select_folder,
            on_scan=self._start_scan,
            on_index=self._start_index,
            on_analyze=self._start_analyze,
            on_cancel=self._cancel_operation,
            on_recursive_toggle=self._on_recursive_toggle,
        )

        self._log_terminal = LogTerminal()

        bottom_splitter.addWidget(self._wrap(self._panel_c))
        bottom_splitter.addWidget(self._wrap(self._log_terminal))
        bottom_splitter.setStretchFactor(0, 1)
        bottom_splitter.setStretchFactor(1, 1)

        # Main vertical splitter
        v_split = QSplitter(Qt.Orientation.Vertical)
        v_split.addWidget(top_splitter)
        v_split.addWidget(bottom_splitter)
        v_split.setStretchFactor(0, 1)
        v_split.setStretchFactor(1, 1)

        layout.addWidget(v_split, 1)
        return page

    @staticmethod
    def _wrap(widget: QWidget) -> QWidget:
        container = QWidget()
        container.setStyleSheet(
            f"background: {theme.BG}; border: 1px solid {theme.BORDER_MID};"
        )
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(widget)
        return container

    def _build_history_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("↺ Refresh")
        refresh_btn.clicked.connect(self._refresh_history)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch()

        # Operation history bar chart
        self._op_history_bar = OperationHistoryBar()
        self._op_history_bar.setFixedHeight(60)

        self._history_table = self._make_table(
            ["ID", "Type", "From", "To", "Approval", "Status", "Completed", "Error"]
        )

        layout.addLayout(btn_row)
        layout.addWidget(QLabel("Operation History"))
        layout.addWidget(self._op_history_bar)
        layout.addWidget(self._history_table, 1)
        return page

    def _build_duplicates_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        note = QLabel(
            "⚠  Duplicates are detected by SHA-256 hash. No automatic deletion is ever performed."
        )
        note.setStyleSheet(f"color: {theme.WARNING}; font-size: 11px;")
        note.setWordWrap(True)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("↺ Refresh")
        refresh_btn.clicked.connect(self._refresh_duplicates)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch()

        self._dup_table = self._make_table(
            ["Original", "Duplicate", "SHA-256 (prefix)", "Status"]
        )
        layout.addWidget(note)
        layout.addLayout(btn_row)
        layout.addWidget(self._dup_table, 1)
        return page

    def _build_health_tab(self) -> QWidget:
        from PyQt6.QtWidgets import QPlainTextEdit
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        btn_row = QHBoxLayout()
        for label, callback in [
            ("▶ Consistency Check",     lambda: self._run_health(False)),
            ("▶ Deep Check (re-hash)", lambda: self._run_health(True)),
            ("↩ Recover Interrupted",  self._run_recovery),
        ]:
            btn = QPushButton(label)
            btn.setFixedHeight(30)
            btn.clicked.connect(callback)
            btn_row.addWidget(btn)
        btn_row.addStretch()

        self._health_log = QPlainTextEdit()
        self._health_log.setReadOnly(True)
        self._health_log.setStyleSheet(
            f"QPlainTextEdit {{ background: {theme.PANEL}; border: 1px solid {theme.BORDER_MID}; "
            f"font-family: 'Consolas', monospace; font-size: 11px; color: {theme.TEXT_PRI}; }}"
        )

        layout.addLayout(btn_row)
        layout.addWidget(self._health_log, 1)
        return page

    @staticmethod
    def _make_table(headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        vh = table.verticalHeader()
        if vh:
            vh.setVisible(False)
        hh = table.horizontalHeader()
        if hh:
            hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            hh.setStretchLastSection(True)
        return table

    # ── Uptime ────────────────────────────────────────────────────────────────

    def _start_uptime(self) -> None:
        self._uptime_thread = UptimeThread()
        self._uptime_thread.tick.connect(self._on_uptime_tick)
        self._uptime_thread.start()

    def _on_uptime_tick(self, elapsed: int) -> None:
        h, rem = divmod(elapsed, 3600)
        m, s   = divmod(rem, 60)
        self._panel_a.update_metrics(uptime=f"{h:02d}:{m:02d}:{s:02d}")

    # ── Ollama serve toggle ───────────────────────────────────────────────────

    def _on_ollama_serve_toggle(self, start: bool) -> None:
        """Called by Panel A button — start=True means start, False means stop."""
        if start:
            self._start_ollama_serve()
        else:
            self._stop_ollama_serve()

    def _start_ollama_serve(self) -> None:
        """Launch `ollama serve` as a background subprocess."""
        # If a previous thread is still alive, don't launch another
        if self._serve_thread is not None and self._serve_thread.isRunning():
            self._log("WARNING", "OLLAMA", "ollama serve is already running")
            return

        host        = self._settings.get("ollama_host", "http://127.0.0.1:11434")
        models_path = self._settings.get("ollama_models_path", "")

        # Auto-detect the models path: prefer E:\OllamaModels if it exists
        # and OLLAMA_MODELS env var points to a non-existent drive
        if not models_path:
            import os
            current = os.environ.get("OLLAMA_MODELS", "")
            if current:
                from pathlib import Path as _P
                drive = _P(current).drive  # e.g. 'F:'
                if drive and not _P(drive + "\\").exists():
                    # Stale env var pointing to a missing drive — fix it
                    for candidate in ("E:\\OllamaModels", "D:\\OllamaModels",
                                      str(_P.home() / ".ollama" / "models")):
                        if _P(candidate).exists() or _P(_P(candidate).parent).exists():
                            models_path = candidate
                            self._log("WARNING", "OLLAMA",
                                      f"OLLAMA_MODELS={current!r} drive not found — "
                                      f"using {candidate!r} instead")
                            break

        self._serve_thread = OllamaServeThread(host, models_path)
        self._serve_thread.started_ok.connect(self._on_ollama_serve_ready)
        self._serve_thread.stopped.connect(self._on_ollama_serve_stopped)
        self._serve_thread.log_line.connect(self._on_ollama_serve_log)
        self._serve_thread.startup_failed.connect(self._on_ollama_serve_failed)
        self._serve_thread.start()

        self._panel_a.set_toggle_starting()
        self._panel_b.update_state("CONNECTING")
        self._log("INFO", "OLLAMA", "Starting ollama serve…")
        self._status("Starting Ollama server…")

    def _stop_ollama_serve(self) -> None:
        """Terminate the managed ollama subprocess."""
        if self._serve_thread is None or not self._serve_thread.isRunning():
            self._log("WARNING", "OLLAMA", "No managed ollama process to stop")
            self._panel_a.set_toggle_stopped()
            return

        self._log("INFO", "OLLAMA", "Stopping ollama serve…")
        self._serve_thread.stop_server()
        # UI update happens in _on_ollama_serve_stopped signal

    def _on_ollama_serve_ready(self) -> None:
        """ollama serve started and is responding."""
        self._panel_a.set_toggle_running()
        self._panel_b.update_state("MODEL READY")
        self._log("SUCCESS", "OLLAMA", "ollama serve is running and reachable")
        self._status("Ollama server started.")
        # Probe to pick up installed models list (updates _installed_models)
        self._probe_ollama()

    def _on_ollama_serve_stopped(self, exit_code: int) -> None:
        """ollama subprocess has exited."""
        self._panel_a.set_toggle_stopped()
        self._panel_b.update_state("IDLE")
        self._panel_a.update_ollama(False, self._settings.get("model", "—"))
        self._panel_b.update_ollama(False)
        self._ollama_online = False
        if exit_code == 0:
            self._log("INFO", "OLLAMA", "ollama serve stopped cleanly")
        else:
            self._log(
                "WARNING", "OLLAMA",
                f"ollama serve exited with code {exit_code}"
            )
        self._status("Ollama server stopped.")

    def _on_ollama_serve_log(self, line: str) -> None:
        """Forward a line of ollama stdout/stderr to the log terminal."""
        self._log("DEBUG", "OLLAMA", line)

    def _on_ollama_serve_failed(self, reason: str) -> None:
        """ollama could not be started."""
        self._panel_a.set_toggle_error()
        self._panel_b.update_state("ERROR")
        self._log("ERROR", "OLLAMA", reason)
        self._status("Ollama server failed to start.")
        QMessageBox.critical(
            self, "Ollama Startup Failed",
            f"{reason}\n\n"
            "Make sure Ollama is installed:\n"
            "  https://ollama.com/download\n\n"
            "Or start it manually in a terminal:\n"
            "  ollama serve",
        )

    # ── Ollama Probe ──────────────────────────────────────────────────────────

    def _probe_ollama(self) -> None:
        host = self._settings.get("ollama_host", "http://127.0.0.1:11434")
        self._probe_thread = OllamaProbeThread(host)
        self._probe_thread.result.connect(self._on_ollama_probe)
        self._probe_thread.start()

    def _on_ollama_probe(self, online: bool, models: list[str]) -> None:
        self._ollama_online = online
        self._installed_models = models  # cache for use in _start_analyze
        self._panel_a.update_ollama(online, self._settings.get("model", "—"))
        self._panel_b.update_ollama(online)
        self._panel_b.update_model(self._settings.get("model", "—"))
        self._status_model_lbl.setText(f"Model: {self._settings.get('model', '—')}")
        if online:
            if models:
                self._log("INFO", "OLLAMA",
                          f"Connected to Ollama  ({len(models)} model(s): {', '.join(models[:3])}"
                          f"{'…' if len(models) > 3 else ''})")
            else:
                self._log("WARNING", "OLLAMA",
                          "Ollama is running but NO models are installed. "
                          "Run: ollama pull qwen2.5vl:7b")
            self._panel_b.update_state("MODEL READY" if models else "WARNING")
        else:
            # Only log the warning when we're not in the middle of a managed startup
            serve_starting = (
                self._serve_thread is not None
                and self._serve_thread.isRunning()
            )
            if not serve_starting:
                self._log("WARNING", "OLLAMA", "Cannot reach Ollama — press ⏻ START or run: ollama serve")
                self._panel_b.update_state("WARNING")

    # ── Folder selection ──────────────────────────────────────────────────────

    def _select_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select Folder to Rename")
        if folder:
            self._folder = Path(folder)
            self._panel_c.update_folder(str(self._folder))
            self._log("INFO", "FILE", f"Folder selected: {folder}")
            self._refresh_state()

    # ── Recursive toggle ──────────────────────────────────────────────────────

    def _on_recursive_toggle(self, checked: bool) -> None:
        self._settings["recursive"] = checked
        self._panel_a.update_scan_mode(checked)
        self._log("INFO", "SYSTEM", f"Recursive scan: {'enabled' if checked else 'disabled'}")

    # ── Scan ──────────────────────────────────────────────────────────────────

    def _start_scan(self) -> None:
        if not self._folder or not self._folder.is_dir():
            QMessageBox.warning(self, "No Folder", "Select a folder first.")
            return
        db = self._db_or_warn()
        if db is None:
            return

        self._panel_c.set_buttons_busy(True)
        self._panel_c.update_scan_progress("scanning", 0.0)
        self._panel_b.update_state("ANALYZING", 0.0)
        self._panel_a.update_task("Scanning…", 0.0)
        self._log("INFO", "SCAN", f"Scan started: {self._folder}")

        from file_manager import InventoryService
        inv_service = InventoryService(db)
        self._scan_thread = ScanThread(
            inv_service, self._folder,
            self._settings.get("recursive", False),
        )
        self._scan_thread.progress.connect(self._on_scan_progress)
        self._scan_thread.finished_ok.connect(self._on_scan_done)
        self._scan_thread.failed.connect(self._on_worker_failed)
        self._scan_thread.start()

    def _on_scan_progress(self, done: int, total: int, message: str) -> None:
        pct = done / max(total, 1)
        self._panel_c.update_scan_progress("scanning", pct)
        self._panel_a.update_task(message, pct)
        self._global_progress.setMaximum(max(total, 1))
        self._global_progress.setValue(done)

    def _on_scan_done(self, result) -> None:
        self._panel_c.set_buttons_busy(False)
        self._panel_c.update_scan_progress("completed", 1.0)
        self._panel_c.update_counts(result.files_seen, len(result.duplicate_pairs))
        self._panel_a.update_task("Scan complete", 1.0)
        self._panel_b.update_state("MODEL READY")
        self._global_progress.setValue(0)
        self._panel_c.add_activity(f"Scan complete: {result.files_seen:,} files")
        if result.duplicate_pairs:
            self._panel_c.add_activity(f"{len(result.duplicate_pairs)} duplicate pair(s) found")
        self._log("SUCCESS", "SCAN", f"Scan completed: {result.files_seen} files, "
                                     f"{len(result.duplicate_pairs)} duplicate pair(s)")
        self._refresh_state()
        for err in result.errors:
            self._log("WARNING", "SCAN", err)

    # ── Index (alias for scan with existing scan_thread approach) ─────────────

    def _start_index(self) -> None:
        # Index == rescan the folder so counts are up to date
        self._start_scan()

    # ── Analyze ───────────────────────────────────────────────────────────────

    def _start_analyze(self) -> None:
        if not self._folder or not self._folder.is_dir():
            QMessageBox.warning(self, "No Folder", "Select and scan a folder first.")
            return
        db = self._db_or_warn()
        if db is None:
            return
        if not self._ollama_online:
            QMessageBox.warning(
                self, "Ollama Offline",
                "Ollama is not reachable.\n\n"
                "Press the ⏻ START button in the System Overview panel,\n"
                "or start it manually:\n\n"
                "    ollama serve",
            )
            return

        # Check that at least one model is installed
        configured_model = self._settings.get("model", "")
        if not self._installed_models:
            QMessageBox.critical(
                self, "No Models Installed",
                "Ollama is running but no models are installed.\n\n"
                "Install a model by running one of these in a terminal:\n\n"
                "    ollama pull qwen2.5vl:7b          ← recommended (vision + text)\n"
                "    ollama pull qwen2.5-coder:3b      ← lightweight text only\n"
                "    ollama pull qwen3-vl:8b-instruct  ← configured model (needs ~6 GB)\n\n"
                "Then come back and try Analyze again.",
            )
            return

        # Warn if the specifically-configured model isn't installed
        model_installed = any(
            configured_model in m or m in configured_model
            for m in self._installed_models
        )
        if configured_model and not model_installed:
            answer = QMessageBox.question(
                self, "Configured Model Not Found",
                f"The configured model  '{configured_model}'  is not installed in Ollama.\n\n"
                f"Installed models: {', '.join(self._installed_models)}\n\n"
                f"Continue with  '{self._installed_models[0]}'  instead?\n\n"
                f"(Or cancel and open Settings to change the model.)",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            # Temporarily use the first installed model
            self._settings["model"] = self._installed_models[0]
            self._log("WARNING", "OLLAMA",
                      f"Model '{configured_model}' not found — "
                      f"using '{self._installed_models[0]}' instead")

        # Check for interrupted operations
        interrupted = RecoveryService(db).find_interrupted()
        if interrupted:
            QMessageBox.warning(
                self, "Interrupted Operations",
                f"{len(interrupted)} operation(s) were interrupted.\n"
                "Go to Health & Recovery tab and run recovery first.",
            )
            self._tabs.setCurrentIndex(4)
            return

        settings = self._build_naming_settings()
        self._pipeline = SmartRenamePipeline(db, settings)

        self._panel_c.set_buttons_busy(True)
        self._panel_b.update_state("ANALYZING", 0.0)
        self._panel_a.update_task("Analyzing files…", 0.0)
        self._log("INFO", "ANALYZE", f"Analysis started ({settings.model})")

        self._analyze_thread = AnalyzeThread(
            self._pipeline, self._folder,
            self._settings.get("recursive", False),
            self._settings.get("move_duplicates", False),
        )
        self._analyze_thread.progress.connect(self._on_analyze_progress)
        self._analyze_thread.finished_ok.connect(self._on_analyze_done)
        self._analyze_thread.failed.connect(self._on_worker_failed)
        self._analyze_thread.start()

    def _on_analyze_progress(self, done: int, total: int, message: str) -> None:
        pct = done / max(total, 1)
        self._panel_b.update_state("ANALYZING", pct)
        self._panel_a.update_task(message, pct)
        self._panel_b.update_queue(max(0, total - done))
        self._global_progress.setMaximum(max(total, 1))
        self._global_progress.setValue(done)

    def _on_analyze_done(self, report: AnalysisReport) -> None:
        self._panel_c.set_buttons_busy(False)
        self._panel_b.update_state("COMPLETED", 1.0)
        self._panel_a.update_task("Analysis complete", 1.0)
        self._global_progress.setValue(0)
        self._proposals = list(report.proposals)
        self._workspace_panel.update_proposals(self._proposals)

        inv = report.inventory
        actionable = len(report.actionable)
        self._panel_c.update_counts(inv.files_seen, len(inv.duplicate_pairs))
        self._panel_c.add_activity(f"Analysis finished — {actionable} proposals")
        self._log("SUCCESS", "ANALYZE", f"Analysis completed: {actionable} proposal(s)")

        for err in inv.errors:
            self._log("WARNING", "FILE", err)

        self._refresh_state()
        # Switch to workspace
        self._tabs.setCurrentIndex(1)

    # ── Approve / Reject ──────────────────────────────────────────────────────

    def _approve_proposals(self, proposals: list[Proposal]) -> None:
        if self._pipeline is None:
            QMessageBox.warning(self, "No pipeline", "Run Analyze first.")
            return
        approved = 0
        for p in proposals:
            if p.operation_id is None:
                continue
            try:
                self._pipeline.approve(p.operation_id)
                approved += 1
                self._log("INFO", "RENAME", f"Approved: {p.path.name}")
            except Exception as exc:
                self._log("ERROR", "RENAME", f"Could not approve {p.path.name}: {exc}")
        self._status(f"Approved {approved} operation(s).")
        self._refresh_state()

    def _reject_proposals(self, proposals: list[Proposal]) -> None:
        if self._pipeline is None:
            return
        rejected = 0
        for p in proposals:
            if p.operation_id is None:
                continue
            try:
                self._pipeline.reject(p.operation_id)
                rejected += 1
                self._log("INFO", "RENAME", f"Rejected: {p.path.name}")
            except Exception as exc:
                self._log("ERROR", "RENAME", f"Could not reject {p.path.name}: {exc}")
        self._status(f"Rejected {rejected} operation(s).")
        self._refresh_state()

    # ── Execute ───────────────────────────────────────────────────────────────

    def _execute_approved(self) -> None:
        if self._pipeline is None:
            QMessageBox.warning(self, "No pipeline", "Run Analyze first.")
            return
        db = self._db_or_warn()
        if db is None:
            return

        pending_approved = [
            op for op in db.list_operations()
            if op.approval_status == "approved"
            and op.operation_status == "planned"
        ]
        if not pending_approved:
            QMessageBox.information(self, "Nothing to Execute",
                                    "No approved operations found. Approve proposals first.")
            return

        ids = [op.id for op in pending_approved]
        self._panel_c.set_buttons_busy(True)
        self._panel_b.update_state("GENERATING", 0.0)
        self._panel_a.update_task(f"Executing {len(ids)} operation(s)…", 0.0)
        self._log("INFO", "EXECUTE", f"Executing {len(ids)} approved operation(s)")

        self._execute_thread = ExecuteThread(self._pipeline, ids)
        self._execute_thread.progress.connect(self._on_exec_progress)
        self._execute_thread.finished_ok.connect(self._on_exec_done)
        self._execute_thread.failed.connect(self._on_worker_failed)
        self._execute_thread.start()

    def _on_exec_progress(self, done: int, total: int, message: str) -> None:
        pct = done / max(total, 1)
        self._panel_a.update_task(message, pct)
        self._global_progress.setMaximum(max(total, 1))
        self._global_progress.setValue(done)

    def _on_exec_done(self, results: list) -> None:
        self._panel_c.set_buttons_busy(False)
        self._panel_b.update_state("COMPLETED", 1.0)
        self._global_progress.setValue(0)
        ok     = sum(r.ok for r in results)
        failed = [r for r in results if not r.ok]
        self._panel_a.update_task(f"Execution done: {ok} OK, {len(failed)} failed", 1.0)
        self._log("SUCCESS", "EXECUTE", f"Operation complete: {ok} succeeded, {len(failed)} failed")

        for r in failed:
            self._log("ERROR", "EXECUTE", f"{Path(r.old_path).name}: {r.error}")
        for r in results:
            if r.ok:
                self._log("SUCCESS", "RENAME",
                          f"{Path(r.old_path).name} → {Path(r.new_path).name}")

        if failed:
            msg = f"{ok} succeeded, {len(failed)} failed.\n\n"
            msg += "\n".join(
                f"{Path(r.old_path).name}: {r.error}" for r in failed[:8]
            )
            QMessageBox.warning(self, "Execution Report", msg)
        else:
            QMessageBox.information(
                self, "Execution Report",
                f"All {ok} operation(s) completed successfully."
            )
        self._proposals = []
        self._workspace_panel.update_proposals([])
        self._refresh_state()
        self._refresh_history()

    # ── Cancel ────────────────────────────────────────────────────────────────

    def _cancel_operation(self) -> None:
        for thread in (self._scan_thread, self._analyze_thread, self._execute_thread):
            if thread is not None and thread.isRunning():
                thread.requestInterruption()
        self._panel_a.update_task("Cancelled", 0.0)
        self._panel_b.update_state("IDLE")
        self._panel_c.set_buttons_busy(False)
        self._global_progress.setValue(0)
        self._log("WARNING", "SYSTEM", "Operation cancelled by user")

    # ── Worker error ──────────────────────────────────────────────────────────

    def _on_worker_failed(self, message: str) -> None:
        self._panel_c.set_buttons_busy(False)
        self._panel_b.update_state("ERROR")
        self._panel_a.update_task("Error", 0.0)
        self._global_progress.setValue(0)
        self._log("ERROR", "SYSTEM", message)
        QMessageBox.critical(self, "Operation Failed", message)

    # ── Settings ──────────────────────────────────────────────────────────────

    def _open_settings(self) -> None:
        try:
            installed = sorted(list_installed() or [])
        except Exception:
            installed = []
        dlg = SettingsDialog(self._settings, installed, self)
        if dlg.exec():
            self._settings = dlg.settings
            save_settings(self._settings)
            self._apply_settings()
            self._log("INFO", "SYSTEM", "Settings saved")

    def _apply_settings(self) -> None:
        anim = self._settings.get("animations", True)
        self._panel_a.set_animations_enabled(anim)
        self._panel_b.set_animations_enabled(anim)
        self._panel_c.set_animations_enabled(anim)
        self._panel_a.update_scan_mode(self._settings.get("recursive", False))
        self._panel_c.set_recursive(self._settings.get("recursive", False))
        self._panel_a.update_ollama(self._ollama_online, self._settings.get("model", "—"))
        self._panel_b.update_model(self._settings.get("model", "—"))
        self._status_model_lbl.setText(f"Model: {self._settings.get('model', '—')}")
        # Re-probe Ollama with possibly updated host
        self._probe_ollama()

    # ── History ───────────────────────────────────────────────────────────────

    def _refresh_history(self) -> None:
        db = self._db
        if db is None:
            return
        self._history_table.setRowCount(0)
        ops = list(reversed(db.list_operations()))
        counts: list[int] = []
        for op in ops:
            row = self._history_table.rowCount()
            self._history_table.insertRow(row)
            for col, val in enumerate([
                op.id, op.operation_type,
                Path(op.old_path or "").name,
                Path(op.new_path or "").name,
                op.approval_status, op.operation_status,
                op.completed_at or "", op.error_message or "",
            ]):
                self._history_table.setItem(row, col, QTableWidgetItem(str(val)))
            counts.append(1 if op.operation_status == "completed" else 0)
        self._op_history_bar.set_data(counts[-20:])
        self._history_table.resizeColumnsToContents()

    # ── Duplicates ────────────────────────────────────────────────────────────

    def _refresh_duplicates(self) -> None:
        db = self._db
        if db is None:
            return
        self._dup_table.setRowCount(0)
        for dup in db.list_duplicates():
            orig = db.get_file(dup.original_file_id)
            copy = db.get_file(dup.duplicate_file_id)
            row = self._dup_table.rowCount()
            self._dup_table.insertRow(row)
            for col, val in enumerate([
                Path(orig.current_path).name if orig else "?",
                Path(copy.current_path).name if copy else "?",
                dup.sha256[:20] + "…",
                dup.status,
            ]):
                self._dup_table.setItem(row, col, QTableWidgetItem(str(val)))
        self._dup_table.resizeColumnsToContents()

    # ── Health ────────────────────────────────────────────────────────────────

    def _run_health(self, deep: bool) -> None:
        db = self._db_or_warn()
        if db is None:
            return
        issues = check_consistency(db, verify_hashes=deep)
        if not issues:
            self._health_log.setPlainText("Database is consistent.")
            self._log("SUCCESS", "HEALTH", "Database consistency check passed")
        else:
            text = "\n".join(
                f"[{i.severity.upper()}] {i.kind}: {i.detail}"
                for i in issues
            )
            self._health_log.setPlainText(text)
            for issue in issues:
                self._log(
                    "WARNING" if issue.severity == "warning" else "ERROR",
                    "HEALTH", f"{issue.kind}: {issue.detail}",
                )

    def _run_recovery(self) -> None:
        db = self._db_or_warn()
        if db is None:
            return
        actions = RecoveryService(db).recover()
        if not actions:
            self._health_log.setPlainText("No interrupted operations found.")
            self._log("INFO", "RECOVERY", "No interrupted operations found")
        else:
            text = "\n".join(
                f"[{a.outcome.upper()}] operation {a.operation_id}: {a.detail}"
                for a in actions
            )
            self._health_log.setPlainText(text)
            for action in actions:
                self._log(
                    "SUCCESS" if action.outcome == "ok" else "WARNING",
                    "RECOVERY", f"Op {action.operation_id}: {action.detail}",
                )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _build_naming_settings(self) -> NamingSettings:
        return settings_for(
            model       = self._settings.get("model", "qwen3-vl:8b-instruct"),
            image_model = "auto",
            use_ocr     = self._settings.get("ocr", False),
        )

    def _refresh_state(self) -> None:
        db = self._db
        if db is None:
            return
        files    = db.list_files()
        ops      = db.list_operations()
        dups     = db.list_duplicates()
        indexed  = len(files)
        pending  = sum(1 for o in ops if o.approval_status == "pending"
                       and o.operation_status == "planned")
        done_ops = sum(1 for o in ops if o.operation_status == "completed")
        dup_cnt  = len(dups)

        self._panel_a.update_metrics(
            scanned    = indexed,
            indexed    = indexed,
            pending    = pending,
            duplicates = dup_cnt,
            operations = done_ops,
        )
        self._panel_c.update_counts(indexed, dup_cnt)
        self._panel_b.update_queue(pending)

    def _periodic_refresh(self) -> None:
        self._probe_ollama()
        self._refresh_state()

    def _status(self, message: str) -> None:
        bar = self.statusBar()
        if bar:
            bar.showMessage(message)

    def _log(self, severity: str, category: str, message: str) -> None:
        self._log_terminal.append(severity, category, message)

    def _on_tab_changed(self, index: int) -> None:
        if index == 2:
            self._refresh_history()
        elif index == 3:
            self._refresh_duplicates()

    # ── Close ─────────────────────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        # Stop background threads gracefully
        for thread in (
            self._probe_thread, self._scan_thread,
            self._analyze_thread, self._execute_thread,
            self._uptime_thread,
        ):
            if thread is not None and thread.isRunning():
                thread.requestInterruption()
                thread.wait(3000)
        # Stop the managed ollama process (if we launched it)
        if self._serve_thread is not None and self._serve_thread.isRunning():
            self._serve_thread.stop_server()
            self._serve_thread.wait(5000)
        super().closeEvent(event)
