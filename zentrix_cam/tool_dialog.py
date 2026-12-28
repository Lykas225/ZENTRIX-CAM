"""Structured editor for the ZENTRIX CAM custom tool library."""
from __future__ import annotations

import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QScrollArea,
    QWidget,
)

from zentrix_cam.cam_library import (
    MachinePreset,
    MaterialPreset,
    ToolDefinition,
    calculate_cutting_data,
)


KIND_OPTIONS = (
    ("Концевая фреза", "end_mill"),
    ("Торцевая фреза", "face_mill"),
    ("Сферическая фреза", "ball_end_mill"),
    ("Сверло", "drill"),
)

KIND_PRESETS = {
    "end_mill": {
        "diameter_mm": 10.0, "flute_count": 4, "max_rpm": 12000,
        "max_feed_mm_min": 3500.0, "stickout_mm": 30.0,
        "holder": "BT40 ER32", "center_cutting": True,
        "description": "Твердосплавная концевая фреза. Уточните геометрию по паспорту инструмента.",
    },
    "face_mill": {
        "diameter_mm": 32.0, "flute_count": 5, "max_rpm": 8000,
        "max_feed_mm_min": 4500.0, "stickout_mm": 45.0,
        "holder": "BT40 face mill", "center_cutting": False,
        "description": "Торцевая фреза. Проверьте допустимые обороты и тип сменных пластин.",
    },
    "ball_end_mill": {
        "diameter_mm": 6.0, "flute_count": 2, "max_rpm": 16000,
        "max_feed_mm_min": 1800.0, "stickout_mm": 25.0,
        "holder": "BT40 ER25", "center_cutting": True,
        "description": "Сферическая фреза для профильной обработки.",
    },
    "drill": {
        "diameter_mm": 8.0, "flute_count": 2, "max_rpm": 6000,
        "max_feed_mm_min": 1200.0, "stickout_mm": 35.0,
        "holder": "BT40 Weldon", "center_cutting": True,
        "description": "Спиральное сверло. Уточните материал и геометрию сверла.",
    },
}


