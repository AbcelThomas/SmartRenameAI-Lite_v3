"""
Settings dialog — persists via the application settings service.
Every setting affects actual application behaviour.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox,
    QVBoxLayout, QWidget,
)

from . import theme

_SETTINGS_FILE = Path.home() / ".smartrenameai" / "settings_v3.json"

_DEFAULTS: dict = {
    "ollama_host":        "http://127.0.0.1:11434",
    "ollama_models_path": "",           # empty = use OLLAMA_MODELS env var
    "model":              "qwen3-vl:8b-instruct",
    "timeout":            120,
    "recursive":          False,
    "ocr":                False,
    "filename_style":     "balanced",
    "animations":         True,
    "move_duplicates":    False,
}


def load_settings() -> dict:
    if _SETTINGS_FILE.exists():
        try:
            data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
            merged = dict(_DEFAULTS)
            merged.update(data)
            return merged
        except Exception:
            pass
    return dict(_DEFAULTS)


def save_settings(settings: dict) -> None:
    _SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    _SETTINGS_FILE.write_text(
        json.dumps(settings, indent=2), encoding="utf-8"
    )


class SettingsDialog(QDialog):
    """Modal settings panel."""

    def __init__(
        self,
        current: dict,
        installed_models: Optional[list[str]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings — SmartRenameAI Lite V3")
        self.setMinimumWidth(500)
        self._settings = dict(current)
        self._installed = installed_models or []
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setSpacing(14)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setSpacing(10)

        # Ollama host
        self._host_edit = QLineEdit(self._settings.get("ollama_host", ""))
        form.addRow("Ollama Host:", self._host_edit)

        # Ollama models path
        models_row = QHBoxLayout()
        self._models_path_edit = QLineEdit(self._settings.get("ollama_models_path", ""))
        self._models_path_edit.setPlaceholderText(
            "Leave blank to use OLLAMA_MODELS env var  (e.g. E:\\OllamaModels)"
        )
        models_row.addWidget(self._models_path_edit)
        form.addRow("Models Path:", models_row)

        models_note = QLabel(
            "Set this if OLLAMA_MODELS points to a missing drive (e.g. F:\\).\n"
            "Example: E:\\OllamaModels"
        )
        models_note.setStyleSheet(f"color: {theme.WARNING}; font-size: 10px;")
        models_note.setWordWrap(True)
        form.addRow("", models_note)

        # Model dropdown — populated with installed + custom entry
        model_row = QHBoxLayout()
        self._model_combo = QComboBox()
        self._model_combo.setEditable(True)
        self._model_combo.setMinimumWidth(240)
        self._populate_model_combo()
        model_row.addWidget(self._model_combo)
        refresh_btn = QPushButton("↺ Refresh")
        refresh_btn.setFixedWidth(80)
        refresh_btn.clicked.connect(self._refresh_models)
        model_row.addWidget(refresh_btn)
        form.addRow("AI Model:", model_row)

        note = QLabel(
            "Any model installed in Ollama can be typed directly into the box above."
        )
        note.setStyleSheet(f"color: {theme.TEXT_SEC}; font-size: 10px;")
        note.setWordWrap(True)
        form.addRow("", note)

        # Timeout
        self._timeout_spin = QSpinBox()
        self._timeout_spin.setRange(10, 600)
        self._timeout_spin.setValue(self._settings.get("timeout", 120))
        self._timeout_spin.setSuffix(" s")
        form.addRow("Request Timeout:", self._timeout_spin)

        # Checkboxes
        self._recursive_chk    = QCheckBox("Scan sub-folders recursively")
        self._ocr_chk          = QCheckBox("Enable OCR (requires Tesseract)")
        self._move_dups_chk    = QCheckBox("Propose moving duplicates to /duplicates folder")
        self._animations_chk   = QCheckBox("Enable animations")

        self._recursive_chk.setChecked(self._settings.get("recursive", False))
        self._ocr_chk.setChecked(self._settings.get("ocr", False))
        self._move_dups_chk.setChecked(self._settings.get("move_duplicates", False))
        self._animations_chk.setChecked(self._settings.get("animations", True))

        form.addRow("", self._recursive_chk)
        form.addRow("", self._ocr_chk)
        form.addRow("", self._move_dups_chk)
        form.addRow("", self._animations_chk)

        # Filename style
        self._style_combo = QComboBox()
        for key, label in [
            ("balanced", "Balanced (2–4 words)"),
            ("concise",  "Concise (1–2 words)"),
            ("verbose",  "Verbose (3–6 words)"),
        ]:
            self._style_combo.addItem(label, key)
        idx = self._style_combo.findData(self._settings.get("filename_style", "balanced"))
        if idx >= 0:
            self._style_combo.setCurrentIndex(idx)
        form.addRow("Filename Style:", self._style_combo)

        layout.addLayout(form)

        # Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _populate_model_combo(self) -> None:
        self._model_combo.clear()
        current = self._settings.get("model", "")

        # Always offer these well-known models
        known = [
            "qwen3-vl:8b-instruct",
            "qwen2.5vl:7b",
            "qwen2.5-coder:3b",
            "phi4-mini",
            "gemma4:e4b",
            "llama3.2:3b",
        ]
        seen: set[str] = set()

        for m in self._installed:
            self._model_combo.addItem(f"● {m}", m)
            seen.add(m)

        for m in known:
            if m not in seen:
                self._model_combo.addItem(m, m)
                seen.add(m)

        # Select current
        idx = self._model_combo.findData(current)
        if idx >= 0:
            self._model_combo.setCurrentIndex(idx)
        else:
            self._model_combo.setCurrentText(current)

    def _refresh_models(self) -> None:
        try:
            from engines.ollama_client import list_installed
            installed = list_installed() or set()
            self._installed = sorted(installed)
        except Exception:
            self._installed = []
        self._populate_model_combo()

    # ── Persist ───────────────────────────────────────────────────────────────

    def _save(self) -> None:
        model_text = self._model_combo.currentData() or self._model_combo.currentText()
        self._settings.update(
            {
                "ollama_host":        self._host_edit.text().strip(),
                "ollama_models_path": self._models_path_edit.text().strip(),
                "model":              str(model_text).strip(),
                "timeout":            self._timeout_spin.value(),
                "recursive":          self._recursive_chk.isChecked(),
                "ocr":                self._ocr_chk.isChecked(),
                "move_duplicates":    self._move_dups_chk.isChecked(),
                "animations":         self._animations_chk.isChecked(),
                "filename_style":     self._style_combo.currentData() or "balanced",
            }
        )
        save_settings(self._settings)
        self.accept()

    @property
    def settings(self) -> dict:
        return self._settings
