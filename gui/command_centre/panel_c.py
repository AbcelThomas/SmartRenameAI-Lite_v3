"""
Panel C — File Operations
Folder selection, scan controls, index/analyze, recent activity, duplicate count.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QFileDialog, QHBoxLayout, QLabel,
    QPushButton, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import AngularPanel, MetricBlock, SegmentedProgressBar, StatusLED


class _ActivityItem(QWidget):
    """Single recent-activity line with a checkmark icon."""

    def __init__(self, text: str, ok: bool = True, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 1, 0, 1)
        layout.setSpacing(6)

        icon = QLabel("✓" if ok else "✗")
        icon.setStyleSheet(
            f"color: {theme.SUCCESS if ok else theme.CRITICAL}; font-size: 11px;"
        )
        icon.setFixedWidth(14)

        msg = QLabel(text)
        msg.setStyleSheet(f"color: {theme.TEXT_PRI}; font-size: 10px;")
        msg.setWordWrap(False)

        layout.addWidget(icon)
        layout.addWidget(msg)
        layout.addStretch()


class FileOperationsPanel(QWidget):
    """Panel C — File Operations"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._activity_items: list[str] = []
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header
        header = QWidget()
        header.setFixedHeight(30)
        header.setStyleSheet(
            f"background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER_MID};"
        )
        hbox = QHBoxLayout(header)
        hbox.setContentsMargins(10, 0, 10, 0)
        icon = QLabel("⚙")
        icon.setStyleSheet(f"color: {theme.CYAN}; font-size: 13px;")
        title = QLabel("FILE OPERATIONS")
        title.setObjectName("panel_title")
        hbox.addWidget(icon)
        hbox.addWidget(title)
        hbox.addStretch()
        root.addWidget(header)

        body = QWidget()
        body.setStyleSheet(f"background: {theme.PANEL};")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(10, 8, 10, 8)
        body_layout.setSpacing(8)

        # ── Selected folder ────────────────────────────────────────────────────
        folder_lbl = QLabel("Selected Folder")
        folder_lbl.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        self._folder_label = QLabel("—")
        self._folder_label.setObjectName("mono")
        self._folder_label.setWordWrap(True)

        body_layout.addWidget(folder_lbl)
        body_layout.addWidget(self._folder_label)

        # ── Scanner status ─────────────────────────────────────────────────────
        scan_hdr = QLabel("Scanner Status")
        scan_hdr.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        body_layout.addWidget(scan_hdr)

        scan_row = QHBoxLayout()
        scan_row.setSpacing(8)
        self._scan_led = StatusLED("idle")
        self._scan_led.setFixedSize(10, 10)
        self._scan_status_lbl = QLabel("IDLE")
        self._scan_status_lbl.setObjectName("status_offline")
        self._scan_progress = SegmentedProgressBar(segments=25)
        self._scan_pct = QLabel("0%")
        self._scan_pct.setStyleSheet(
            f"color: {theme.CYAN_EL}; font-family: 'Orbitron', monospace; font-size: 10px; min-width: 32px;"
        )
        scan_row.addWidget(self._scan_led)
        scan_row.addWidget(self._scan_status_lbl)
        scan_row.addWidget(self._scan_progress, 1)
        scan_row.addWidget(self._scan_pct)
        body_layout.addLayout(scan_row)

        # ── Metrics row (indexed / duplicates) ────────────────────────────────
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(8)

        self._indexed_block = MetricBlock("Indexed Files", "0")
        self._dups_block    = MetricBlock("Duplicates",    "0", theme.WARNING)

        self._indexed_block.setMinimumHeight(55)
        self._dups_block.setMinimumHeight(55)

        metrics_row.addWidget(self._indexed_block, 1)
        metrics_row.addWidget(self._dups_block, 1)
        body_layout.addLayout(metrics_row)

        # ── Main action buttons + Recent activity (side by side) ──────────────
        lower = QHBoxLayout()
        lower.setSpacing(10)

        # Buttons column
        btn_col = QVBoxLayout()
        btn_col.setSpacing(5)

        self._btn_folder  = self._make_btn("⬚  Select Folder",  "action_btn")
        self._btn_scan    = self._make_btn("▶  Scan",            "primary")
        self._btn_index   = self._make_btn("⬡  Index",           "action_btn")
        self._btn_analyze = self._make_btn("⬢  Analyze",         "action_btn")
        self._btn_cancel  = self._make_btn("■  Cancel",          "cancel_btn")

        self._recursive_check = QCheckBox("Recursive")
        self._recursive_check.setStyleSheet(f"color: {theme.TEXT_PRI}; font-size: 11px;")

        for w in (self._btn_folder, self._btn_scan, self._recursive_check,
                  self._btn_index, self._btn_analyze, self._btn_cancel):
            btn_col.addWidget(w)
        btn_col.addStretch()

        # Recent activity column
        activity_col = QVBoxLayout()
        activity_col.setSpacing(4)
        act_lbl = QLabel("Recent Activity")
        act_lbl.setStyleSheet(f"color: {theme.TEXT_HEAD}; font-size: 10px; font-weight: 700;")
        activity_col.addWidget(act_lbl)

        self._activity_container = QVBoxLayout()
        self._activity_container.setSpacing(0)
        activity_col.addLayout(self._activity_container)
        activity_col.addStretch()

        # Brand watermark
        brand_lbl = QLabel("SmartRenameAI\nLite")
        brand_lbl.setStyleSheet(
            f"color: {theme.TEAL_MID}; font-family: 'Orbitron', sans-serif; "
            "font-size: 11px; font-weight: 700; letter-spacing: 2px;"
        )
        brand_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        activity_col.addWidget(brand_lbl)

        lower.addLayout(btn_col)
        lower.addLayout(activity_col, 1)

        body_layout.addLayout(lower, 1)

        root.addWidget(body, 1)

    @staticmethod
    def _make_btn(text: str, obj_name: str = "") -> QPushButton:
        btn = QPushButton(text)
        btn.setFixedHeight(32)
        if obj_name:
            btn.setObjectName(obj_name)
        return btn

    # ── Wire callbacks (called by MainWindow) ──────────────────────────────────

    def connect_actions(
        self,
        on_select_folder: Callable[[], None],
        on_scan: Callable[[], None],
        on_index: Callable[[], None],
        on_analyze: Callable[[], None],
        on_cancel: Callable[[], None],
        on_recursive_toggle: Callable[[bool], None],
    ) -> None:
        self._btn_folder.clicked.connect(on_select_folder)
        self._btn_scan.clicked.connect(on_scan)
        self._btn_index.clicked.connect(on_index)
        self._btn_analyze.clicked.connect(on_analyze)
        self._btn_cancel.clicked.connect(on_cancel)
        self._recursive_check.toggled.connect(on_recursive_toggle)

    # ── Public update API ─────────────────────────────────────────────────────

    def update_folder(self, path: str) -> None:
        self._folder_label.setText(path or "—")

    def update_scan_progress(self, state: str, progress: float) -> None:
        """state: 'idle'|'scanning'|'completed'|'error'"""
        led_state = {
            "idle":      "idle",
            "scanning":  "active",
            "completed": "online",
            "error":     "offline",
        }.get(state.lower(), "idle")

        label_map = {
            "idle":      ("IDLE",       "status_offline"),
            "scanning":  ("SCANNING",   "status_warn"),
            "completed": ("COMPLETED",  "status_online"),
            "error":     ("ERROR",      "status_offline"),
        }
        label_text, obj_name = label_map.get(state.lower(), ("IDLE", "status_offline"))

        self._scan_led.set_state(led_state)
        self._scan_status_lbl.setText(label_text)
        self._scan_status_lbl.setObjectName(obj_name)
        self._scan_status_lbl.style().unpolish(self._scan_status_lbl)
        self._scan_status_lbl.style().polish(self._scan_status_lbl)

        self._scan_progress.set_value(progress)
        self._scan_pct.setText(f"{int(progress * 100)}%")

    def update_counts(self, indexed: int, duplicates: int) -> None:
        self._indexed_block.set_value(f"{indexed:,}")
        self._dups_block.set_value(
            str(duplicates),
            theme.WARNING if duplicates > 0 else theme.CYAN_EL,
        )

    def set_recursive(self, value: bool) -> None:
        self._recursive_check.blockSignals(True)
        self._recursive_check.setChecked(value)
        self._recursive_check.blockSignals(False)

    def add_activity(self, text: str, ok: bool = True) -> None:
        self._activity_items.append(text)
        if len(self._activity_items) > 5:
            self._activity_items.pop(0)
        self._rebuild_activity()

    def _rebuild_activity(self) -> None:
        # Remove old widgets
        while self._activity_container.count():
            item = self._activity_container.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for text in self._activity_items:
            self._activity_container.addWidget(_ActivityItem(text, ok=True))

    def set_buttons_busy(self, busy: bool) -> None:
        self._btn_scan.setEnabled(not busy)
        self._btn_index.setEnabled(not busy)
        self._btn_analyze.setEnabled(not busy)
        self._btn_folder.setEnabled(not busy)
        self._btn_cancel.setEnabled(busy)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._scan_led.set_animations_enabled(enabled)
