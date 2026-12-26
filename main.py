"""
نقطة الدخول الرئيسية لتطبيق PenBot A4.
"""

import sys
from PySide6.QtWidgets import QApplication

from ui.main_window import PenBotMainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PenBot A4")
    app.setOrganizationName("PenBot Mechatronics")

    window = PenBotMainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
