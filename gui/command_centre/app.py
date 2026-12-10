"""Command Centre application entry point."""
import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from .main_window import CommandCentreWindow
from .theme import STYLESHEET


def run() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("SmartRenameAI Lite")
    app.setApplicationVersion("3.0")
    app.setStyleSheet(STYLESHEET)
    window = CommandCentreWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
