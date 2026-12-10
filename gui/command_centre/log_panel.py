"""
Panel D — System Log Terminal
Futuristic log display with real event categories and colour coding.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import AngularPanel


# ── LogEntry dataclass ────────────────────────────────────────────────────────

class LogEntry:
    __slots__ = ("timestamp", "severity", "category", "message")

    def __init__(
        self,
        severity: str,
        category: str,
        message: str,
        timestamp: Optional[str] = None,
    ) -> None:
        self.timestamp = timestamp or datetime.now().strftime("%H:%M:%S")
        self.severity = severity.upper()
        self.category = category.upper()
        self.message = message

    _COLORS = {
        "INFO":    theme.CYAN,
        "SUCCESS": theme.SUCCESS,
        "WARNING": theme.WARNING,
        "ERROR":   theme.CRITICAL,
        "DEBUG":   theme.TEXT_SEC,
    }

    @property
    def color(self) -> str:
        return self._COLORS.get(self.severity, theme.TEXT_PRI)


# ── LogTerminal ───────────────────────────────────────────────────────────────

class LogTerminal(QWidget):
    """Panel D: System Log Terminal"""

    MAX_ENTRIES = 500

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._entries: list[LogEntry] = []
        self._paused = False
        self._auto_scroll = True
        self._pending: list[LogEntry] = []

        self._flush_timer = QTimer(self)
        self._flush_timer.timeout.connect(self._flush_pending)
        self._flush_timer.start(200)

        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header bar
        header = QWidget()
        header.setFixedHeight(30)
        header.setStyleSheet(
            f"background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER_MID};"
        )
        hbox = QHBoxLayout(header)
        hbox.setContentsMargins(10, 0, 10, 0)
        hbox.setSpacing(10)

        icon = QLabel("▣")
        icon.setStyleSheet(f"color: {theme.CYAN}; font-size: 13px;")
        title = QLabel("SYSTEM LOG")
        title.setObjectName("panel_title")

        hbox.addWidget(icon)
        hbox.addWidget(title)
        hbox.addStretch()

        self._auto_btn = QPushButton("● AUTO")
        self._pause_btn = QPushButton("⏸ PAUSE")
        self._clear_btn = QPushButton("✕ CLEAR")
        self._export_btn = QPushButton("⬇ EXPORT")

        for btn in (self._auto_btn, self._pause_btn, self._clear_btn, self._export_btn):
            btn.setFixedHeight(22)
            btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: 1px solid {theme.BORDER_MID}; "
                f"color: {theme.TEXT_SEC}; font-size: 9px; padding: 0 8px; letter-spacing: 1px; }}"
                f"QPushButton:hover {{ border-color: {theme.CYAN}; color: {theme.CYAN}; }}"
            )
            hbox.addWidget(btn)

        self._auto_btn.clicked.connect(self._toggle_auto_scroll)
        self._pause_btn.clicked.connect(self._toggle_pause)
        self._clear_btn.clicked.connect(self.clear_logs)
        self._export_btn.clicked.connect(self._export_logs)

        layout.addWidget(header)

        # Column headers
        col_header = QWidget()
        col_header.setFixedHeight(22)
        col_header.setStyleSheet(
            f"background: {theme.BG}; border-bottom: 1px solid {theme.TEAL_MID};"
        )
        chbox = QHBoxLayout(col_header)
        chbox.setContentsMargins(10, 0, 10, 0)
        chbox.setSpacing(0)

        for label_text, width in (
            ("TIME", 70), ("TYPE", 75), ("CATEGORY", 90), ("MESSAGE", -1)
        ):
            lbl = QLabel(label_text)
            lbl.setStyleSheet(
                f"color: {theme.CYAN}; font-size: 9px; letter-spacing: 1px; "
                "font-weight: 700; background: transparent;"
            )
            if width > 0:
                lbl.setFixedWidth(width)
            chbox.addWidget(lbl)
        chbox.addStretch()
        layout.addWidget(col_header)

        # Log body
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setStyleSheet(
            f"QPlainTextEdit {{ background: {theme.PANEL}; border: none; "
            f"font-family: 'Share Tech Mono', 'IBM Plex Mono', 'Consolas', monospace; "
            f"font-size: 11px; color: {theme.TEXT_PRI}; padding: 4px 8px; }}"
        )
        self._log_view.setMaximumBlockCount(self.MAX_ENTRIES)
        layout.addWidget(self._log_view, 1)

    # ── Public API ────────────────────────────────────────────────────────────

    def append(
        self,
        severity: str,
        category: str,
        message: str,
    ) -> None:
        entry = LogEntry(severity, category, message)
        self._entries.append(entry)
        if len(self._entries) > self.MAX_ENTRIES:
            self._entries.pop(0)
        if not self._paused:
            self._pending.append(entry)

    def clear_logs(self) -> None:
        self._entries.clear()
        self._pending.clear()
        self._log_view.clear()

    # ── Internal ──────────────────────────────────────────────────────────────

    def _flush_pending(self) -> None:
        if not self._pending:
            return
        entries = self._pending[:]
        self._pending.clear()
        cursor = self._log_view.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        for entry in entries:
            self._append_entry(cursor, entry)

        if self._auto_scroll:
            self._log_view.setTextCursor(cursor)
            self._log_view.ensureCursorVisible()

    def _append_entry(self, cursor: QTextCursor, entry: LogEntry) -> None:
        def _fmt(color: str, bold: bool = False) -> QTextCharFormat:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if bold:
                fmt.setFontWeight(QFont.Weight.Bold)
            return fmt

        fmt_time = _fmt(theme.TEXT_SEC)
        fmt_sev  = _fmt(entry.color, bold=True)
        fmt_cat  = _fmt(theme.TEAL_MID)
        fmt_msg  = _fmt(theme.TEXT_PRI)

        cursor.insertText(f"{entry.timestamp:<10}", fmt_time)
        sev_padded = f"{entry.severity:<8}"
        cursor.insertText(sev_padded, fmt_sev)
        cursor.insertText(f"{entry.category:<12}", fmt_cat)
        cursor.insertText(f"{entry.message}\n", fmt_msg)

    def _toggle_pause(self) -> None:
        self._paused = not self._paused
        self._pause_btn.setText("▶ RESUME" if self._paused else "⏸ PAUSE")

    def _toggle_auto_scroll(self) -> None:
        self._auto_scroll = not self._auto_scroll
        self._auto_btn.setStyleSheet(
            self._auto_btn.styleSheet() +
            (f"QPushButton {{ color: {theme.CYAN}; }}" if self._auto_scroll else "")
        )

    def _export_logs(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Logs", "smartrename_log.csv",
            "CSV files (*.csv);;Text files (*.txt)"
        )
        if not path:
            return
        try:
            if path.endswith(".csv"):
                with open(path, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(["Time", "Severity", "Category", "Message"])
                    for e in self._entries:
                        writer.writerow([e.timestamp, e.severity, e.category, e.message])
            else:
                with open(path, "w", encoding="utf-8") as f:
                    for e in self._entries:
                        f.write(f"{e.timestamp}  {e.severity:<8}  {e.category:<12}  {e.message}\n")
        except OSError as err:
            self.append("ERROR", "SYSTEM", f"Log export failed: {err}")
        else:
            self.append("SUCCESS", "SYSTEM", f"Logs exported to {path}")
