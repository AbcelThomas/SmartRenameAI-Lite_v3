"""
HOMESTEAD sci-fi Command Centre colour palette and stylesheet.
Cyan/teal dominant, red/amber for warnings only.
"""

# ── Palette ───────────────────────────────────────────────────────────────────
BG          = "#030405"          # almost-black main background
PANEL       = "#080D10"          # panel background
PANEL_ALT   = "#0B1215"          # secondary / alternating panel
BORDER      = "#0E2026"          # thin panel outlines
BORDER_MID  = "#1A3540"          # mid-brightness outlines

CYAN        = "#00D9E8"          # primary cyan
CYAN_EL     = "#55F3F5"          # electric / bright cyan
TEAL_MID    = "#285D65"          # muted teal
TEAL_DARK   = "#0D2E35"          # dark teal fill

TEXT_PRI    = "#D7E4E5"          # primary text
TEXT_SEC    = "#789397"          # secondary / muted text
TEXT_HEAD   = "#A8C8CE"          # panel header text

SUCCESS     = "#75DFAE"          # green
WARNING     = "#FF8B55"          # amber / orange
CRITICAL    = "#FF5555"          # red
CRITICAL_DIM = "#6A1A1A"

# Convenience hex-only constants (no leading #) used in QPen/QColor
_C   = CYAN[1:]
_CL  = CYAN_EL[1:]
_TM  = TEAL_MID[1:]

