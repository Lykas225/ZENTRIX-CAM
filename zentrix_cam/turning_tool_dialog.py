"""Editor for validated turning inserts and holders."""
from __future__ import annotations
import uuid
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QGroupBox, QLabel, QLineEdit, QMessageBox, QSpinBox, QVBoxLayout,
    QScrollArea, QWidget,
)
from zentrix_cam.turning_tools import (
    INSERT_SHAPES, TurningToolDefinition, validate_custom_turning_tool_name,
)


class TurningToolDialog(QDialog):
    """Create or edit a turning insert/holder definition."""
    def __init__(self, parent=None, *, existing=None, existing_tools=None):
        super().__init__(parent)
        self.setWindowTitle("Токарный инструмент · ZENTRIX CAM")
        self.setMinimumWidth(520)
        self.setMaximumHeight(740)
        self.resize(600, 660)
        self.setModal(True)
        self._existing = dict(existing or {})
        self._existing_tools = dict(existing_tools or {})
        self.result_tool = None
        self.tool_id = self._existing.get("tool_id") or f"turn_custom_{uuid.uuid4().hex}"
        root = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(12)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

        identity = QGroupBox("ПЛАСТИНА И ИДЕНТИФИКАЦИЯ")
        form = QFormLayout(identity)
        self.name = QLineEdit(self._existing.get("name", "Мой токарный резец"))
        self.insert_code = QLineEdit(self._existing.get("insert_code", "CNMG 120408"))
        self.shape = QComboBox()
        for code, label in INSERT_SHAPES.items():
            self.shape.addItem(f"{code} · {label}", code)
        self.shape.setCurrentIndex(max(0, self.shape.findData(self._existing.get("insert_shape", "CNMG"))))
        self.hand = QComboBox()
        for label, value in (("Правый", "right"), ("Левый", "left"), ("Нейтральный", "neutral")):
            self.hand.addItem(label, value)
        self.hand.setCurrentIndex(max(0, self.hand.findData(self._existing.get("hand", "right"))))
        form.addRow("Название:", self.name)
        form.addRow("Обозначение пластины:", self.insert_code)
        form.addRow("Форма:", self.shape)
        form.addRow("Направление:", self.hand)
        content_layout.addWidget(identity)

        geometry = QGroupBox("ГЕОМЕТРИЯ ПЛАСТИНЫ")
        gf = QFormLayout(geometry)
        self._geometry_form = gf
        self.nose_radius = self._spin(0.001, 10.0, self._value("nose_radius_mm", 0.8), 3, " мм")
        self.inscribed_circle = self._spin(0.1, 100.0, self._value("inscribed_circle_mm", 12.7), 2, " мм")
        self.thickness = self._spin(0.1, 30.0, self._value("insert_thickness_mm", 4.76), 2, " мм")
        self.cutting_width = self._spin(0.0, 30.0, self._value("cutting_width_mm", 0.0), 3, " мм")
        self.thread_pitch = self._spin(0.0, 100.0, self._value("thread_pitch_mm", 0.0), 3, " мм")
        self.clearance = self._spin(0.0, 44.9, self._value("clearance_angle_deg", 0.0), 2, "°")
        gf.addRow("Радиус вершины:", self.nose_radius)
        gf.addRow("Вписанная окружность:", self.inscribed_circle)
        gf.addRow("Толщина пластины:", self.thickness)
        gf.addRow("Режущая ширина (GROOVING / PARTING):", self.cutting_width)
        gf.addRow("Шаг пластины (только THREADING):", self.thread_pitch)
        gf.addRow("Задний угол:", self.clearance)
        content_layout.addWidget(geometry)
        self.shape.currentIndexChanged.connect(self._update_shape_fields)
        self._update_shape_fields()

        holder = QGroupBox("ДЕРЖАВКА И ОГРАНИЧЕНИЯ")
        hf = QFormLayout(holder)
        self.holder_model = QLineEdit(self._existing.get("holder_model", "PCLNR 2525"))
        self.holder_width = self._spin(1, 200, self._value("holder_width_mm", 25), 2, " мм")
        self.holder_height = self._spin(1, 200, self._value("holder_height_mm", 25), 2, " мм")
        self.holder_length = self._spin(1, 1000, self._value("holder_length_mm", 150), 2, " мм")
        self.orientation = QSpinBox()
        self.orientation.setRange(1, 9)
        self.orientation.setValue(int(self._value("orientation_code", 3)))
        self.max_rpm = QSpinBox()
        self.max_rpm.setRange(1, 100000)
        self.max_rpm.setValue(int(self._value("max_rpm", 4000)))
        self.max_feed = self._spin(0.001, 1000000, self._value("max_feed_mm_min", 3000), 1, " мм/мин")
        for label, widget in (
            ("Модель державки:", self.holder_model), ("Ширина:", self.holder_width),
            ("Высота:", self.holder_height), ("Длина:", self.holder_length),
            ("Код ориентации 1–9:", self.orientation), ("Максимальные обороты:", self.max_rpm),
            ("Максимальная подача:", self.max_feed),
        ):
            hf.addRow(label, widget)
        content_layout.addWidget(holder)

        note = QLabel("Для GROOVING задайте режущую ширину, равную ширине канавки; для PARTING — ширину отрезной прорези. Для THREADING укажите шаг пластины: он должен совпадать с шагом операции. Запись старой THREADING-пластины без шага не допускается к расчёту до заполнения этого поля. Компенсация радиуса вершины и 3D-проверка державки пока не выполняются.")
        note.setWordWrap(True)
        content_layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("СОХРАНИТЬ")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("ОТМЕНА")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _update_shape_fields(self, *_args):
        shape = self.shape.currentData()
        is_threading = shape == "THREADING"
        has_cutting_width = shape in {"GROOVING", "PARTING"}
        self.thread_pitch.setVisible(is_threading)
        pitch_label = self._geometry_form.labelForField(self.thread_pitch)
        if pitch_label is not None:
            pitch_label.setVisible(is_threading)
        self.cutting_width.setVisible(has_cutting_width)
        width_label = self._geometry_form.labelForField(self.cutting_width)
        if width_label is not None:
            width_label.setVisible(has_cutting_width)

    def _value(self, key, default):
        return self._existing.get(key, default)

    @staticmethod
    def _spin(minimum, maximum, value, decimals, suffix=""):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(float(value))
        spin.setSuffix(suffix)
        return spin

    def accept(self):
        try:
            tool = TurningToolDefinition(
                tool_id=self.tool_id, name=self.name.text().strip(),
                insert_code=self.insert_code.text().strip(), insert_shape=self.shape.currentData(),
                hand=self.hand.currentData(), nose_radius_mm=self.nose_radius.value(),
                inscribed_circle_mm=self.inscribed_circle.value(), insert_thickness_mm=self.thickness.value(),
                clearance_angle_deg=self.clearance.value(), holder_width_mm=self.holder_width.value(),
                holder_height_mm=self.holder_height.value(), holder_length_mm=self.holder_length.value(),
                orientation_code=self.orientation.value(), max_rpm=self.max_rpm.value(),
                max_feed_mm_min=self.max_feed.value(), holder_model=self.holder_model.text().strip(),
                cutting_width_mm=(self.cutting_width.value() if self.shape.currentData() in {"GROOVING", "PARTING"} else 0.0),
                thread_pitch_mm=(self.thread_pitch.value() if self.shape.currentData() == "THREADING" else 0.0),
            )
            validate_custom_turning_tool_name(tool, self._existing_tools, exclude_tool_id=self._existing.get("tool_id"))
            self.result_tool = tool
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Некорректный токарный инструмент", str(exc))
            return
        super().accept()
