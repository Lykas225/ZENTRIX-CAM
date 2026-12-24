import sys
from PySide6.QtWidgets import QApplication, QMainWindow, QLabel
from PySide6.QtCore import Qt


class ZentrixCAM(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZENTRIX CAM")
        self.resize(1200, 800)

        label = QLabel("ZENTRIX CAM — CAD/CAM workspace")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(label)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = ZentrixCAM()
    window.show()
    sys.exit(app.exec())
