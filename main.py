"""
نقطة تشغيل البرنامج:  python main.py
"""

import sys

from PyQt5.QtCore import QLocale, Qt
from PyQt5.QtWidgets import QApplication

from config import SEED_SAMPLE
from database import init_db, weekly_backup
from paths import choose_root, setup_paths
from sample_data import seed_sample
from ui.main_window import MainWindow


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    QLocale.setDefault(QLocale(QLocale.Arabic, QLocale.Algeria))
    font = app.font()
    font.setFamilies(["Segoe UI", "Tahoma", "Arial"])
    font.setPointSizeF(10.5)
    app.setFont(font)
    setup_paths(choose_root())
    init_db()
    if SEED_SAMPLE:
        seed_sample()
    last = weekly_backup()
    win = MainWindow(last)
    win.showMaximized()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
