"""Main window: scan, preview AI suggestions, approve individually, execute, review history."""

from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from config import DEFAULT_DB_PATH, IMAGE_EXTS
from database import DatabaseManager, check_consistency
from engines.ollama_client import is_installed, list_installed
from intelligence.model_registry import (
    DEFAULT_MODEL_KEY, IMAGE_AUTO, IMAGE_OFF, MODELS, find_model, missing_models,
    settings_for, vision_models,
)
from intelligence.naming import NamingSettings
from operations import RecoveryService
from pipeline import AnalysisReport, Proposal, SmartRenamePipeline

from . import theme
from .hud import BarStrip, GaugeWidget, GlobeWidget, HudFrame, ReadoutPanel, SquareStrip
from .workers import AnalyzeThread, ExecuteThread

COL_APPROVE, COL_CURRENT, COL_NEW, COL_TYPE, COL_NOTE = range(5)


class MainWindow(QMainWindow):
    def __init__(
        self,
        pipeline_factory: Callable[[NamingSettings], SmartRenamePipeline] | None = None,
        db_path: Path | None = None,
        installed_probe: Callable[[], set[str] | None] = list_installed,
    ):
        super().__init__()
        self.setWindowTitle("SmartRenameAI Lite")
        self.resize(1280, 900)
        self._db_path = Path(db_path or DEFAULT_DB_PATH)
        self._pipeline_factory = pipeline_factory or self._default_pipeline
        self._installed_probe = installed_probe
        self._pipeline: SmartRenamePipeline | None = None
        self._proposals: list[Proposal] = []
        self._thread = None
        self._build_ui()
        self._status("Ready. Nothing changes without your approval.")

    # ----------------------------------------------------------- type-safe helpers
    def _status(self, message: str) -> None:
        bar = self.statusBar()
        if bar is not None:
            bar.showMessage(message)

    def _require_pipeline(self) -> SmartRenamePipeline:
        if self._pipeline is None:
            raise RuntimeError("Analyze a folder first.")
        return self._pipeline

    @staticmethod
    def _stretch_last(table: QTableWidget) -> None:
        header = table.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)

    def _approval_item(self, row: int) -> QTableWidgetItem | None:
        return self.table.item(row, COL_APPROVE)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 10, 16, 8)
        layout.setSpacing(8)

        # ---- HUD hero: gauges | globe | gauges --------------------------
        self.g_scanned = GaugeWidget("FILES SCANNED")
        self.g_proposed = GaugeWidget("PROPOSED")
        self.g_dups = GaugeWidget("DUPLICATES")
        self.g_applied = GaugeWidget("APPLIED")
        self.readout_l, self.readout_r = ReadoutPanel(), ReadoutPanel()
        self.globe = GlobeWidget()
        self.bars = BarStrip()

        banner = QLabel("SMARTRENAME AI LITE")
        banner.setObjectName("banner")
        banner_font = QFont("Segoe UI", 10, QFont.Weight.Bold)
        banner_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 3)
        banner.setFont(banner_font)
        banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tagline = QLabel("UNDERSTAND FILES  /  ORGANIZE INTELLIGENTLY  /  STAY IN CONTROL")
        tagline.setObjectName("readout")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)

        left = QVBoxLayout()
        left.addWidget(self.g_scanned)
        left.addWidget(self.g_proposed)
        left.addWidget(self.readout_l)
        left.addWidget(SquareStrip(2, 12))
        left.addStretch(1)
        right = QVBoxLayout()
        right.addWidget(self.g_dups)
        right.addWidget(self.g_applied)
        right.addWidget(self.readout_r)
        right.addWidget(SquareStrip(2, 12))
        right.addStretch(1)
        center = QVBoxLayout()
        center.addWidget(banner, 0, Qt.AlignmentFlag.AlignHCenter)
        center.addWidget(tagline)
        center.addWidget(self.globe, 1)

        hero = QHBoxLayout()
        hero.addLayout(left)
        hero.addLayout(center, 1)
        hero.addLayout(right)
        layout.addLayout(hero, 3)
        layout.addWidget(self.bars)
        self._update_hud(0, 0, 0, 0)

        # ---- controls ---------------------------------------------------
        bar = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("Select a folder to analyze…")
        browse = QPushButton("Browse")
        browse.clicked.connect(self._browse)
        self.model_combo = QComboBox()
        self.image_combo = QComboBox()
        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setToolTip("Re-check which models are installed in Ollama")
        self.refresh_btn.clicked.connect(self._populate_model_combos)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        self._populate_model_combos()
        self.recursive_box = QCheckBox("Recursive")
        self.dup_box = QCheckBox("Move duplicates")
        self.analyze_btn = QPushButton("ANALYZE")
        self.analyze_btn.setObjectName("primary")
        self.analyze_btn.clicked.connect(self.start_analysis)
        for widget in (self.folder_edit, browse):
            bar.addWidget(widget)
        bar.setStretch(0, 1)
        layout.addLayout(bar)

        models_bar = QHBoxLayout()
        for widget in (QLabel("MODEL"), self.model_combo, QLabel("IMAGES"), self.image_combo, self.refresh_btn):
            models_bar.addWidget(widget)
        models_bar.addStretch(1)
        for widget in (self.recursive_box, self.dup_box, self.analyze_btn):
            models_bar.addWidget(widget)
        layout.addLayout(models_bar)

        self.progress = QProgressBar()
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_proposals_tab(), "PROPOSALS")
        self.history_table = self._make_table(["ID", "Type", "From", "To", "Approval", "Status", "Error"])
        self.tabs.addTab(self.history_table, "HISTORY")
        self.dup_table = self._make_table(["Original", "Duplicate", "SHA-256", "Status"])
        self.tabs.addTab(self.dup_table, "DUPLICATES")
        self.tabs.addTab(self._build_health_tab(), "HEALTH")
        self.tabs.currentChanged.connect(self._on_tab_changed)

        frame = HudFrame()
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(10, 10, 10, 10)
        frame_layout.addWidget(self.tabs)
        layout.addWidget(frame, 4)
        self.setCentralWidget(root)

    def _update_hud(self, scanned: int, proposed: int, dups: int, applied: int) -> None:
        self.g_scanned.set_value(scanned, max(scanned, 1))
        self.g_proposed.set_value(proposed, max(scanned, 1))
        self.g_dups.set_value(dups, max(scanned, 1))
        self.g_applied.set_value(applied, max(proposed, 1))
        combo = getattr(self, "model_combo", None)  # HUD is first drawn before the controls exist
        model_name = find_model(str(combo.currentData() if combo else DEFAULT_MODEL_KEY)).label[:16]
        self.readout_l.set_lines([("MODEL", model_name), ("MODE", "OFFLINE"), ("OVERWRITE", "BLOCKED")])
        self.readout_r.set_lines([("APPROVAL", "REQUIRED"), ("HASH", "SHA-256"), ("JOURNAL", "SQLITE")])

    def _build_proposals_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)

        self.table = self._make_table(["Approve", "Current name", "Suggested name", "Type", "Note"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._show_detail)

        self.detail = QLabel("Select a row to see the full paths and the AI's description.")
        self.detail.setObjectName("detail")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.preview = QLabel()
        self.preview.setFixedSize(220, 160)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.addWidget(self.preview)
        side_layout.addWidget(self.detail, 1)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self.table)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        box.addWidget(splitter, 1)

        buttons = QHBoxLayout()
        all_btn, none_btn = QPushButton("Check all"), QPushButton("Uncheck all")
        all_btn.clicked.connect(lambda: self._set_all_checked(True))
        none_btn.clicked.connect(lambda: self._set_all_checked(False))
        self.reject_btn = QPushButton("Reject unchecked")
        self.reject_btn.setObjectName("danger")
        self.reject_btn.clicked.connect(self.reject_unchecked)
        self.run_btn = QPushButton("Approve && Execute checked")
        self.run_btn.setObjectName("primary")
        self.run_btn.clicked.connect(self.approve_and_execute)
        for widget in (all_btn, none_btn):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        buttons.addWidget(self.reject_btn)
        buttons.addWidget(self.run_btn)
        box.addLayout(buttons)
        self._set_actions_enabled(False)
        return page

    def _build_health_tab(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        row = QHBoxLayout()
        check = QPushButton("Run consistency check")
        check.clicked.connect(lambda: self.run_health_check(False))
        deep = QPushButton("Deep check (re-hash files)")
        deep.clicked.connect(lambda: self.run_health_check(True))
        recover = QPushButton("Recover interrupted operations")
        recover.clicked.connect(self.run_recovery)
        for widget in (check, deep, recover):
            row.addWidget(widget)
        row.addStretch(1)
        self.health_log = QPlainTextEdit()
        self.health_log.setReadOnly(True)
        box.addLayout(row)
        box.addWidget(self.health_log, 1)
        return page

    @staticmethod
    def _make_table(headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        vertical = table.verticalHeader()
        if vertical is not None:
            vertical.setVisible(False)
        horizontal = table.horizontalHeader()
        if horizontal is not None:
            horizontal.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
            horizontal.setStretchLastSection(True)
        return table

    # ------------------------------------------------------------ pipeline
    def _default_pipeline(self, settings: NamingSettings) -> SmartRenamePipeline:
        return SmartRenamePipeline(DatabaseManager(self._db_path), settings)

    def _current_settings(self) -> NamingSettings:
        return settings_for(
            str(self.model_combo.currentData() or DEFAULT_MODEL_KEY),
            str(self.image_combo.currentData() or IMAGE_AUTO),
        )

    def _get_pipeline(self, settings: NamingSettings) -> SmartRenamePipeline:
        # Rebuilt per analysis so a changed model choice takes effect.
        self._pipeline = self._pipeline_factory(settings)
        return self._pipeline

    # --------------------------------------------------------- model choice
    def _populate_model_combos(self) -> None:
        """Fill both dropdowns; the installed state comes from Ollama (if reachable)."""
        installed = self._installed_probe()
        keep_model = self.model_combo.currentData()
        keep_image = self.image_combo.currentData()

        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        for spec in MODELS:
            state = {True: "installed", False: "not installed", None: "status unknown"}[is_installed(spec.tag, installed)]
            self.model_combo.addItem(f"{spec.label}  ({state})", spec.key)
            self.model_combo.setItemData(self.model_combo.count() - 1,
                                         f"ollama pull {spec.tag}\n{spec.note}", Qt.ItemDataRole.ToolTipRole)
        self._select(self.model_combo, keep_model or DEFAULT_MODEL_KEY)
        self.model_combo.blockSignals(False)

        self.image_combo.clear()
        self.image_combo.addItem("Auto", IMAGE_AUTO)
        for spec in vision_models():
            self.image_combo.addItem(spec.label, spec.key)
        self.image_combo.addItem("Skip images", IMAGE_OFF)
        self.image_combo.setToolTip("Auto: use the main model for images if it can see them, "
                                    "otherwise Qwen2.5-VL 7B.")
        self._select(self.image_combo, keep_image or IMAGE_AUTO)
        self._on_model_changed()

    @staticmethod
    def _select(combo: QComboBox, data) -> None:
        index = combo.findData(data)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def _on_model_changed(self) -> None:
        self._update_hud(self.g_scanned.value, self.g_proposed.value, self.g_dups.value, self.g_applied.value)

    # ------------------------------------------------------------- actions
    def _browse(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Select folder")
        if folder:
            self.folder_edit.setText(folder)

    def start_analysis(self) -> None:
        folder = Path(self.folder_edit.text().strip()).expanduser()
        if not folder.is_dir():
            QMessageBox.warning(self, "Folder not found", "Choose an existing folder first.")
            return
        settings = self._current_settings()
        missing = missing_models(settings, self._installed_probe())
        if missing:
            QMessageBox.warning(
                self, "Model not installed",
                "Ollama does not have: " + ", ".join(missing) + "\n\nInstall it in a terminal, then press Refresh:\n"
                + "\n".join(f"    ollama pull {tag}" for tag in missing))
            self._populate_model_combos()
            return
        pipeline = self._get_pipeline(settings)
        interrupted = RecoveryService(pipeline.database).find_interrupted()
        if interrupted:
            QMessageBox.warning(
                self, "Interrupted operations",
                f"{len(interrupted)} operation(s) were interrupted earlier.\n"
                "Open the Health tab and run recovery before continuing.")
            self.tabs.setCurrentIndex(3)
            return
        if folder.resolve() in pipeline.database.db_path.parents:
            QMessageBox.warning(self, "Database location",
                                "The database lives inside the selected folder. Pick a different folder.")
            return

        self._set_busy(True, "Scanning and analyzing…")
        thread = AnalyzeThread(pipeline, folder, self.recursive_box.isChecked(), self.dup_box.isChecked())
        thread.progress.connect(self._on_progress)
        thread.finished_ok.connect(self._on_analysis_done)
        thread.failed.connect(self._on_failed)
        self._thread = thread
        thread.start()

    def _on_progress(self, done: int, total: int, message: str) -> None:
        self.progress.setMaximum(max(total, 1))
        self.progress.setValue(done)
        self._status(message)

    def _on_analysis_done(self, report: AnalysisReport) -> None:
        self._set_busy(False)
        self._proposals = list(report.proposals)
        self._fill_proposals()
        inv = report.inventory
        self._status(
            f"{inv.files_seen} files scanned, {len(report.actionable)} proposed change(s), "
            f"{len(inv.duplicate_pairs)} new duplicate pair(s), {len(inv.errors)} warning(s).")
        self._set_actions_enabled(bool(report.actionable))
        self._update_hud(inv.files_seen, len(report.actionable), len(inv.duplicate_pairs), 0)
        self.tabs.setCurrentIndex(0)

    def _on_failed(self, message: str) -> None:
        self._set_busy(False)
        self._status("Failed.")
        QMessageBox.critical(self, "Something went wrong", message)

    def _fill_proposals(self) -> None:
        self.table.setRowCount(0)
        for proposal in self._proposals:
            row = self.table.rowCount()
            self.table.insertRow(row)
            check = QTableWidgetItem()
            if proposal.operation_id is not None:
                check.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                check.setCheckState(Qt.CheckState.Unchecked)  # approval is always opt-in
            else:
                check.setFlags(Qt.ItemFlag.NoItemFlags)
            self.table.setItem(row, COL_APPROVE, check)
            self.table.setItem(row, COL_CURRENT, QTableWidgetItem(proposal.path.name))
            self.table.setItem(row, COL_NEW, QTableWidgetItem(proposal.new_path.name if proposal.new_path else "—"))
            self.table.setItem(row, COL_TYPE, QTableWidgetItem(proposal.operation_type if proposal.operation_id else "—"))
            self.table.setItem(row, COL_NOTE, QTableWidgetItem(proposal.note))
        self.table.resizeColumnsToContents()
        self._stretch_last(self.table)

    def _checked_rows(self, checked: bool) -> list[Proposal]:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        rows = []
        for row, proposal in enumerate(self._proposals):
            item = self._approval_item(row)
            if proposal.operation_id is None or item is None:
                continue
            if item.checkState() == state:
                rows.append(proposal)
        return rows

    def _set_all_checked(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row, proposal in enumerate(self._proposals):
            item = self._approval_item(row)
            if proposal.operation_id is not None and item is not None:
                item.setCheckState(state)

    def approve_and_execute(self) -> None:
        selected = self._checked_rows(True)
        if not selected:
            QMessageBox.information(self, "Nothing checked", "Check the changes you approve first.")
            return
        preview = "\n".join(
            f"{p.path.name}  →  {p.new_path.name if p.new_path else '?'}" for p in selected[:8])
        more = f"\n…and {len(selected) - 8} more" if len(selected) > 8 else ""
        answer = QMessageBox.question(
            self, "Confirm changes",
            f"Apply {len(selected)} change(s)? Existing files are never overwritten.\n\n{preview}{more}")
        if answer != QMessageBox.StandardButton.Yes:
            return

        pipeline = self._require_pipeline()
        ids: list[int] = []
        for proposal in selected:
            operation_id = proposal.operation_id
            if operation_id is None:
                continue
            try:
                pipeline.approve(operation_id)
                ids.append(operation_id)
            except Exception as exc:
                QMessageBox.warning(self, "Could not approve", f"{proposal.path.name}: {exc}")

        self._set_busy(True, "Executing approved operations…")
        thread = ExecuteThread(pipeline, ids)
        thread.progress.connect(self._on_progress)
        thread.finished_ok.connect(self._on_execution_done)
        thread.failed.connect(self._on_failed)
        self._thread = thread
        thread.start()

    def reject_unchecked(self) -> None:
        rejected = 0
        pipeline = self._require_pipeline()
        for proposal in self._checked_rows(False):
            if proposal.operation_id is None:
                continue
            try:
                pipeline.reject(proposal.operation_id)
                rejected += 1
            except Exception:
                pass
        self._status(f"Rejected {rejected} change(s).")
        self._refresh_history()

    def _on_execution_done(self, results) -> None:
        self._set_busy(False)
        ok = sum(r.ok for r in results)
        failed = [r for r in results if not r.ok]
        text = f"{ok} succeeded, {len(failed)} failed."
        if failed:
            text += "\n\n" + "\n".join(f"{Path(r.old_path).name}: {r.error}" for r in failed[:8])
        self._update_hud(self.g_scanned.value, self.g_proposed.value, self.g_dups.value, ok)
        QMessageBox.information(self, "Execution report", text)
        self._status(text.splitlines()[0])
        self._proposals = []
        self.table.setRowCount(0)
        self._set_actions_enabled(False)
        self._refresh_history()
        self.tabs.setCurrentIndex(1)

    # ---------------------------------------------------- detail / history
    def _show_detail(self) -> None:
        selection = self.table.selectionModel()
        rows = selection.selectedRows() if selection is not None else []
        if not rows or rows[0].row() >= len(self._proposals):
            return
        p = self._proposals[rows[0].row()]
        lines = [f"<b>From:</b> {p.path}"]
        if p.new_path:
            lines.append(f"<b>To:</b> {p.new_path}")
        if p.summary:
            lines.append(f"<b>AI description:</b> {p.summary}")
        if p.note:
            lines.append(f"<b>Note:</b> {p.note}")
        self.detail.setText("<br><br>".join(lines))
        if p.path.suffix.lower() in IMAGE_EXTS and p.path.is_file():
            pixmap = QPixmap(str(p.path))
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        else:
            self.preview.clear()

    def _on_tab_changed(self, index: int) -> None:
        if index == 1:
            self._refresh_history()
        elif index == 2:
            self._refresh_duplicates()

    def _database(self) -> DatabaseManager | None:
        return self._pipeline.database if self._pipeline else (
            DatabaseManager(self._db_path) if self._db_path.exists() else None)

    def _refresh_history(self) -> None:
        db = self._database()
        self.history_table.setRowCount(0)
        if db is None:
            return
        for op in reversed(db.list_operations()):
            row = self.history_table.rowCount()
            self.history_table.insertRow(row)
            values = [op.id, op.operation_type, Path(op.old_path or "").name, Path(op.new_path or "").name,
                      op.approval_status, op.operation_status, op.error_message or ""]
            for col, value in enumerate(values):
                self.history_table.setItem(row, col, QTableWidgetItem(str(value)))
        self.history_table.resizeColumnsToContents()

    def _refresh_duplicates(self) -> None:
        db = self._database()
        self.dup_table.setRowCount(0)
        if db is None:
            return
        for dup in db.list_duplicates():
            original, copy = db.get_file(dup.original_file_id), db.get_file(dup.duplicate_file_id)
            row = self.dup_table.rowCount()
            self.dup_table.insertRow(row)
            values = [original.current_path if original else "?", copy.current_path if copy else "?",
                      dup.sha256[:16] + "…", dup.status]
            for col, value in enumerate(values):
                self.dup_table.setItem(row, col, QTableWidgetItem(value))
        self.dup_table.resizeColumnsToContents()

    # -------------------------------------------------------------- health
    def run_health_check(self, deep: bool) -> None:
        db = self._database()
        if db is None:
            self.health_log.setPlainText("No database yet. Analyze a folder first.")
            return
        issues = check_consistency(db, verify_hashes=deep)
        if not issues:
            self.health_log.setPlainText("Database is consistent.")
        else:
            self.health_log.setPlainText("\n".join(f"[{i.severity.upper()}] {i.kind}: {i.detail}" for i in issues))

    def run_recovery(self) -> None:
        db = self._database()
        if db is None:
            self.health_log.setPlainText("No database yet.")
            return
        actions = RecoveryService(db).recover()
        self.health_log.setPlainText(
            "\n".join(f"[{a.outcome.upper()}] operation {a.operation_id}: {a.detail}" for a in actions)
            or "No interrupted operations found.")

    # ------------------------------------------------------------- helpers
    def _set_busy(self, busy: bool, message: str = "") -> None:
        self.analyze_btn.setEnabled(not busy)
        for widget in (self.model_combo, self.image_combo, self.refresh_btn):
            widget.setEnabled(not busy)
        self.globe.set_busy(busy)
        self.bars.set_busy(busy)
        self.run_btn.setEnabled(not busy and bool(self._proposals))
        self.reject_btn.setEnabled(not busy and bool(self._proposals))
        if busy:
            self.progress.setValue(0)
            self._status(message)

    def _set_actions_enabled(self, enabled: bool) -> None:
        self.run_btn.setEnabled(enabled)
        self.reject_btn.setEnabled(enabled)

    def closeEvent(self, event) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.requestInterruption()
            self._thread.wait(5000)
        super().closeEvent(event)
