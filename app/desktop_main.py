"""Desktop entry point: python -m app.desktop_main"""
import sys
import os

# Ensure the project root is on sys.path regardless of CWD
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from gui.command_centre.app import run

if __name__ == "__main__":
    sys.exit(run())