STYLESHEET = f"""
/* ─── Base ─────────────────────────────────────────────────────── */
QWidget {{
    background: {BG};
    color: {TEXT_PRI};
    font-family: 'Rajdhani', 'Exo 2', 'Segoe UI', 'Ubuntu', sans-serif;
    font-size: 12px;
}}

/* ─── Labels ────────────────────────────────────────────────────── */
QLabel {{ background: transparent; }}
QLabel#panel_title {{
    color: {CYAN};
    font-family: 'Orbitron', 'Rajdhani', 'Segoe UI', sans-serif;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 2px;
    text-transform: uppercase;
    background: transparent;
}}
QLabel#metric_value {{
    color: {CYAN_EL};
    font-family: 'Orbitron', 'Rajdhani', 'Consolas', monospace;
    font-size: 22px;
    font-weight: 700;
    background: transparent;
}}
QLabel#metric_label {{
    color: {TEXT_SEC};
    font-size: 9px;
    letter-spacing: 1px;
    text-transform: uppercase;
    background: transparent;
}}
QLabel#metric_value_warn {{
    color: {WARNING};
    font-family: 'Orbitron', 'Rajdhani', 'Consolas', monospace;
    font-size: 22px;
    font-weight: 700;
    background: transparent;
}}
QLabel#metric_value_ok {{
    color: {SUCCESS};
    font-family: 'Orbitron', 'Rajdhani', 'Consolas', monospace;
    font-size: 22px;
    font-weight: 700;
    background: transparent;
}}
QLabel#status_online  {{ color: {SUCCESS}; font-weight: 700; font-size: 11px; background: transparent; }}
QLabel#status_offline {{ color: {CRITICAL}; font-weight: 700; font-size: 11px; background: transparent; }}
QLabel#status_warn    {{ color: {WARNING}; font-weight: 700; font-size: 11px; background: transparent; }}
QLabel#section_head {{
    color: {TEXT_HEAD};
    font-size: 10px;
    letter-spacing: 1px;
    border-bottom: 1px solid {BORDER_MID};
    padding-bottom: 2px;
    background: transparent;
}}
QLabel#mono {{
    font-family: 'Share Tech Mono', 'IBM Plex Mono', 'Consolas', monospace;
    font-size: 11px;
    color: {CYAN};
    background: transparent;
}}
QLabel#detail_text {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_MID};
    padding: 8px;
    color: {TEXT_PRI};
    font-size: 11px;
}}

/* ─── Inputs ─────────────────────────────────────────────────────── */
QLineEdit, QPlainTextEdit, QTextEdit {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_MID};
    border-radius: 2px;
    padding: 5px 8px;
    color: {TEXT_PRI};
    selection-background-color: {TEAL_MID};
    font-family: 'Share Tech Mono', 'Consolas', monospace;
}}
QLineEdit:focus, QPlainTextEdit:focus {{
    border-color: {CYAN};
}}

/* ─── ComboBox ─────────────────────────────────────────────────── */
QComboBox {{
    background: {PANEL_ALT};
    border: 1px solid {BORDER_MID};
    border-radius: 2px;
    padding: 5px 8px;
    color: {TEXT_PRI};
    min-width: 180px;
    font-size: 11px;
}}
QComboBox:hover {{ border-color: {CYAN}; }}
QComboBox:focus {{ border-color: {CYAN_EL}; }}
QComboBox::drop-down {{
    border-left: 1px solid {BORDER_MID};
    width: 24px;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0; height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid {CYAN};
    margin-right: 7px;
}}
QComboBox QAbstractItemView {{
    background: {PANEL};
    color: {TEXT_PRI};
    border: 1px solid {TEAL_MID};
    selection-background-color: {TEAL_DARK};
    selection-color: {CYAN_EL};
    outline: 0;
}}

/* ─── Buttons ─────────────────────────────────────────────────── */
QPushButton {{
    background: {PANEL_ALT};
    color: {TEXT_PRI};
    border: 1px solid {BORDER_MID};
    border-radius: 2px;
    padding: 7px 16px;
    font-weight: 600;
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1px;
}}
QPushButton:hover {{
    border-color: {CYAN};
    color: {CYAN_EL};
    background: #0A1E24;
}}
QPushButton:pressed {{
    background: {TEAL_DARK};
    border-color: {CYAN_EL};
    color: white;
}}
QPushButton:disabled {{
    color: #3A5A60;
    border-color: {BORDER};
    background: {PANEL};
}}
QPushButton#primary {{
    background: {TEAL_DARK};
    border: 1px solid {CYAN};
    color: {CYAN_EL};
    font-weight: 700;
}}
QPushButton#primary:hover {{
    background: #102830;
    border-color: {CYAN_EL};
    color: white;
}}
QPushButton#primary:disabled {{
    background: {PANEL};
    border-color: {BORDER_MID};
    color: #3A5A60;
}}
QPushButton#danger {{
    color: {CRITICAL};
    border-color: {CRITICAL_DIM};
}}
QPushButton#danger:hover {{
    background: #200A0A;
    border-color: {CRITICAL};
}}
QPushButton#action_btn {{
    background: {PANEL};
    border: 1px solid {TEAL_MID};
    color: {TEXT_PRI};
    padding: 8px 12px;
    text-align: left;
    font-size: 11px;
}}
QPushButton#action_btn:hover {{
    background: #0A1E24;
    border-color: {CYAN};
    color: {CYAN_EL};
}}
QPushButton#cancel_btn {{
    background: {PANEL};
    border: 1px solid {CRITICAL_DIM};
    color: {CRITICAL};
    padding: 8px 12px;
    font-size: 11px;
}}
QPushButton#cancel_btn:hover {{
    background: #200A0A;
    border-color: {CRITICAL};
}}

/* ─── Tabs ─────────────────────────────────────────────────────── */
QTabWidget::pane {{
    border: 1px solid {BORDER_MID};
    background: {PANEL};
}}
QTabBar::tab {{
    background: {BG};
    color: {TEXT_SEC};
    padding: 6px 18px;
    border: 1px solid {BORDER_MID};
    border-bottom: none;
    margin-right: 2px;
    font-size: 10px;
    letter-spacing: 1px;
    text-transform: uppercase;
}}
QTabBar::tab:selected {{
    color: {CYAN_EL};
    border-top: 2px solid {CYAN};
    background: {PANEL};
}}
QTabBar::tab:hover {{ color: {TEXT_PRI}; }}

/* ─── Tables ─────────────────────────────────────────────────── */
QTableWidget {{
    background: {PANEL};
    gridline-color: {BORDER};
    alternate-background-color: {PANEL_ALT};
    border: none;
    color: {TEXT_PRI};
    font-size: 11px;
    selection-background-color: {TEAL_DARK};
    selection-color: {CYAN_EL};
}}
QHeaderView::section {{
    background: {BG};
    color: {CYAN};
    border: none;
    border-bottom: 1px solid {TEAL_MID};
    padding: 5px 8px;
    font-weight: 700;
    font-size: 10px;
    letter-spacing: 1px;
    text-transform: uppercase;
}}
QTableWidget::item:selected {{ background: {TEAL_DARK}; color: {CYAN_EL}; }}
QTableWidget::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {TEAL_MID};
    background: {BG};
}}
QTableWidget::indicator:checked {{
    background: {CYAN};
    border-color: {CYAN_EL};
}}

/* ─── Progress ────────────────────────────────────────────────── */
QProgressBar {{
    border: 1px solid {BORDER_MID};
    background: {PANEL};
    max-height: 6px;
    min-height: 6px;
    text-align: center;
    color: transparent;
    border-radius: 3px;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                 stop:0 {TEAL_MID}, stop:1 {CYAN});
    border-radius: 3px;
}}

/* ─── Scroll bars ─────────────────────────────────────────────── */
QScrollBar:vertical {{
    background: {BG};
    width: 8px;
    border: none;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_MID};
    min-height: 24px;
    border-radius: 4px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: {BG};
    height: 8px;
    border: none;
}}
QScrollBar::handle:horizontal {{
    background: {BORDER_MID};
    min-width: 24px;
    border-radius: 4px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

/* ─── Misc ─────────────────────────────────────────────────────── */
QCheckBox {{ color: {TEXT_PRI}; spacing: 6px; }}
QCheckBox::indicator {{
    width: 14px; height: 14px;
    border: 1px solid {TEAL_MID};
    background: {PANEL};
    border-radius: 2px;
}}
QCheckBox::indicator:checked {{
    background: {CYAN};
    border-color: {CYAN_EL};
}}
QSplitter::handle {{ background: {BORDER_MID}; }}
QStatusBar {{ color: {TEXT_SEC}; border-top: 1px solid {BORDER_MID}; font-size: 10px; }}
QToolTip {{
    background: {PANEL_ALT};
    color: {TEXT_PRI};
    border: 1px solid {TEAL_MID};
    padding: 4px 8px;
    font-size: 11px;
}}
QDialog {{
    background: {PANEL};
    border: 1px solid {BORDER_MID};
}}
"""
