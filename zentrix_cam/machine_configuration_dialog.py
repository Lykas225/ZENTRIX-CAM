from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zentrix_cam.machine_configuration import (
    AxisDefinition,
    MachineConfiguration,
    SpindleDefinition,
    TurretDefinition,
)


class MachineConfigurationDialog(QDialog):
    """Edit a Mill/Turn machine record without asserting machine approval."""

    AXIS_COLUMNS = (
        "ID", "Ось", "Тип", "Направление X,Y,Z", "Мин.", "Макс.",
        "Установлена", "Включена", "Центр вращения X,Y,Z",
    )
    SPINDLE_COLUMNS = (
        "ID", "Роль", "Наличие", "Направление X,Y,Z",
        "Мин. об/мин", "Макс. об/мин", "Синхронизация",
    )
    TURRET_COLUMNS = (
        "ID", "Тип", "Наличие", "Позиций",
        "Ориентация X,Y,Z", "Приводной инструмент", "Ось индексации",
    )

    def __init__(
        self,
        configuration: MachineConfiguration | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Конфигурация станка · Doosan Mill/Turn")
        self.resize(1120, 760)
        self.setMinimumSize(900, 620)
        self.configuration: MachineConfiguration | None = None
        self._initial = configuration or MachineConfiguration(
            machine_id="doosan-mill-turn"
        )

        root = QVBoxLayout(self)
        heading = QLabel("КИНЕМАТИКА И КОНФИГУРАЦИЯ СТАНКА")
        heading.setStyleSheet("font-size: 15pt; font-weight: 700;")
        root.addWidget(heading)
        caution = QLabel(
            "Заполнение этой формы не подтверждает совместимость постпроцессора. "
            "Mill/Turn NC остаётся заблокированным до отдельной проверки конкретного станка."
        )
        caution.setWordWrap(True)
        caution.setStyleSheet("color: #e5b46a;")
        root.addWidget(caution)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self._build_identity_tab()
        self._build_axes_tab()
        self._build_spindles_tab()
        self._build_turrets_tab()

        self.readiness_label = QLabel()
        self.readiness_label.setWordWrap(True)
        self.readiness_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        root.addWidget(self.readiness_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save_configuration)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
        self._load_configuration(self._initial)
        self._refresh_readiness()

    @staticmethod
    def _add_form_field(form: QFormLayout, label: str, widget: QWidget) -> None:
        form.addRow(label, widget)

    @staticmethod
    def _state_combo(value: bool | None = None) -> QComboBox:
        combo = QComboBox()
        combo.addItem("Неизвестно", None)
        combo.addItem("Да", True)
        combo.addItem("Нет", False)
        index = combo.findData(value)
        combo.setCurrentIndex(index if index >= 0 else 0)
        return combo

    @staticmethod
    def _inventory_combo(value: bool | None = None) -> QComboBox:
        return MachineConfigurationDialog._state_combo(value)

    @staticmethod
    def _text_cell(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (tuple, list)):
            return ", ".join(str(part) for part in value)
        return str(value)

    @staticmethod
    def _set_cell(table: QTableWidget, row: int, column: int, value: Any) -> None:
        table.setItem(row, column, QTableWidgetItem(
            MachineConfigurationDialog._text_cell(value)
        ))

    @staticmethod
    def _read_cell(table: QTableWidget, row: int, column: int) -> str:
        item = table.item(row, column)
        return item.text().strip() if item is not None else ""

    @staticmethod
    def _optional_float(value: str, label: str) -> float | None:
        if not value.strip():
            return None
        try:
            return float(value)
        except ValueError as exc:
            raise ValueError(f"{label}: введите число или оставьте поле пустым.") from exc

    @staticmethod
    def _optional_int(value: str, label: str) -> int | None:
        if not value.strip():
            return None
        try:
            return int(value)
        except ValueError as exc:
            raise ValueError(f"{label}: введите целое число или оставьте поле пустым.") from exc

    @staticmethod
    def _optional_vector(value: str, label: str) -> tuple[float, float, float] | None:
        if not value.strip():
            return None
        parts = [part.strip() for part in value.split(",")]
        if len(parts) != 3:
            raise ValueError(f"{label}: укажите три значения через запятую, например 0, 0, 1.")
        try:
            vector = tuple(float(part) for part in parts)
        except ValueError as exc:
            raise ValueError(f"{label}: координаты должны быть числами.") from exc
        return vector

    @staticmethod
    def _state_from_text(value: str, label: str) -> bool | None:
        normalized = value.strip().casefold()
        if normalized in {"", "?", "unknown", "неизвестно"}:
            return None
        if normalized in {"да", "yes", "true", "1"}:
            return True
        if normalized in {"нет", "no", "false", "0"}:
            return False
        raise ValueError(f"{label}: допустимые значения — Да, Нет или Неизвестно.")

    @staticmethod
    def _blank_row(table: QTableWidget) -> int:
        row = table.rowCount()
        table.insertRow(row)
        for column in range(table.columnCount()):
            table.setItem(row, column, QTableWidgetItem(""))
        return row

    @staticmethod
    def _add_table_controls(
        parent_layout: QVBoxLayout,
        table: QTableWidget,
        add_label: str,
    ) -> None:
        controls = QHBoxLayout()
        add_button = QPushButton(add_label)
        remove_button = QPushButton("УДАЛИТЬ ВЫБРАННУЮ СТРОКУ")
        add_button.clicked.connect(lambda: MachineConfigurationDialog._blank_row(table))
        remove_button.clicked.connect(
            lambda: table.removeRow(table.currentRow())
            if table.currentRow() >= 0 else None
        )
        controls.addWidget(add_button)
        controls.addWidget(remove_button)
        controls.addStretch(1)
        parent_layout.addLayout(controls)

    @staticmethod
    def _create_table(headers: tuple[str, ...]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(list(headers))
        table.setAlternatingRowColors(True)
        table.setWordWrap(False)
        table.setMinimumHeight(190)
        table.horizontalHeader().setStretchLastSection(True)
        table.verticalHeader().setDefaultSectionSize(28)
        return table

    def _build_identity_tab(self) -> None:
        page = QWidget()
        outer = QVBoxLayout(page)
        identity_group = QGroupBox("ИДЕНТИФИКАЦИЯ И ЧПУ")
        form = QFormLayout(identity_group)

        self.machine_id_edit = QLineEdit()
        self.manufacturer_edit = QLineEdit()
        self.family_edit = QLineEdit()
        self.model_edit = QLineEdit()
        self.variant_edit = QLineEdit()
        self.controller_combo = QComboBox()
        self.controller_combo.addItem("Не выбрано", "")
        self.controller_combo.addItem("FANUC 0i", "FANUC 0i")
        self.controller_combo.addItem("FANUC 31i", "FANUC 31i")
        self.controller_revision_edit = QLineEdit()
        self.installed_options_edit = QLineEdit()
        self.reference_notes_edit = QPlainTextEdit()
        self.reference_notes_edit.setMaximumHeight(90)

        for label, widget in (
            ("Внутренний ID:", self.machine_id_edit),
            ("Производитель:", self.manufacturer_edit),
            ("Семейство:", self.family_edit),
            ("Точная модель:", self.model_edit),
            ("Вариант / исполнение:", self.variant_edit),
            ("Контроллер:", self.controller_combo),
            ("Ревизия ЧПУ:", self.controller_revision_edit),
            ("Установленные опции (через запятую):", self.installed_options_edit),
            ("Примечания / источник данных:", self.reference_notes_edit),
        ):
            self._add_form_field(form, label, widget)

        confirmation_group = QGroupBox("ПОДТВЕРЖДЕНИЕ ИНВЕНТАРИЗАЦИИ")
        confirmation_form = QFormLayout(confirmation_group)
        self.axis_inventory_combo = self._inventory_combo()
        self.spindle_inventory_combo = self._inventory_combo()
        self.turret_inventory_combo = self._inventory_combo()
        self.options_inventory_combo = self._inventory_combo()
        for label, widget in (
            ("Состав осей подтверждён:", self.axis_inventory_combo),
            ("Состав шпинделей подтверждён:", self.spindle_inventory_combo),
            ("Состав револьверов подтверждён:", self.turret_inventory_combo),
            ("Список опций подтверждён:", self.options_inventory_combo),
        ):
            confirmation_form.addRow(label, widget)

        outer.addWidget(identity_group)
        outer.addWidget(confirmation_group)
        outer.addStretch(1)
        self.tabs.addTab(page, "Станок и ЧПУ")

    def _build_axes_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Оси не заполняются автоматически по названию модели. Направление задаётся "
            "единичным вектором; пределы и центры вращения берите из документации станка."
        )
        note.setWordWrap(True)
        self.axes_table = self._create_table(self.AXIS_COLUMNS)
        layout.addWidget(note)
        layout.addWidget(self.axes_table, 1)
        self._add_table_controls(layout, self.axes_table, "ДОБАВИТЬ ОСЬ")
        self.tabs.addTab(page, "Оси")

    def _build_spindles_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Укажите только реально установленное оборудование. Синхронизация главного "
            "и дополнительного шпинделей должна подтверждаться документацией/опциями ЧПУ."
        )
        note.setWordWrap(True)
        self.spindles_table = self._create_table(self.SPINDLE_COLUMNS)
        layout.addWidget(note)
        layout.addWidget(self.spindles_table, 1)
        self._add_table_controls(layout, self.spindles_table, "ДОБАВИТЬ ШПИНДЕЛЬ")
        self.tabs.addTab(page, "Шпиндели")

    def _build_turrets_tab(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel(
            "Опишите каждую револьверную головку отдельно, включая ориентацию, число "
            "позиций и поддержку приводного инструмента."
        )
        note.setWordWrap(True)
        self.turrets_table = self._create_table(self.TURRET_COLUMNS)
        layout.addWidget(note)
        layout.addWidget(self.turrets_table, 1)
        self._add_table_controls(layout, self.turrets_table, "ДОБАВИТЬ РЕВОЛЬВЕР")
        self.tabs.addTab(page, "Револьверы")

    def _load_configuration(self, config: MachineConfiguration) -> None:
        self.machine_id_edit.setText(config.machine_id)
        self.manufacturer_edit.setText(config.manufacturer)
        self.family_edit.setText(config.family)
        self.model_edit.setText(config.model)
        self.variant_edit.setText(config.model_variant)
        controller_index = self.controller_combo.findData(config.controller_family)
        self.controller_combo.setCurrentIndex(controller_index if controller_index >= 0 else 0)
        self.controller_revision_edit.setText(config.controller_revision)
        self.installed_options_edit.setText(", ".join(config.installed_options))
        self.reference_notes_edit.setPlainText(config.reference_notes)

        for combo, value in (
            (self.axis_inventory_combo, config.axis_inventory_confirmed),
            (self.spindle_inventory_combo, config.spindle_inventory_confirmed),
            (self.turret_inventory_combo, config.turret_inventory_confirmed),
            (self.options_inventory_combo, config.options_inventory_confirmed),
        ):
            index = combo.findData(value)
            combo.setCurrentIndex(index if index >= 0 else 0)

        for axis in config.axes:
            row = self._blank_row(self.axes_table)
            values = (
                axis.axis_id, axis.axis_letter, axis.kind, axis.direction_vector,
                axis.minimum, axis.maximum, self._state_label(axis.installed),
                self._state_label(axis.enabled), axis.rotary_center_mm,
            )
            for column, value in enumerate(values):
                self._set_cell(self.axes_table, row, column, value)

        for spindle in config.spindles:
            row = self._blank_row(self.spindles_table)
            values = (
                spindle.spindle_id, spindle.role, self._state_label(spindle.present),
                spindle.orientation_vector, spindle.minimum_rpm, spindle.maximum_rpm,
                self._state_label(spindle.synchronization_supported),
            )
            for column, value in enumerate(values):
                self._set_cell(self.spindles_table, row, column, value)

        for turret in config.turrets:
            row = self._blank_row(self.turrets_table)
            values = (
                turret.turret_id, turret.turret_type, self._state_label(turret.present),
                turret.station_count, turret.orientation_vector,
                self._state_label(turret.driven_tool_supported), turret.indexing_axis_id,
            )
            for column, value in enumerate(values):
                self._set_cell(self.turrets_table, row, column, value)

    @staticmethod
    def _state_label(value: bool | None) -> str:
        if value is True:
            return "Да"
        if value is False:
            return "Нет"
        return "Неизвестно"

    def build_configuration(self) -> MachineConfiguration:
        axes: list[AxisDefinition] = []
        for row in range(self.axes_table.rowCount()):
            values = [
                self._read_cell(self.axes_table, row, column)
                for column in range(self.axes_table.columnCount())
            ]
            if not any(values):
                continue
            axes.append(AxisDefinition(
                axis_id=values[0],
                axis_letter=values[1],
                kind=values[2],
                direction_vector=self._optional_vector(values[3], f"Ось {values[1]} · направление"),
                minimum=self._optional_float(values[4], f"Ось {values[1]} · минимум"),
                maximum=self._optional_float(values[5], f"Ось {values[1]} · максимум"),
                installed=self._state_from_text(values[6], f"Ось {values[1]} · наличие"),
                enabled=self._state_from_text(values[7], f"Ось {values[1]} · включение"),
                rotary_center_mm=self._optional_vector(values[8], f"Ось {values[1]} · центр вращения"),
            ))

        spindles: list[SpindleDefinition] = []
        for row in range(self.spindles_table.rowCount()):
            values = [
                self._read_cell(self.spindles_table, row, column)
                for column in range(self.spindles_table.columnCount())
            ]
            if not any(values):
                continue
            spindles.append(SpindleDefinition(
                spindle_id=values[0],
                role=values[1],
                present=self._state_from_text(values[2], f"Шпиндель {values[0]} · наличие"),
                orientation_vector=self._optional_vector(values[3], f"Шпиндель {values[0]} · направление"),
                minimum_rpm=self._optional_int(values[4], f"Шпиндель {values[0]} · минимум RPM"),
                maximum_rpm=self._optional_int(values[5], f"Шпиндель {values[0]} · максимум RPM"),
                synchronization_supported=self._state_from_text(values[6], f"Шпиндель {values[0]} · синхронизация"),
            ))

        turrets: list[TurretDefinition] = []
        for row in range(self.turrets_table.rowCount()):
            values = [
                self._read_cell(self.turrets_table, row, column)
                for column in range(self.turrets_table.columnCount())
            ]
            if not any(values):
                continue
            turrets.append(TurretDefinition(
                turret_id=values[0],
                turret_type=values[1],
                present=self._state_from_text(values[2], f"Револьвер {values[0]} · наличие"),
                station_count=self._optional_int(values[3], f"Револьвер {values[0]} · число позиций"),
                orientation_vector=self._optional_vector(values[4], f"Револьвер {values[0]} · ориентация"),
                driven_tool_supported=self._state_from_text(values[5], f"Револьвер {values[0]} · приводной инструмент"),
                indexing_axis_id=values[6] or None,
            ))

        config = MachineConfiguration(
            machine_id=self.machine_id_edit.text().strip(),
            manufacturer=self.manufacturer_edit.text().strip(),
            family=self.family_edit.text().strip(),
            model=self.model_edit.text().strip(),
            model_variant=self.variant_edit.text().strip(),
            controller_family=self.controller_combo.currentData(),
            controller_revision=self.controller_revision_edit.text().strip(),
            installed_options=tuple(
                option.strip()
                for option in self.installed_options_edit.text().split(",")
                if option.strip()
            ),
            axes=tuple(axes),
            spindles=tuple(spindles),
            turrets=tuple(turrets),
            axis_inventory_confirmed=self.axis_inventory_combo.currentData(),
            spindle_inventory_confirmed=self.spindle_inventory_combo.currentData(),
            turret_inventory_confirmed=self.turret_inventory_combo.currentData(),
            options_inventory_confirmed=self.options_inventory_combo.currentData(),
            reference_notes=self.reference_notes_edit.toPlainText().strip(),
        )
        config.validate()
        return config

    def _refresh_readiness(self) -> None:
        try:
            config = self.build_configuration()
            readiness = config.evaluate_readiness()
        except (TypeError, ValueError) as exc:
            self.readiness_label.setText(f"Ошибка данных: {exc}")
            self.readiness_label.setStyleSheet("color: #f08a8a;")
            return

        if readiness.status == "incomplete":
            details = "\n".join(f"• {reason}" for reason in readiness.blocking_reasons[:8])
            remaining = len(readiness.blocking_reasons) - 8
            if remaining > 0:
                details += f"\n• И ещё причин: {remaining}"
            self.readiness_label.setText(
                "СОСТОЯНИЕ: НЕ ПОЛНАЯ КОНФИГУРАЦИЯ\n"
                "NC-ЭКСПОРТ MILL/TURN ЗАБЛОКИРОВАН\n" + details
            )
            self.readiness_label.setStyleSheet("color: #e5b46a;")
        else:
            self.readiness_label.setText(
                "СОСТОЯНИЕ: НАСТРОЕНА, НО НЕ ПРОВЕРЕНА\n"
                "NC-ЭКСПОРТ MILL/TURN ВСЁ РАВНО ЗАБЛОКИРОВАН."
            )
            self.readiness_label.setStyleSheet("color: #e5b46a;")

    def save_configuration(self) -> None:
        try:
            self.configuration = self.build_configuration()
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Некорректная конфигурация", str(exc))
            return
        self.accept()