class CustomToolDialog(QDialog):
    """Edit one custom tool with grouped fields and a live cutting-data estimate."""

    def __init__(
        self,
        parent=None,
        *,
        existing: dict | None = None,
        material: MaterialPreset,
        machine: MachinePreset,
        tool_id: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Библиотека инструментов · ZENTRIX CAM")
        self.setMinimumWidth(560)
        self.setMaximumHeight(740)
        self.resize(620, 680)
        self.setModal(True)
        self._existing = dict(existing or {})
        self._material = material
        self._machine = machine
        self._tool_id = tool_id or self._existing.get("tool_id") or f"custom_{uuid.uuid4().hex}"
        self.result_tool: ToolDefinition | None = None

        root = QVBoxLayout(self)
        root.setSpacing(10)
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

        identity_group = QGroupBox("ИДЕНТИФИКАЦИЯ")
        identity_form = QFormLayout(identity_group)
        self.name_edit = QLineEdit(self._existing.get("name", "Моя фреза"))
        self.name_edit.setPlaceholderText("Например: Фреза Ø8 · Alu")
        self.kind_combo = QComboBox()
        for label, kind in KIND_OPTIONS:
            self.kind_combo.addItem(label, kind)
        kind_index = self.kind_combo.findData(self._existing.get("kind", "end_mill"))
        self.kind_combo.setCurrentIndex(max(0, kind_index))
        identity_form.addRow("Название:", self.name_edit)
        identity_form.addRow("Тип:", self.kind_combo)
        content_layout.addWidget(identity_group)

        geometry_group = QGroupBox("ГЕОМЕТРИЯ")
        geometry_form = QFormLayout(geometry_group)
        self.diameter = self._double_spin(0.001, 1000.0, self._value("diameter_mm", 10.0), 3, 0.1, " мм")
        self.flutes = QSpinBox()
        self.flutes.setRange(1, 100)
        self.flutes.setValue(int(self._value("flute_count", 4)))
        self.stickout = self._double_spin(0.001, 1000.0, self._value("stickout_mm", 30.0), 2, 1.0, " мм")
        self.center_cutting = QCheckBox("Разрешено осевое врезание")
        self.center_cutting.setChecked(bool(self._value("center_cutting", True)))
        geometry_form.addRow("Диаметр:", self.diameter)
        geometry_form.addRow("Количество зубьев / режущих кромок:", self.flutes)
        geometry_form.addRow("Вылет от торца держателя:", self.stickout)
        geometry_form.addRow("", self.center_cutting)
        preset_row = QHBoxLayout()
        self.preset_button = QPushButton("ЗАПОЛНИТЬ ТИПОВЫЕ ПАРАМЕТРЫ")
        self.preset_button.clicked.connect(self.apply_kind_preset)
        preset_row.addWidget(self.preset_button)
        preset_row.addStretch(1)
        geometry_form.addRow("", preset_row)
        content_layout.addWidget(geometry_group)

        limits_group = QGroupBox("ОГРАНИЧЕНИЯ И ОСНАСТКА")
        limits_form = QFormLayout(limits_group)
        self.max_rpm = self._int_spin(1, 100000, int(self._value("max_rpm", 12000)), 100, " об/мин")
        self.max_feed = self._double_spin(0.001, 1000000.0, self._value("max_feed_mm_min", 3500.0), 1, 50.0, " мм/мин")
        self.holder = QLineEdit(self._existing.get("holder", "BT40 ER32"))
        limits_form.addRow("Максимальные обороты:", self.max_rpm)
        limits_form.addRow("Максимальная подача:", self.max_feed)
        limits_form.addRow("Держатель:", self.holder)
        content_layout.addWidget(limits_group)

        notes_group = QGroupBox("ПРИМЕЧАНИЕ")
        notes_layout = QVBoxLayout(notes_group)
        self.description = QTextEdit()
        self.description.setPlainText(self._existing.get("description", "Пользовательский инструмент."))
        self.description.setMinimumHeight(66)
        self.description.setMaximumHeight(100)
        notes_layout.addWidget(self.description)
        content_layout.addWidget(notes_group)

        estimate_group = QGroupBox("РАСЧЁТНАЯ ОЦЕНКА ДЛЯ ТЕКУЩИХ МАТЕРИАЛА И СТАНКА")
        estimate_layout = QVBoxLayout(estimate_group)
        self.estimate_label = QLabel()
        self.estimate_label.setWordWrap(True)
        self.estimate_label.setObjectName("muted")
        estimate_layout.addWidget(self.estimate_label)
        content_layout.addWidget(estimate_group)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("СОХРАНИТЬ ИНСТРУМЕНТ")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("ОТМЕНА")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        root.addWidget(self.buttons)

        self.diameter.valueChanged.connect(self.update_estimate)
        self.flutes.valueChanged.connect(self.update_estimate)
        self.max_rpm.valueChanged.connect(self.update_estimate)
        self.max_feed.valueChanged.connect(self.update_estimate)
        self.stickout.valueChanged.connect(self.update_estimate)
        self.name_edit.textChanged.connect(self.update_estimate)
        self.kind_combo.currentIndexChanged.connect(self.update_estimate)
        self.update_estimate()

    @staticmethod
    def _double_spin(minimum, maximum, value, decimals, step, suffix):
        spin = QDoubleSpinBox()
        spin.setRange(float(minimum), float(maximum))
        spin.setDecimals(decimals)
        spin.setSingleStep(float(step))
        spin.setValue(float(value))
        spin.setSuffix(suffix)
        return spin

    @staticmethod
    def _int_spin(minimum, maximum, value, step, suffix):
        spin = QSpinBox()
        spin.setRange(int(minimum), int(maximum))
        spin.setSingleStep(int(step))
        spin.setValue(int(value))
        spin.setSuffix(suffix)
        return spin

    def _value(self, key, default):
        return self._existing.get(key, default)

    def apply_kind_preset(self):
        preset = KIND_PRESETS[self.kind_combo.currentData()]
        self.diameter.setValue(preset["diameter_mm"])
        self.flutes.setValue(preset["flute_count"])
        self.max_rpm.setValue(preset["max_rpm"])
        self.max_feed.setValue(preset["max_feed_mm_min"])
        self.stickout.setValue(preset["stickout_mm"])
        self.holder.setText(preset["holder"])
        self.center_cutting.setChecked(preset["center_cutting"])
        self.description.setPlainText(preset["description"])
        self.update_estimate()

    def build_tool(self) -> ToolDefinition:
        name = self.name_edit.text().strip()
        holder = self.holder.text().strip()
        description = self.description.toPlainText().strip()
        if not name:
            raise ValueError("Укажите название инструмента.")
        if not holder:
            raise ValueError("Укажите держатель инструмента.")
        if not description:
            raise ValueError("Добавьте примечание об инструменте.")
        tool = ToolDefinition(
            tool_id=self._tool_id,
            name=name,
            kind=self.kind_combo.currentData(),
            diameter_mm=self.diameter.value(),
            flute_count=self.flutes.value(),
            max_rpm=self.max_rpm.value(),
            max_feed_mm_min=self.max_feed.value(),
            stickout_mm=self.stickout.value(),
            holder=holder,
            description=description,
            center_cutting=self.center_cutting.isChecked(),
        )
        tool.validate()
        return tool

    def update_estimate(self, *_args):
        try:
            tool = self.build_tool()
            estimate = calculate_cutting_data(tool, self._material, self._machine)
            limit_note = "Ограничено пределом инструмента или станка." if estimate.limited_by_machine else "По заданным пределам ограничение не сработало."
            self.estimate_label.setText(
                f"Vc ≈ {estimate.cutting_speed_m_min:.1f} м/мин · "
                f"n ≈ {estimate.spindle_rpm} об/мин · "
                f"fz ≈ {estimate.chipload_mm_tooth:.3f} мм/зуб · "
                f"F ≈ {estimate.feed_rate_mm_min:.1f} мм/мин.\n"
                f"{limit_note} Это справочная оценка, а не режим резания для запуска."
            )
        except Exception as exc:
            self.estimate_label.setText(f"Оценка недоступна: {exc}")

    def accept(self):
        try:
            self.result_tool = self.build_tool()
        except Exception as exc:
            QMessageBox.warning(self, "Проверьте параметры инструмента", str(exc))
            return
        super().accept()
