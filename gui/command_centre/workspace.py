"""
File Workspace — Rename Preview & Approval
Displays proposals from the AI pipeline and lets the user approve/reject.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap, QColor, QFont
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from . import theme

COL_CHECK, COL_FROM, COL_TO, COL_TYPE, COL_SIZE, COL_NOTE = range(6)

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _item(text: str, color: Optional[str] = None) -> QTableWidgetItem:
    item = QTableWidgetItem(str(text))
    if color:
        item.setForeground(QColor(color))
    return item


class EditProposalDialog(QDialog):
    """Inline edit dialog for a filename proposal."""

    def __init__(self, current_name: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Proposed Filename")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Edit the proposed filename (without extension):"))
        self._edit = QLineEdit(current_name)
        self._edit.selectAll()
        layout.addWidget(self._edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def new_name(self) -> str:
        return self._edit.text().strip()


class FileWorkspacePanel(QWidget):
    """
    Full-screen file rename workspace.
    Receives proposals from SmartRenamePipeline via update_proposals().
    Approve/reject callbacks wired by the main window.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._proposals: list = []
        self._on_approve: Optional[callable] = None
        self._on_reject:  Optional[callable] = None
        self._on_execute: Optional[callable] = None
        self._build_ui()

    # ── UI ────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(8)

        # Toolbar
        tb = QHBoxLayout()

        self._select_all_btn  = QPushButton("✓ Select All")
        self._select_none_btn = QPushButton("✗ Deselect All")
        self._edit_btn        = QPushButton("✎ Edit Proposal")
        self._approve_btn     = QPushButton("✔ Approve Selected")
        self._approve_btn.setObjectName("primary")
        self._reject_btn      = QPushButton("✗ Reject Selected")
        self._reject_btn.setObjectName("danger")
        self._execute_btn     = QPushButton("▶ Execute Approved")
        self._execute_btn.setObjectName("primary")
        self._refresh_btn     = QPushButton("↺ Refresh")

        for btn in (
            self._select_all_btn, self._select_none_btn, self._edit_btn,
            self._approve_btn, self._reject_btn, self._execute_btn, self._refresh_btn
        ):
            btn.setFixedHeight(28)
            tb.addWidget(btn)
        tb.addStretch()

        self._select_all_btn.clicked.connect(lambda: self._set_all(True))
        self._select_none_btn.clicked.connect(lambda: self._set_all(False))
        self._edit_btn.clicked.connect(self._edit_selected)
        self._approve_btn.clicked.connect(self._approve_selected)
        self._reject_btn.clicked.connect(self._reject_selected)
        self._execute_btn.clicked.connect(self._execute_approved)
        self._refresh_btn.clicked.connect(self._refresh)

        root.addLayout(tb)

        # Splitter: table | detail
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self._table = QTableWidget(0, 6)
        self._table.setHorizontalHeaderLabels(
            ["", "FROM", "TO", "TYPE", "SIZE", "NOTE"]
        )
        self._table.setAlternatingRowColors(True)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        vh = self._table.verticalHeader()
        if vh:
            vh.setVisible(False)
        hh = self._table.horizontalHeader()
        if hh:
            hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            hh.setDefaultSectionSize(140)
            hh.setStretchLastSection(True)
        self._table.setColumnWidth(0, 28)
        self._table.setColumnWidth(2, 160)
        self._table.setColumnWidth(3, 80)
        self._table.setColumnWidth(4, 70)
        self._table.itemSelectionChanged.connect(self._show_detail)

        splitter.addWidget(self._table)

        # Detail pane
        detail_pane = QWidget()
        detail_pane.setStyleSheet(f"background: {theme.PANEL_ALT};")
        detail_layout = QVBoxLayout(detail_pane)
        detail_layout.setContentsMargins(8, 8, 8, 8)
        detail_layout.setSpacing(6)

        self._preview_img = QLabel()
        self._preview_img.setFixedSize(200, 140)
        self._preview_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_img.setStyleSheet(
            f"border: 1px solid {theme.BORDER_MID}; background: {theme.BG};"
        )
        detail_layout.addWidget(self._preview_img, 0, Qt.AlignmentFlag.AlignHCenter)

        self._detail_text = QLabel("Select a row to view details.")
        self._detail_text.setObjectName("detail_text")
        self._detail_text.setWordWrap(True)
        self._detail_text.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        detail_layout.addWidget(self._detail_text, 1)

        splitter.addWidget(detail_pane)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)

        root.addWidget(splitter, 1)

        # Summary bar
        self._summary_lbl = QLabel("No proposals loaded.")
        self._summary_lbl.setStyleSheet(
            f"color: {theme.TEXT_SEC}; font-size: 10px; padding: 2px 4px;"
        )
        root.addWidget(self._summary_lbl)

        self._set_actions_enabled(False)

    # ── Public API ────────────────────────────────────────────────────────────

    def update_proposals(self, proposals: list) -> None:
        self._proposals = proposals
        self._table.setRowCount(0)
        for proposal in proposals:
            self._add_row(proposal)
        self._table.resizeColumnsToContents()
        self._table.setColumnWidth(0, 28)
        hh = self._table.horizontalHeader()
        if hh:
            hh.setStretchLastSection(True)
        actionable = sum(1 for p in proposals if p.operation_id is not None)
        self._summary_lbl.setText(
            f"{len(proposals)} total  |  {actionable} actionable proposals"
        )
        self._set_actions_enabled(actionable > 0)

    def set_callbacks(
        self,
        on_approve: callable,
        on_reject: callable,
        on_execute: callable,
        on_refresh: callable,
    ) -> None:
        self._on_approve = on_approve
        self._on_reject  = on_reject
        self._on_execute = on_execute
        self._on_refresh = on_refresh

    # ── Internal ──────────────────────────────────────────────────────────────

    def _add_row(self, proposal) -> None:
        row = self._table.rowCount()
        self._table.insertRow(row)

        # Checkbox column
        chk = QTableWidgetItem()
        if proposal.operation_id is not None:
            chk.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
            chk.setCheckState(Qt.CheckState.Unchecked)
        else:
            chk.setFlags(Qt.ItemFlag.NoItemFlags)
        self._table.setItem(row, COL_CHECK, chk)

        # FROM
        self._table.setItem(row, COL_FROM, _item(proposal.path.name))

        # TO
        new_name = proposal.new_path.name if proposal.new_path else "—"
        to_item = _item(
            new_name,
            theme.CYAN_EL if proposal.operation_id else theme.TEXT_SEC,
        )
        self._table.setItem(row, COL_TO, to_item)

        # TYPE
        self._table.setItem(
            row, COL_TYPE,
            _item(proposal.operation_type if proposal.operation_id else "—", theme.TEAL_MID),
        )

        # SIZE
        try:
            size = proposal.path.stat().st_size
            size_str = (
                f"{size / 1_048_576:.1f} MB" if size >= 1_048_576
                else f"{size / 1024:.1f} KB" if size >= 1024
                else f"{size} B"
            )
        except OSError:
            size_str = "—"
        self._table.setItem(row, COL_SIZE, _item(size_str))

        # NOTE
        self._table.setItem(
            row, COL_NOTE,
            _item(proposal.note or "", theme.WARNING if proposal.note else theme.TEXT_SEC),
        )

    def _checked_proposals(self) -> list:
        return [
            self._proposals[row]
            for row in range(len(self._proposals))
            if (item := self._table.item(row, COL_CHECK)) is not None
            and item.checkState() == Qt.CheckState.Checked
            and self._proposals[row].operation_id is not None
        ]

    def _set_all(self, checked: bool) -> None:
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row, p in enumerate(self._proposals):
            item = self._table.item(row, COL_CHECK)
            if item and p.operation_id is not None:
                item.setCheckState(state)

    def _approve_selected(self) -> None:
        selected = self._checked_proposals()
        if not selected:
            QMessageBox.information(self, "Nothing selected", "Check proposals to approve first.")
            return
        if self._on_approve:
            self._on_approve(selected)

    def _reject_selected(self) -> None:
        selected = self._checked_proposals()
        if not selected:
            QMessageBox.information(self, "Nothing selected", "Check proposals to reject first.")
            return
        if self._on_reject:
            self._on_reject(selected)

    def _execute_approved(self) -> None:
        reply = QMessageBox.question(
            self, "Confirm Execution",
            "Execute all approved operations? Files will be renamed.\n"
            "No overwrite is ever performed.",
        )
        if reply == QMessageBox.StandardButton.Yes and self._on_execute:
            self._on_execute()

    def _edit_selected(self) -> None:
        rows = self._table.selectionModel().selectedRows() if self._table.selectionModel() else []
        if not rows:
            QMessageBox.information(self, "No selection", "Select a row to edit its proposal.")
            return
        row_idx = rows[0].row()
        if row_idx >= len(self._proposals):
            return
        proposal = self._proposals[row_idx]
        if proposal.operation_id is None or proposal.new_path is None:
            QMessageBox.information(self, "Not editable", "This proposal has no actionable rename.")
            return
        stem = proposal.new_path.stem
        dlg = EditProposalDialog(stem, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_stem = dlg.new_name
            if new_stem:
                # Update the display; actual DB update happens on approve
                new_name = new_stem + proposal.new_path.suffix
                to_item = self._table.item(row_idx, COL_TO)
                if to_item:
                    to_item.setText(new_name)
                # Store edited name on proposal via attribute (for approve callback)
                try:
                    object.__setattr__(proposal, "_edited_name", new_name)
                except (TypeError, AttributeError):
                    pass

    def _refresh(self) -> None:
        if self._on_refresh:
            self._on_refresh()

    def _show_detail(self) -> None:
        sm = self._table.selectionModel()
        rows = sm.selectedRows() if sm else []
        if not rows or rows[0].row() >= len(self._proposals):
            return
        p = self._proposals[rows[0].row()]
        lines: list[str] = []
        lines.append(f"<b>From:</b><br>{p.path}")
        if p.new_path:
            lines.append(f"<b>To:</b><br>{p.new_path}")
        if p.summary:
            lines.append(f"<b>AI description:</b><br>{p.summary}")
        if p.note:
            lines.append(f"<b>Note:</b> {p.note}")
        self._detail_text.setText("<br><br>".join(lines))

        if p.path.suffix.lower() in _IMAGE_EXTS and p.path.is_file():
            px = QPixmap(str(p.path))
            self._preview_img.setPixmap(
                px.scaled(self._preview_img.size(),
                          Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
            )
        else:
            self._preview_img.clear()

    def _set_actions_enabled(self, enabled: bool) -> None:
        for btn in (self._approve_btn, self._reject_btn,
                    self._execute_btn, self._select_all_btn,
                    self._select_none_btn, self._edit_btn):
            btn.setEnabled(enabled)
