"""Black / red broadcast-HUD theme (matches the reference design)."""

RED = "#E8202A"
RED_DIM = "#7A1218"
BG = "#050505"
PANEL = "#0B0B0C"
PANEL_ALT = "#111113"
LINE = "#3A3A3E"
TEXT = "#D8D8DA"
MUTED = "#7C7C82"
WHITE = "#F2F2F2"

STYLESHEET = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI', 'Inter', 'DejaVu Sans', sans-serif; font-size: 12px; }}
QLabel#banner {{ background: {RED}; color: white; font-weight: 700; font-size: 11px; padding: 4px 18px; border: 1px solid #ff6a70; }}
QLabel#detail {{ background: {PANEL}; border: 1px solid {LINE}; padding: 10px; }}
QLabel#readout {{ background: transparent; font-family: 'Consolas', 'DejaVu Sans Mono', monospace; font-size: 10px; color: {MUTED}; }}
QLineEdit, QPlainTextEdit, QTextEdit {{ background: {PANEL}; border: 1px solid {LINE}; padding: 6px; selection-background-color: {RED}; color: {WHITE}; }}
QLineEdit:focus {{ border: 1px solid {RED}; }}
QComboBox {{ background: {PANEL}; border: 1px solid {LINE}; padding: 5px 8px; color: {WHITE}; min-width: 200px; }}
QComboBox:hover, QComboBox:focus {{ border-color: {RED}; }}
QComboBox::drop-down {{ border-left: 1px solid {LINE}; width: 24px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; border-left: 5px solid transparent; border-right: 5px solid transparent; border-top: 6px solid {RED}; margin-right: 7px; }}
QComboBox QAbstractItemView {{ background: {PANEL}; color: {TEXT}; border: 1px solid {RED_DIM}; selection-background-color: #3a1114; selection-color: white; outline: 0; }}
QPushButton {{ background: {PANEL}; color: {WHITE}; border: 1px solid {LINE}; padding: 7px 16px; font-weight: 600; }}
QPushButton:hover {{ border-color: {RED}; color: white; background: #1a0b0c; }}
QPushButton:pressed {{ background: {RED}; color: white; }}
QPushButton:disabled {{ color: #4a4a4e; border-color: #222226; }}
QPushButton#primary {{ background: {RED}; color: white; border: 1px solid #ff5a62; }}
QPushButton#primary:hover {{ background: #ff3a44; }}
QPushButton#primary:disabled {{ background: #3a1114; color: #7a6a6c; border-color: #3a1114; }}
QPushButton#danger {{ color: {RED}; border-color: {RED_DIM}; }}
QTabWidget::pane {{ border: 1px solid {LINE}; top: -1px; background: {PANEL}; }}
QTabBar::tab {{ background: {BG}; color: {MUTED}; padding: 7px 20px; border: 1px solid {LINE}; border-bottom: none; margin-right: 2px; }}
QTabBar::tab:selected {{ color: white; border-top: 2px solid {RED}; background: {PANEL}; }}
QTableWidget {{ background: {PANEL}; gridline-color: #19191c; alternate-background-color: {PANEL_ALT}; border: none; color: {TEXT}; }}
QHeaderView::section {{ background: {BG}; color: {RED}; border: none; border-bottom: 1px solid {RED_DIM}; padding: 6px; font-weight: 600; }}
QTableWidget::item:selected {{ background: #3a1114; color: white; }}
QProgressBar {{ border: 1px solid {LINE}; background: {PANEL}; max-height: 6px; min-height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {RED}; }}
QTableWidget::indicator {{ width: 14px; height: 14px; border: 1px solid #8a8a90; background: {BG}; }}
QTableWidget::indicator:checked {{ background: {RED}; border-color: {RED}; }}
QCheckBox {{ color: {TEXT}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {LINE}; background: {PANEL}; }}
QCheckBox::indicator:checked {{ background: {RED}; border-color: {RED}; }}
QScrollBar:vertical {{ background: {BG}; width: 9px; }}
QScrollBar::handle:vertical {{ background: #2a2a2e; min-height: 24px; }}
QScrollBar:horizontal {{ background: {BG}; height: 9px; }}
QScrollBar::handle:horizontal {{ background: #2a2a2e; }}
QStatusBar {{ color: {MUTED}; }}
QSplitter::handle {{ background: {LINE}; }}
"""
