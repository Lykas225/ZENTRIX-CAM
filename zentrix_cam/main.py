import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from pyvistaqt import QtInteractor

from zentrix_cam.cad_import import load_cad


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZENTRIX CAM")
        self.resize(1280, 820)
        self.setMinimumSize(900, 600)
        self.mesh = None

        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(10)

        header = QHBoxLayout()
        title = QLabel("ZENTRIX CAM")
        title.setObjectName("appTitle")
        subtitle = QLabel("CAD / CAM WORKSPACE")
        subtitle.setObjectName("subtitle")
        header.addWidget(title)
        header.addWidget(subtitle)
        header.addStretch(1)

        self.open_button = QPushButton("ОТКРЫТЬ / ИМПОРТИРОВАТЬ МОДЕЛЬ")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setMinimumHeight(42)
        self.open_button.clicked.connect(self.open_model)
        header.addWidget(self.open_button)

        self.fit_button = QPushButton("ВПИСАТЬ")
        self.fit_button.setMinimumHeight(42)
        self.fit_button.clicked.connect(self.fit_model)
        header.addWidget(self.fit_button)

        root.addLayout(header)

        self.viewport_frame = QFrame()
        self.viewport_frame.setObjectName("viewport")
        viewport_layout = QVBoxLayout(self.viewport_frame)
        viewport_layout.setContentsMargins(2, 2, 2, 2)

        self.plotter = QtInteractor(self.viewport_frame)
        viewport_layout.addWidget(self.plotter.interactor)
        self.plotter.set_background("#172333")
        root.addWidget(self.viewport_frame, 1)

        self.file_label = QLabel("Модель не загружена. Нажмите «ОТКРЫТЬ / ИМПОРТИРОВАТЬ МОДЕЛЬ».")
        self.file_label.setObjectName("status")
        self.file_label.setWordWrap(True)
        root.addWidget(self.file_label)

        note = QLabel(
            "Поддерживаются STEP, STP, IGES, IGS и STL. Импорт IPT выполняется через установленный Autodesk Inventor. "
            "Построение траекторий и генерация управляющей программы пока не реализованы."
        )
        note.setObjectName("note")
        note.setWordWrap(True)
        root.addWidget(note)

        self.setCentralWidget(central)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #101923; color: #e7eef7; }
            QLabel#appTitle { font-size: 23px; font-weight: 700; color: #ffffff; }
            QLabel#subtitle { color: #8da7c3; font-size: 11px; padding-left: 8px; }
            QPushButton {
                background: #26384b; color: #eff6ff; border: 1px solid #405a74;
                border-radius: 6px; padding: 8px 13px; font-weight: 600;
            }
            QPushButton:hover { background: #34516e; }
            QPushButton#primaryButton {
                background: #1769aa; border: 1px solid #2788d2;
                padding-left: 16px; padding-right: 16px;
            }
            QPushButton#primaryButton:hover { background: #2180c8; }
            QFrame#viewport { background: #172333; border: 1px solid #30445a; border-radius: 7px; }
            QLabel#status { color: #b9d7f2; padding: 4px 2px; }
            QLabel#note { color: #91a4b8; font-size: 11px; }
        """)

    def open_model(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Импорт CAD-модели",
            str(Path.home()),
            "CAD-модели (*.step *.stp *.iges *.igs *.stl *.ipt);;Все файлы (*.*)",
        )
        if not filename:
            return

        self.open_button.setEnabled(False)
        self.file_label.setText("Загрузка модели...")
        QApplication.processEvents()

        try:
            mesh = load_cad(filename)
            if mesh is None or mesh.n_points == 0:
                raise RuntimeError("В выбранном файле не найдена геометрия.")

            self.plotter.clear()
            self.plotter.add_mesh(
                mesh,
                color="#9fc7e8",
                show_edges=False,
                smooth_shading=True,
            )
            self.plotter.reset_camera()
            self.mesh = mesh
            self.file_label.setText(
                f"Загружено: {Path(filename).name} | "
                f"Точек: {mesh.n_points:,} | Полигонов: {mesh.n_cells:,}"
            )
        except Exception as exc:
            self.file_label.setText("Не удалось импортировать выбранную модель.")
            QMessageBox.critical(
                self,
                "Ошибка импорта",
                f"Файл: {filename}\n\nПричина: {exc}",
            )
        finally:
            self.open_button.setEnabled(True)

    def fit_model(self):
        if self.mesh is not None:
            self.plotter.reset_camera()

    def closeEvent(self, event):
        try:
            self.plotter.close()
        finally:
            super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ZENTRIX CAM")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
