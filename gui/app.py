import sys

from PyQt6.QtWidgets import QApplication

from .main_window import MainWindow
from .theme import STYLESHEET


def run() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    return app.exec()
