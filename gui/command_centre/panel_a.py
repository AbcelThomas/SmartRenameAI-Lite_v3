"""
Panel A — System Overview
Displays real application metrics from the database and services.
"""
from __future__ import annotations

from typing import Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import AngularPanel, MetricBlock, SegmentedProgressBar, StatusLED


class _StatusRow(QWidget):
    """Single status row: LED + key label + value label."""

    def __init__(
        self,
        label: str,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self._led = StatusLED("idle")
        layout.addWidget(self._led)

        lbl = QLabel(label)
        lbl.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        layout.addWidget(lbl)

        self._value_lbl = QLabel("—")
        self._value_lbl.setObjectName("status_offline")
        layout.addWidget(self._value_lbl)
        layout.addStretch()

    def set_status(self, state: str, text: str) -> None:
        self._led.set_state(state)
        self._value_lbl.setText(text)
        if state == "online":
            self._value_lbl.setObjectName("status_online")
        elif state == "offline":
            self._value_lbl.setObjectName("status_offline")
        else:
            self._value_lbl.setObjectName("status_warn")
        # Force style refresh
        self._value_lbl.style().unpolish(self._value_lbl)
        self._value_lbl.style().polish(self._value_lbl)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._led.set_animations_enabled(enabled)


# ── Ollama toggle button ──────────────────────────────────────────────────────

_BTN_START_SS = (
    f"QPushButton {{"
    f"  background: {theme.TEAL_DARK};"
    f"  border: 1px solid {theme.TEAL_MID};"
    f"  color: {theme.CYAN_EL};"
    f"  font-size: 10px; font-weight: 700;"
    f"  letter-spacing: 1px; padding: 2px 8px;"
    f"  border-radius: 2px;"
    f"}}"
    f"QPushButton:hover {{"
    f"  border-color: {theme.CYAN}; color: white;"
    f"  background: #0E2830;"
    f"}}"
)

_BTN_STOP_SS = (
    f"QPushButton {{"
    f"  background: {theme.CRITICAL_DIM};"
    f"  border: 1px solid {theme.CRITICAL};"
    f"  color: {theme.CRITICAL};"
    f"  font-size: 10px; font-weight: 700;"
    f"  letter-spacing: 1px; padding: 2px 8px;"
    f"  border-radius: 2px;"
    f"}}"
    f"QPushButton:hover {{"
    f"  background: #3A0A0A; color: white;"
    f"}}"
)

_BTN_BUSY_SS = (
    f"QPushButton {{"
    f"  background: {theme.PANEL};"
    f"  border: 1px solid {theme.WARNING};"
    f"  color: {theme.WARNING};"
    f"  font-size: 10px; font-weight: 700;"
    f"  letter-spacing: 1px; padding: 2px 8px;"
    f"  border-radius: 2px;"
    f"}}"
)

# Expose CRITICAL_DIM from theme (might not be there if theme is older)
if not hasattr(theme, "CRITICAL_DIM"):
    theme.CRITICAL_DIM = "#6A1A1A"  # type: ignore[attr-defined]


class SystemOverviewPanel(QWidget):
    """Panel A — System Overview"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header bar
        header = QWidget()
        header.setFixedHeight(30)
        header.setStyleSheet(
            f"background: {theme.PANEL}; border-bottom: 1px solid {theme.BORDER_MID};"
        )
        hbox = QHBoxLayout(header)
        hbox.setContentsMargins(10, 0, 10, 0)

        icon = QLabel("◈")
        icon.setStyleSheet(f"color: {theme.CYAN}; font-size: 13px;")
        title = QLabel("SMARTRENAMEAI LITE  v3.0")
        title.setObjectName("panel_title")
        sub = QLabel("SYSTEM OVERVIEW")
        sub.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 9px; letter-spacing: 2px;")

        # Active status squares (like the reference top-right squares)
        sq1 = QLabel("▮▮")
        sq1.setStyleSheet(f"color: {theme.CYAN}; font-size: 10px;")

        hbox.addWidget(icon)
        hbox.addWidget(title)
        hbox.addStretch()
        hbox.addWidget(sub)
        hbox.addSpacing(8)
        hbox.addWidget(sq1)
        root.addWidget(header)

        body = QWidget()
        body.setStyleSheet(f"background: {theme.PANEL};")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(10, 8, 10, 8)
        body_layout.setSpacing(8)

        # ── Metric row (6 blocks) ──────────────────────────────────────────────
        metric_row = QHBoxLayout()
        metric_row.setSpacing(4)

        self._m_scanned   = MetricBlock("Files Scanned",  "0")
        self._m_indexed   = MetricBlock("Indexed",        "0")
        self._m_pending   = MetricBlock("Pending",        "0", theme.WARNING)
        self._m_dups      = MetricBlock("Duplicates",     "0", theme.WARNING)
        self._m_ops       = MetricBlock("Operations",     "0", theme.SUCCESS)
        self._m_uptime    = MetricBlock("Uptime",         "00:00:00")

        for m in (self._m_scanned, self._m_indexed, self._m_pending,
                  self._m_dups, self._m_ops, self._m_uptime):
            m.setMinimumHeight(60)
            metric_row.addWidget(m)

        body_layout.addLayout(metric_row)

        # ── Status row ────────────────────────────────────────────────────────
        status_row = QHBoxLayout()
        status_row.setSpacing(10)

        self._ollama_status = _StatusRow("Ollama Status")
        self._db_status     = _StatusRow("Database")
        self._scan_status   = _StatusRow("Recursive Scan")

        # Ollama serve toggle button — sits right next to the Ollama status
        self._ollama_toggle_btn = QPushButton("⏻  START")
        self._ollama_toggle_btn.setFixedHeight(22)
        self._ollama_toggle_btn.setFixedWidth(76)
        self._ollama_toggle_btn.setToolTip(
            "Start ollama serve in the background.\n"
            "Click again to stop the server."
        )
        self._ollama_toggle_btn.setStyleSheet(_BTN_START_SS)
        self._ollama_toggle_btn.clicked.connect(self._on_toggle_clicked)
        self._ollama_toggle_callback: Optional[Callable[[bool], None]] = None

        ollama_col = QHBoxLayout()
        ollama_col.setSpacing(6)
        ollama_col.addWidget(self._ollama_status)
        ollama_col.addWidget(self._ollama_toggle_btn)

        status_row.addLayout(ollama_col)
        status_row.addWidget(self._db_status)
        status_row.addWidget(self._scan_status)
        status_row.addStretch()

        body_layout.addLayout(status_row)

        # Model label
        model_row = QHBoxLayout()
        m_lbl = QLabel("Model")
        m_lbl.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        self._model_label = QLabel("—")
        self._model_label.setObjectName("mono")
        model_row.addWidget(m_lbl)
        model_row.addWidget(self._model_label)
        model_row.addStretch()
        body_layout.addLayout(model_row)

        # ── Current task ──────────────────────────────────────────────────────
        task_lbl = QLabel("Current Task:")
        task_lbl.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        self._task_label = QLabel("Idle")
        self._task_label.setObjectName("mono")

        task_row = QHBoxLayout()
        task_row.addWidget(task_lbl)
        task_row.addWidget(self._task_label)
        task_row.addStretch()
        body_layout.addLayout(task_row)

        self._progress_bar = SegmentedProgressBar(segments=30)
        self._progress_pct = QLabel("0%")
        self._progress_pct.setStyleSheet(
            f"color: {theme.CYAN_EL}; font-family: 'Orbitron', monospace; "
            "font-size: 11px; min-width: 36px;"
        )
        pbar_row = QHBoxLayout()
        pbar_row.addWidget(self._progress_bar, 1)
        pbar_row.addWidget(self._progress_pct)
        body_layout.addLayout(pbar_row)

        root.addWidget(body, 1)

    # ── Public update API ─────────────────────────────────────────────────────

    def update_metrics(
        self,
        scanned: int = 0,
        indexed: int = 0,
        pending: int = 0,
        duplicates: int = 0,
        operations: int = 0,
        uptime: str = "00:00:00",
    ) -> None:
        self._m_scanned.set_value(f"{scanned:,}")
        self._m_indexed.set_value(f"{indexed:,}")
        self._m_pending.set_value(
            str(pending),
            theme.WARNING if pending > 0 else theme.CYAN_EL,
        )
        self._m_dups.set_value(
            str(duplicates),
            theme.WARNING if duplicates > 0 else theme.CYAN_EL,
        )
        self._m_ops.set_value(f"{operations:,}", theme.SUCCESS if operations > 0 else theme.CYAN_EL)
        self._m_uptime.set_value(uptime)

    def update_ollama(self, online: bool, model: str = "—") -> None:
        self._ollama_status.set_status(
            "online" if online else "offline",
            "ONLINE" if online else "OFFLINE",
        )
        self._model_label.setText(model)
        # Sync button appearance with actual reachability (don't change if starting)
        if online and self._ollama_toggle_btn.text() not in ("■  STOP", "⟳  STARTING…"):
            self._set_toggle_state("running")
        elif not online and self._ollama_toggle_btn.text() == "■  STOP":
            # Server we started has gone away
            self._set_toggle_state("stopped")

    def update_database(self, connected: bool) -> None:
        self._db_status.set_status(
            "online" if connected else "offline",
            "CONNECTED" if connected else "DISCONNECTED",
        )

    def update_scan_mode(self, recursive: bool) -> None:
        self._scan_status.set_status(
            "active" if recursive else "idle",
            "ENABLED" if recursive else "DISABLED",
        )

    def update_task(self, task: str, progress: float = 0.0) -> None:
        self._task_label.setText(task)
        self._progress_bar.set_value(progress)
        self._progress_pct.setText(f"{int(progress * 100)}%")

    def set_animations_enabled(self, enabled: bool) -> None:
        for sr in (self._ollama_status, self._db_status, self._scan_status):
            sr.set_animations_enabled(enabled)

    # ── Ollama toggle button ──────────────────────────────────────────────────

    def set_ollama_toggle_callback(
        self, callback: Callable[[bool], None]
    ) -> None:
        """
        Register the callback that is invoked when the toggle is clicked.
        ``callback(True)``  → caller should start  ollama serve.
        ``callback(False)`` → caller should stop   ollama serve.
        """
        self._ollama_toggle_callback = callback

    def set_toggle_starting(self) -> None:
        """Call while waiting for ollama to become reachable."""
        self._set_toggle_state("starting")

    def set_toggle_running(self) -> None:
        """Call once ollama is confirmed reachable."""
        self._set_toggle_state("running")

    def set_toggle_stopped(self) -> None:
        """Call once the process has exited."""
        self._set_toggle_state("stopped")

    def set_toggle_error(self) -> None:
        """Call if startup failed."""
        self._set_toggle_state("error")

    # ── internals ─────────────────────────────────────────────────────────────

    def _on_toggle_clicked(self) -> None:
        if self._ollama_toggle_callback is None:
            return
        # If currently running → stop; otherwise → start
        running = self._ollama_toggle_btn.text() == "■  STOP"
        self._ollama_toggle_callback(not running)   # True = start, False = stop

    def _set_toggle_state(self, state: str) -> None:
        """state: 'stopped' | 'starting' | 'running' | 'error'"""
        if state == "running":
            self._ollama_toggle_btn.setText("■  STOP")
            self._ollama_toggle_btn.setStyleSheet(_BTN_STOP_SS)
            self._ollama_toggle_btn.setEnabled(True)
            self._ollama_toggle_btn.setToolTip("Stop the ollama server.")
        elif state == "starting":
            self._ollama_toggle_btn.setText("⟳  STARTING…")
            self._ollama_toggle_btn.setStyleSheet(_BTN_BUSY_SS)
            self._ollama_toggle_btn.setEnabled(False)
            self._ollama_toggle_btn.setToolTip("Waiting for ollama to become ready…")
        elif state == "error":
            self._ollama_toggle_btn.setText("⏻  START")
            self._ollama_toggle_btn.setStyleSheet(_BTN_START_SS)
            self._ollama_toggle_btn.setEnabled(True)
            self._ollama_toggle_btn.setToolTip(
                "Startup failed. Check logs and try again.\n"
                "Make sure Ollama is installed: https://ollama.com/download"
            )
        else:  # stopped / default
            self._ollama_toggle_btn.setText("⏻  START")
            self._ollama_toggle_btn.setStyleSheet(_BTN_START_SS)
            self._ollama_toggle_btn.setEnabled(True)
            self._ollama_toggle_btn.setToolTip(
                "Start ollama serve in the background.\n"
                "Click again to stop the server."
            )
