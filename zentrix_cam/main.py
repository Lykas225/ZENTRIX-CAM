import sys
from pathlib import Path

import pyvista as pv
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from pyvistaqt import QtInteractor

from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.cad_import import load_cad


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZENTRIX CAM")
        self.resize(1440, 900)
        self.setMinimumSize(1080, 680)

        self.mesh = None
        self.stock_result = None
        self.wcs_origin = None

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

        self.open_button = QPushButton("ОТКРЫТЬ МОДЕЛЬ")
        self.open_button.setObjectName("primaryButton")
        self.open_button.setMinimumHeight(42)
        self.open_button.clicked.connect(self.open_model)
        header.addWidget(self.open_button)

        self.fit_button = QPushButton("ВПИСАТЬ")
        self.fit_button.setMinimumHeight(42)
        self.fit_button.clicked.connect(self.fit_model)
        header.addWidget(self.fit_button)
        root.addLayout(header)

        work_area = QHBoxLayout()
        work_area.setSpacing(12)

        self.viewport_frame = QFrame()
        self.viewport_frame.setObjectName("viewport")
        viewport_layout = QVBoxLayout(self.viewport_frame)
        viewport_layout.setContentsMargins(2, 2, 2, 2)
        self.plotter = QtInteractor(self.viewport_frame)
        self.plotter.set_background("#172333")
        viewport_layout.addWidget(self.plotter.interactor)
        work_area.addWidget(self.viewport_frame, 1)

        work_area.addWidget(self.build_setup_panel(), 0)
        root.addLayout(work_area, 1)

        self.file_label = QLabel(
            "Модель не загружена. Откройте STEP, IGES, STL или IPT."
        )
        self.file_label.setObjectName("status")
        self.file_label.setWordWrap(True)
        root.addWidget(self.file_label)

        note = QLabel(
            "Этап CAM-подготовки: модель, заготовка и положение рабочего нуля. "
            "Траектории инструмента и управляющая программа пока не рассчитываются."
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
            QGroupBox {
                border: 1px solid #344b63; border-radius: 6px;
                margin-top: 10px; padding: 10px 8px 8px 8px;
                font-weight: 700; color: #c9def1;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
            QComboBox, QDoubleSpinBox {
                background: #1b2a3a; color: #eef5fc; border: 1px solid #405a74;
                border-radius: 4px; padding: 5px;
                min-height: 24px;
            }
            QLabel#status { color: #b9d7f2; padding: 4px 2px; }
            QLabel#note { color: #91a4b8; font-size: 11px; }
            QLabel#muted { color: #93a9bf; font-size: 11px; }
        """)

    def build_setup_panel(self):
        panel = QWidget()
        panel.setMinimumWidth(300)
        panel.setMaximumWidth(350)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        machine_group = QGroupBox("СТАНОК И УПРАВЛЕНИЕ")
        machine_form = QFormLayout(machine_group)
        self.machine_type = QComboBox()
        self.machine_type.addItems([
            "Фрезерный",
            "Токарный",
            "Токарно-фрезерный",
        ])
        self.controller_label = QLabel("FANUC")
        self.controller_label.setStyleSheet("font-weight: 700; color: #78b9f1;")
        machine_form.addRow("Тип станка:", self.machine_type)
        machine_form.addRow("Система ЧПУ:", self.controller_label)
        layout.addWidget(machine_group)

        stock_group = QGroupBox("ЗАГОТОВКА")
        stock_form = QFormLayout(stock_group)

        self.stock_type = QComboBox()
        self.stock_type.addItem("Прямоугольная", "block")
        self.stock_type.addItem("Цилиндрическая", "cylinder")

        self.material = QComboBox()
        self.material.addItems([
            "Конструкционная сталь",
            "Нержавеющая сталь",
            "Алюминий",
            "Латунь",
            "Титан",
            "Пластик",
            "Другое",
        ])

        self.units = QComboBox()
        self.units.addItems(["мм", "дюйм"])
        self.units.setToolTip(
            "Выберите единицы, в которых задана импортированная CAD-модель."
        )

        self.allowance = QDoubleSpinBox()
        self.allowance.setRange(0.0, 100000.0)
        self.allowance.setDecimals(3)
        self.allowance.setSingleStep(0.5)
        self.allowance.setValue(2.0)
        self.allowance.setSuffix(" мм")

        stock_form.addRow("Тип:", self.stock_type)
        stock_form.addRow("Материал:", self.material)
        stock_form.addRow("Единицы модели:", self.units)
        stock_form.addRow("Припуск со всех сторон:", self.allowance)
        layout.addWidget(stock_group)

        wcs_group = QGroupBox("РАБОЧИЙ НУЛЬ (WCS)")
        wcs_form = QFormLayout(wcs_group)
        self.wcs_mode = QComboBox()
        self.wcs_mode.addItem("Центр снизу", "bottom_center")
        self.wcs_mode.addItem("Центр сверху", "top_center")
        self.wcs_mode.addItem("Центр заготовки", "stock_center")
        self.wcs_mode.addItem("Нижний левый угол", "lower_corner")
        wcs_form.addRow("Положение G54:", self.wcs_mode)
        layout.addWidget(wcs_group)

        self.stock_button = QPushButton("РАССЧИТАТЬ ЗАГОТОВКУ")
        self.stock_button.setObjectName("primaryButton")
        self.stock_button.setMinimumHeight(40)
        self.stock_button.clicked.connect(self.calculate_stock)
        layout.addWidget(self.stock_button)

        self.stock_summary = QLabel(
            "Заготовка ещё не рассчитана. Загрузите модель и нажмите кнопку."
        )
        self.stock_summary.setWordWrap(True)
        self.stock_summary.setObjectName("muted")
        layout.addWidget(self.stock_summary)

        self.units.currentTextChanged.connect(self.update_units)
        self.wcs_mode.currentIndexChanged.connect(self.update_wcs)
        layout.addStretch(1)
        return panel

    def update_units(self, unit):
        self.allowance.setSuffix(f" {unit}")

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

            self.mesh = mesh
            self.stock_result = None
            self.wcs_origin = None
            self.stock_summary.setText(
                "Модель загружена. Укажите тип заготовки и припуск, "
                "затем рассчитайте заготовку."
            )
            self.refresh_scene(reset_camera=True)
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

    def calculate_stock(self):
        if self.mesh is None:
            QMessageBox.information(
                self, "Нет модели", "Сначала загрузите CAD-модель."
            )
            return

        try:
            self.stock_result = create_stock(
                self.mesh,
                kind=self.stock_type.currentData(),
                allowance=self.allowance.value(),
            )
            self.wcs_origin = get_wcs_origin(
                self.stock_result,
                mode=self.wcs_mode.currentData(),
            )
            self.refresh_scene(reset_camera=True)

            dx, dy, dz = self.stock_result.dimensions
            x, y, z = self.wcs_origin
            unit = self.units.currentText()
            shape_name = self.stock_type.currentText()
            self.stock_summary.setText(
                f"{shape_name}\n"
                f"X: {dx:.3f} {unit}\n"
                f"Y: {dy:.3f} {unit}\n"
                f"Z: {dz:.3f} {unit}\n\n"
                f"G54 / X0 Y0 Z0:\n"
                f"X {x:.3f}\nY {y:.3f}\nZ {z:.3f}"
            )
            self.file_label.setText(
                "Заготовка рассчитана и показана полупрозрачным объёмом. "
                "Это геометрическая подготовка, не расчёт траектории."
            )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка заготовки", str(exc))

    def update_wcs(self):
        if self.stock_result is None:
            return
        try:
            self.wcs_origin = get_wcs_origin(
                self.stock_result,
                mode=self.wcs_mode.currentData(),
            )
            self.refresh_scene(reset_camera=False)
            dx, dy, dz = self.stock_result.dimensions
            x, y, z = self.wcs_origin
            unit = self.units.currentText()
            self.stock_summary.setText(
                f"{self.stock_type.currentText()}\n"
                f"X: {dx:.3f} {unit}\nY: {dy:.3f} {unit}\nZ: {dz:.3f} {unit}\n\n"
                f"G54 / X0 Y0 Z0:\nX {x:.3f}\nY {y:.3f}\nZ {z:.3f}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка рабочего нуля", str(exc))

    def refresh_scene(self, reset_camera=False):
        self.plotter.clear()

        if self.mesh is not None:
            self.plotter.add_mesh(
                self.mesh,
                color="#9fc7e8",
                show_edges=False,
                smooth_shading=True,
            )

        if self.stock_result is not None:
            self.plotter.add_mesh(
                self.stock_result.geometry,
                color="#d89a43",
                opacity=0.20,
                show_edges=True,
                line_width=1,
            )

        if self.wcs_origin is not None and self.stock_result is not None:
            axis_length = max(max(self.stock_result.dimensions) * 0.18, 1e-4)
            axes = [
                ((1.0, 0.0, 0.0), "#ef6262"),
                ((0.0, 1.0, 0.0), "#55c982"),
                ((0.0, 0.0, 1.0), "#5b9ef0"),
            ]
            for direction, color in axes:
                arrow = pv.Arrow(
                    start=self.wcs_origin,
                    direction=direction,
                    scale=axis_length,
                    tip_length=0.22,
                    tip_radius=0.045,
                    shaft_radius=0.012,
                )
                self.plotter.add_mesh(arrow, color=color, lighting=False)

        if reset_camera:
            self.plotter.reset_camera()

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
