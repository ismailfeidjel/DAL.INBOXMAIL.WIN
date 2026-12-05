import sys
import importlib
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel, QPushButton
)
from PyQt5.QtCore import Qt


class TestApp(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Test App")
        self.resize(360, 260)
        self.count = 0
        

        layout = QVBoxLayout(self)

        self.lbl = QLabel("Hello! PyQt5 works ✅")
        self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(self.lbl)

        self.lbl_count = QLabel("Clicks: 0")
        self.lbl_count.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_count)

        btn_click = QPushButton("Click me")
        btn_click.clicked.connect(self.on_click)
        layout.addWidget(btn_click)

        btn_libs = QPushButton("Check libraries")
        btn_libs.clicked.connect(self.check_libs)
        layout.addWidget(btn_libs)

        self.lbl_libs = QLabel("")
        self.lbl_libs.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_libs)

    def on_click(self):
        self.count += 1
        self.lbl_count.setText(f"Clicks: {self.count}")

    def check_libs(self):
        lines = [f"Python {sys.version.split()[0]}"]
        for name in ["PyQt5", "PIL", "win32com"]:
            try:
                importlib.import_module(name)
                lines.append(f"✅ {name}")
            except ImportError:
                lines.append(f"❌ {name} (not installed)")
        self.lbl_libs.setText("\n".join(lines))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TestApp()
    window.show()
    sys.exit(app.exec_())