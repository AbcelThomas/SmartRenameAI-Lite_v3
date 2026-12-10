"""
Panel B — AI Core Monitor
Circular radial monitor, model info, response time, utilisation.
"""
from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from . import theme
from .widgets import AngularPanel, MiniSparkline, RadialAIMonitor, StatusLED


class _KVRow(QWidget):
    """Key / value display row."""

    def __init__(
        self,
        key: str,
        value: str = "—",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.setSpacing(1)

        self._key_lbl = QLabel(key)
        self._key_lbl.setStyleSheet(
            f"color: {theme.TEXT_SEC}; font-size: 10px; letter-spacing: 1px;"
        )
        self._val_lbl = QLabel(value)
        self._val_lbl.setStyleSheet(
            f"color: {theme.CYAN_EL}; font-family: 'Orbitron', 'Consolas', monospace; "
            "font-size: 13px; font-weight: 700;"
        )
        layout.addWidget(self._key_lbl)
        layout.addWidget(self._val_lbl)

    def set_value(self, value: str, color: Optional[str] = None) -> None:
        self._val_lbl.setText(value)
        c = color or theme.CYAN_EL
        self._val_lbl.setStyleSheet(
            f"color: {c}; font-family: 'Orbitron', 'Consolas', monospace; "
            "font-size: 13px; font-weight: 700;"
        )


class AICoreMonitor(QWidget):
    """Panel B — AI Core Monitor"""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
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

        icon = QLabel("⬡")
        icon.setStyleSheet(f"color: {theme.CYAN}; font-size: 13px;")
        title = QLabel("AI CORE MONITOR")
        title.setObjectName("panel_title")
        sub = QLabel("MODEL STATUS")
        sub.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 9px; letter-spacing: 2px;")
        sq = QLabel("▮▮")
        sq.setStyleSheet(f"color: {theme.CYAN}; font-size: 10px;")

        hbox.addWidget(icon)
        hbox.addWidget(title)
        hbox.addStretch()
        hbox.addWidget(sub)
        hbox.addSpacing(8)
        hbox.addWidget(sq)
        root.addWidget(header)

        # Body: left column | radial | right column
        body = QWidget()
        body.setStyleSheet(f"background: {theme.PANEL};")
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(10, 8, 10, 8)
        body_layout.setSpacing(12)

        # Left column
        left = QVBoxLayout()
        left.setSpacing(12)

        self._model_kv       = _KVRow("Model", "—")
        self._ollama_kv      = _OllamaStatus()
        self._response_kv    = _KVRow("Response Time", "— ms")
        self._cpu_kv         = _KVRow("CPU Usage", "—%")
        self._cpu_spark      = MiniSparkline(theme.CYAN)
        self._cpu_spark.setFixedHeight(28)

        left.addWidget(self._model_kv)
        left.addWidget(self._ollama_kv)
        left.addWidget(self._response_kv)
        left.addWidget(self._cpu_kv)
        left.addWidget(self._cpu_spark)
        left.addStretch()

        # Centre radial
        self._radial = RadialAIMonitor()
        self._radial.setMinimumSize(180, 180)

        # Right column
        right = QVBoxLayout()
        right.setSpacing(12)

        self._gpu_kv         = _KVRow("GPU Usage", "—%")
        self._gpu_spark      = MiniSparkline(theme.TEAL_MID)
        self._gpu_spark.setFixedHeight(28)
        self._active_op_kv   = _KVRow("Active Operation", "—")
        self._queue_kv       = _KVRow("Queue", "0 files")
        self._eta_kv         = _KVRow("ETA", "—")

        right.addWidget(self._gpu_kv)
        right.addWidget(self._gpu_spark)
        right.addWidget(self._active_op_kv)
        right.addWidget(self._queue_kv)
        right.addWidget(self._eta_kv)
        right.addStretch()

        body_layout.addLayout(left, 1)
        body_layout.addWidget(self._radial, 2)
        body_layout.addLayout(right, 1)

        root.addWidget(body, 1)

        # Bottom bar
        bottom = QWidget()
        bottom.setFixedHeight(14)
        bottom.setStyleSheet(
            f"background: {theme.BG}; border-top: 1px solid {theme.BORDER_MID};"
        )
        root.addWidget(bottom)

    # ── Public update API ─────────────────────────────────────────────────────

    def update_model(self, model_name: str) -> None:
        self._model_kv.set_value(model_name)

    def update_ollama(self, online: bool) -> None:
        self._ollama_kv.set_online(online)

    def update_response_time(self, ms: int) -> None:
        self._response_kv.set_value(f"{ms} ms")

    def update_cpu(self, pct: float) -> None:
        self._cpu_kv.set_value(f"{pct:.0f}%")
        self._cpu_spark.push(pct / 100.0)

    def update_gpu(self, pct: float) -> None:
        self._gpu_kv.set_value(f"{pct:.0f}%")
        self._gpu_spark.push(pct / 100.0)

    def update_state(self, state: str, progress: float = -1.0) -> None:
        self._radial.set_state(state, progress)

    def update_active_op(self, op: str) -> None:
        self._active_op_kv.set_value(op)

    def update_queue(self, count: int) -> None:
        self._queue_kv.set_value(f"{count} files")

    def update_eta(self, eta: str) -> None:
        self._eta_kv.set_value(eta)

    def set_animations_enabled(self, enabled: bool) -> None:
        self._radial.set_animations_enabled(enabled)
        self._cpu_spark.set_animations_enabled(enabled)
        self._gpu_spark.set_animations_enabled(enabled)


class _OllamaStatus(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)

        key_lbl = QLabel("Ollama")
        key_lbl.setStyleSheet(
            f"color: {theme.TEXT_SEC}; font-size: 10px; letter-spacing: 1px;"
        )
        layout.addWidget(key_lbl)

        row = QHBoxLayout()
        row.setSpacing(4)
        self._led = StatusLED("offline")
        self._val_lbl = QLabel("OFFLINE")
        self._val_lbl.setObjectName("status_offline")
        row.addWidget(self._led)
        row.addWidget(self._val_lbl)
        row.addStretch()
        layout.addLayout(row)

    def set_online(self, online: bool) -> None:
        self._led.set_state("online" if online else "offline")
        self._val_lbl.setText("ONLINE" if online else "OFFLINE")
        self._val_lbl.setObjectName("status_online" if online else "status_offline")
        self._val_lbl.style().unpolish(self._val_lbl)
        self._val_lbl.style().polish(self._val_lbl)
