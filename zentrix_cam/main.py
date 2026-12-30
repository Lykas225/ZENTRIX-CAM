import math
import re
import sys
from dataclasses import replace
import uuid
from pathlib import Path

import pyvista as pv
from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QComboBox,
    QDoubleSpinBox,
    QSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QInputDialog,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)
from zentrix_cam.viewport import create_plotter

from zentrix_cam.cam_library import (
    MACHINE_LIBRARY,
    MATERIAL_LIBRARY,
    TOOL_LIBRARY,
    ToolDefinition,
    calculate_cutting_data,
    normalize_custom_tools,
    tool_to_record,
    validate_custom_tool_name,
)
from zentrix_cam.machine_configuration import MachineConfiguration
from zentrix_cam.machine_configuration_dialog import MachineConfigurationDialog
from zentrix_cam.tool_dialog import CustomToolDialog
from zentrix_cam.cam_project import (
    find_missing_project_files,
    load_cam_project,
    save_cam_project,
)
from zentrix_cam.cam_operations import (
    TURNING_PREVIEW_TOOL_ID,
    duplicate_operation_record,
    is_tapered_od_operation_record,
    is_tapered_id_operation_record,
    make_operation_record,
    move_operation_record,
    normalize_operation_records,
)
from zentrix_cam.autodesk_post_engine import generate_autodesk_apt, run_autodesk_post_engine
from zentrix_cam.fanuc_post import (
    FanucPostConfig,
    generate_fanuc_milling_program,
    generate_fanuc_sequence_program,
    write_fanuc_program,
)
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.cad_import import (
    cad_scale_to_mm,
    cad_units_are_embedded,
    load_cad,
)
from zentrix_cam.freecad_bridge import validate_freecad_bridge_configuration
from zentrix_cam.post_library import (
    evaluate_post_engine_compatibility,
    inspect_cps_file,
)
from zentrix_cam.post_profiles import find_post_profile, profiles_for_machine
from zentrix_cam.toolpath_engine import (
    generate_facing_toolpath,
    path_polydata,
)
from zentrix_cam.toolpath_validation import validate_toolpath_result
from zentrix_cam.collision_validation import (
    FixtureBox, MeshObstacle, check_fixture_collisions, check_mesh_collisions,
    check_turning_fixture_collisions, make_mesh_obstacle,
)
from zentrix_cam.operation_sequence import combine_operation_toolpaths
from zentrix_cam.stock_simulation import simulate_2p5d_stock_sequence
from zentrix_cam.turning_simulation import simulate_turning_stock_sequence
from zentrix_cam.turning_operations import (
    generate_od_roughing_preview, generate_facing_turning_preview,
    generate_id_boring_preview, generate_od_grooving_preview,
    generate_od_threading_preview, generate_od_parting_preview,
)
from zentrix_cam.turning_tools import (
    TURNING_TOOL_LIBRARY, normalize_custom_turning_tools, turning_tool_to_record,
    validate_turning_tool_limits, validate_grooving_tool, validate_threading_tool,
    validate_parting_tool,
)
from zentrix_cam.turning_tool_dialog import TurningToolDialog
from zentrix_cam.tool_library_io import read_tool_library, write_tool_library
from zentrix_cam.fanuc_turning_post import (
    FanucTurningPostConfig,
    generate_fanuc_turning_program,
    generate_fanuc_turning_sequence_program,
)
from zentrix_cam.nc_backplot import parse_zentrix_fanuc_program
from zentrix_cam.operations_2d import (
    generate_circular_pocket_toolpath,
    generate_circular_contour_toolpath,
    generate_circular_drilling_pattern_toolpath,
    generate_drilling_pattern_toolpath,
    generate_linear_slot_toolpath,
    generate_rectangular_contour_toolpath,
    generate_rectangular_pocket_toolpath,
)
from zentrix_cam.operations_3d import generate_3d_roughing_toolpath


UNIT_TO_MM = {"mm": 1.0, "inch": 25.4}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ZENTRIX CAM")
        self.resize(1500, 920)
        self.setMinimumSize(1100, 680)

        self.mesh = None
        self.part_path = None
        self.stock_result = None
        self.wcs_origin = None
        self.toolpath_result = None
        self.nc_backplot_result = None
        self.nc_backplot_file = None
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.turning_simulation_error = None
        self.operation_count = 0
        self.custom_tools = {}
        self.custom_turning_tools = {}
        self.operation_records = []
        self.operation_records_by_mode = {"mill": [], "lathe": []}
        self._active_operation_mode = None
        self.operation_toolpaths = {}
        self.selected_operation_id = None
        self.postprocessor_info = None
        self.autodesk_post_engine_path = None
        self.fixture_boxes = []
        self.mesh_obstacles = []
        self._mesh_obstacle_sources = {}
        self.collision_report = None
        self.machine_configuration = None
        self.assembly_preview_only = False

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
        self.open_button.setMinimumHeight(40)
        self.open_button.clicked.connect(self.open_model)
        header.addWidget(self.open_button)

        self.open_project_button = QPushButton("ОТКРЫТЬ CAM-ПРОЕКТ")
        self.open_project_button.setMinimumHeight(40)
        self.open_project_button.clicked.connect(self.open_project)
        header.addWidget(self.open_project_button)

        self.save_project_button = QPushButton("СОХРАНИТЬ ПРОЕКТ")
        self.save_project_button.setMinimumHeight(40)
        self.save_project_button.clicked.connect(self.save_project)
        header.addWidget(self.save_project_button)

        self.fit_button = QPushButton("ВПИСАТЬ")
        self.fit_button.setMinimumHeight(40)
        self.fit_button.clicked.connect(self.fit_model)
        header.addWidget(self.fit_button)
        root.addLayout(header)

        file_menu = self.menuBar().addMenu("Файл")
        open_model_action = QAction("Открыть CAD-модель…", self)
        open_model_action.setShortcut("Ctrl+O")
        open_model_action.triggered.connect(self.open_model)
        file_menu.addAction(open_model_action)
        open_project_action = QAction("Открыть CAM-проект…", self)
        open_project_action.setShortcut("Ctrl+Shift+O")
        open_project_action.triggered.connect(self.open_project)
        file_menu.addAction(open_project_action)
        save_project_action = QAction("Сохранить CAM-проект…", self)
        save_project_action.setShortcut("Ctrl+S")
        save_project_action.triggered.connect(self.save_project)
        file_menu.addAction(save_project_action)
        file_menu.addSeparator()
        export_tools_action = QAction("Экспорт библиотеки инструментов (.ztlib)…", self)
        export_tools_action.triggered.connect(self.export_tool_library)
        file_menu.addAction(export_tools_action)
        import_tools_action = QAction("Импорт библиотеки инструментов (.ztlib)…", self)
        import_tools_action.triggered.connect(self.import_tool_library)
        file_menu.addAction(import_tools_action)
        freecad_ipt_action = QAction("Настроить FreeCAD Portable для импорта IPT…", self)
        freecad_ipt_action.triggered.connect(self.configure_freecad_ipt_import)
        file_menu.addAction(freecad_ipt_action)
        file_menu.addSeparator()
        exit_action = QAction("Выход", self)
        exit_action.setShortcut("Alt+F4")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        cam_menu = self.menuBar().addMenu("Обработка")
        stock_action = QAction("Рассчитать заготовку", self)
        stock_action.triggered.connect(self.calculate_stock)
        cam_menu.addAction(stock_action)
        toolpath_action = QAction("Рассчитать траекторию", self)
        toolpath_action.setShortcut("F5")
        toolpath_action.triggered.connect(self.calculate_toolpath)
        cam_menu.addAction(toolpath_action)
        export_action = QAction("Сформировать FANUC NC preview…", self)
        export_action.triggered.connect(self.export_fanuc_nc)
        cam_menu.addAction(export_action)

        work_area = QHBoxLayout()
        work_area.setSpacing(12)

        project_browser = QFrame()
        project_browser.setObjectName("projectBrowser")
        project_browser.setMinimumWidth(210)
        project_browser.setMaximumWidth(255)
        browser_layout = QVBoxLayout(project_browser)
        browser_layout.setContentsMargins(10, 10, 10, 10)
        browser_layout.setSpacing(8)
        browser_title = QLabel("БРАУЗЕР ПРОЕКТА")
        browser_title.setObjectName("browserTitle")
        browser_layout.addWidget(browser_title)
        self.project_tree = QTreeWidget()
        self.project_tree.setHeaderHidden(True)
        self.project_tree.setIndentation(15)
        self.project_tree.setAnimated(True)
        self.project_tree.setUniformRowHeights(True)
        self.project_tree.setMinimumHeight(300)
        browser_layout.addWidget(self.project_tree, 1)
        work_area.addWidget(project_browser, 0)

        self.viewport_frame = QFrame()
        self.viewport_frame.setObjectName("viewport")
        viewport_layout = QVBoxLayout(self.viewport_frame)
        viewport_layout.setContentsMargins(2, 2, 2, 2)
        self.plotter = create_plotter(self.viewport_frame)
        self.plotter.set_background("#172333")
        viewport_layout.addWidget(self.plotter.interactor)
        work_area.addWidget(self.viewport_frame, 1)
        setup_scroll = QScrollArea()
        setup_scroll.setWidgetResizable(True)
        setup_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        setup_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        setup_scroll.setMinimumWidth(330)
        setup_scroll.setMaximumWidth(390)
        setup_scroll.setWidget(self.build_setup_panel())
        work_area.addWidget(setup_scroll, 0)
        root.addLayout(work_area, 1)

        self.file_label = QLabel(
            "Модель не загружена. Откройте STEP, IGES, STL или IPT."
        )
        self.file_label.setObjectName("status")
        self.file_label.setWordWrap(True)
        root.addWidget(self.file_label)

        note = QLabel(
            "Доступна ограниченная высотная визуализация остатка прямоугольной "
            "заготовки для концевой фрезы. Это не полная симуляция объёма, "
            "не проверка столкновений и не подтверждение безопасности NC."
        )
        note.setObjectName("note")
        note.setWordWrap(True)
        root.addWidget(note)

        self.setCentralWidget(central)
        if self.plotter.available:
            self.statusBar().showMessage("Готово · ZENTRIX CAM · миллиметры")
        else:
            self.statusBar().showMessage(
                "Готово · 3D-просмотр отключён: требуется OpenGL 3.2+ · CAM доступен"
            )
        self.setStyleSheet("""
            QMainWindow, QWidget {
                background: #0d1622; color: #e6edf7;
                font-family: "Segoe UI"; font-size: 10pt;
            }
            QMenuBar {
                background: #111d2b; color: #dce8f5;
                border-bottom: 1px solid #26384b; padding: 4px 8px;
            }
            QMenuBar::item { padding: 7px 12px; background: transparent; }
            QMenuBar::item:selected { background: #203b56; border-radius: 4px; }
            QMenu {
                background: #172638; color: #e6edf7;
                border: 1px solid #35516c; padding: 5px;
            }
            QMenu::item { padding: 7px 28px 7px 12px; border-radius: 3px; }
            QMenu::item:selected { background: #1769aa; }
            QStatusBar {
                background: #111d2b; color: #91a8c0;
                border-top: 1px solid #26384b;
            }
            QLabel#appTitle {
                font-size: 25px; font-weight: 750;
                letter-spacing: 1px; color: #f7fbff;
            }
            QLabel#subtitle {
                color: #7894b2; font-size: 10px;
                letter-spacing: 2px; padding-left: 10px;
            }
            QPushButton {
                background: #1a2b3e; color: #e7f0fa;
                border: 1px solid #304b66; border-radius: 7px;
                padding: 9px 13px; font-weight: 600; min-height: 18px;
            }
            QPushButton:hover { background: #25415d; border-color: #4a7398; }
            QPushButton:pressed { background: #14283b; }
            QPushButton:disabled {
                color: #61758b; background: #172230; border-color: #26384b;
            }
            QPushButton#primaryButton {
                background: #0878c9; border: 1px solid #2699e8;
                color: #ffffff; padding: 10px 16px;
            }
            QPushButton#primaryButton:hover { background: #168de0; }
            QFrame#projectBrowser {
                background: #111e2c; border: 1px solid #2a4057; border-radius: 9px;
            }
            QLabel#browserTitle {
                color: #83b9e8; font-size: 9pt; font-weight: 700;
                letter-spacing: 1px; padding: 2px 3px 7px 3px;
            }
            QTreeWidget {
                background: transparent; color: #c9d8e8; border: none;
                outline: none; padding: 2px;
            }
            QTreeWidget::item { padding: 5px 3px; border-radius: 4px; }
            QTreeWidget::item:hover { background: #1b3045; }
            QTreeWidget::item:selected { background: #174b75; color: #ffffff; }
            QFrame#viewport {
                background: #101d2b; border: 1px solid #2a4057;
                border-radius: 10px;
            }
            QGroupBox {
                background: #111e2c; border: 1px solid #2a4057;
                border-radius: 8px; margin-top: 14px;
                padding: 13px 10px 10px 10px;
                font-weight: 700; color: #bcd4eb;
            }
            QGroupBox::title {
                subcontrol-origin: margin; left: 12px;
                padding: 0 6px; color: #83b9e8;
            }
            QComboBox, QDoubleSpinBox, QListWidget {
                background: #142437; color: #eaf2fb;
                border: 1px solid #304b66; border-radius: 6px;
                padding: 7px; min-height: 24px;
                selection-background-color: #1769aa;
            }
            QComboBox:hover, QDoubleSpinBox:hover, QListWidget:hover {
                border-color: #4c7598;
            }
            QComboBox:focus, QDoubleSpinBox:focus, QListWidget:focus {
                border: 1px solid #218bd5;
            }
            QComboBox QAbstractItemView {
                background: #17283b; color: #eaf2fb;
                selection-background-color: #1769aa;
                border: 1px solid #365674;
            }
            QScrollArea { border: none; background: transparent; }
            QScrollBar:vertical {
                background: #101c29; width: 10px; margin: 2px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical {
                background: #36516b; min-height: 28px; border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover { background: #52789b; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
            QToolTip {
                background: #1b3045; color: #f0f6fc;
                border: 1px solid #4b6d8b; padding: 5px;
            }
            QLabel#status { color: #b9d7f2; padding: 6px 3px; }
            QLabel#note { color: #91a4b8; font-size: 9pt; }
            QLabel#muted { color: #93a9bf; font-size: 9pt; }
        """)
        self.refresh_project_tree()

    def refresh_project_tree(self):
        """Refresh the project browser from current CAM state."""
        if not hasattr(self, "project_tree"):
            return
        self.project_tree.clear()
        root = QTreeWidgetItem(["ZENTRIX CAM"])
        self.project_tree.addTopLevelItem(root)
        document = QTreeWidgetItem(["Документ"])
        root.addChild(document)
        model_name = Path(self.part_path).name if self.part_path else "не загружена"
        model_item = QTreeWidgetItem([f"CAD-модель · {model_name}"])
        model_item.setToolTip(0, self.part_path or "Откройте STEP, IGES, STL или IPT-файл")
        document.addChild(model_item)
        stock_state = "рассчитана" if self.stock_result is not None else "не рассчитана"
        document.addChild(QTreeWidgetItem([f"Заготовка · {stock_state}"]))
        wcs_state = "G54 задан" if self.wcs_origin is not None else "не задан"
        document.addChild(QTreeWidgetItem([f"Рабочий ноль · {wcs_state}"]))
        fixture_state = f"{len(self.fixture_boxes)} задано"
        document.addChild(QTreeWidgetItem([f"Зажимы · {fixture_state}"]))

        machine = QTreeWidgetItem(["Станок и инструмент"])
        root.addChild(machine)
        machine.addChild(QTreeWidgetItem([f"Тип · {self.machine_type.currentText()}"]))
        if self.machine_type.currentData() == "mill_turn":
            config_state = (
                "не задана" if self.machine_configuration is None
                else self.machine_configuration.evaluate_readiness().status
            )
            machine.addChild(QTreeWidgetItem([f"Конфигурация Mill/Turn · {config_state}"]))
        machine.addChild(QTreeWidgetItem([f"Инструмент · {self.current_tool().name}"]))
        machine.addChild(QTreeWidgetItem([f"Материал · {self.current_material().name}"]))

        operations = QTreeWidgetItem([f"Операции · {len(self.operation_records)}"])
        root.addChild(operations)
        for index, record in enumerate(self.operation_records, start=1):
            item = QTreeWidgetItem([f"{index:02d} · {record['name']}"])
            item.setToolTip(
                0,
                f"Стратегия: {record['operation_type']} | "
                f"Инструмент: {record['tool_id']} | ID: {record['id']}",
            )
            operations.addChild(item)
        if self.toolpath_result is not None:
            path_item = QTreeWidgetItem(["Текущая траектория · рассчитана"])
            path_item.setToolTip(0, self.toolpath_result.name)
            operations.addChild(path_item)
        elif not self.operation_records:
            operations.addChild(QTreeWidgetItem(["Операций пока нет"]))
        self.project_tree.expandAll()

    def build_setup_panel(self):
        panel = QWidget()
        panel.setMinimumWidth(330)
        panel.setMaximumWidth(390)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)

        machine_group = QGroupBox("СТАНОК И УПРАВЛЕНИЕ")
        machine_form = QFormLayout(machine_group)
        self.machine_type = QComboBox()
        self.machine_type.addItem("Фрезерный", "mill")
        self.machine_type.addItem("Токарный", "lathe")
        self.machine_type.addItem("Токарно-фрезерный", "mill_turn")
        self.controller_label = QLabel("FANUC")
        self.controller_label.setStyleSheet("font-weight: 700; color: #78b9f1;")
        machine_form.addRow("Тип станка:", self.machine_type)
        machine_form.addRow("Система ЧПУ:", self.controller_label)
        self.machine_configuration_button = QPushButton("НАСТРОИТЬ MILL/TURN")
        self.machine_configuration_button.clicked.connect(self.configure_machine)
        self.machine_configuration_status = QLabel("Не настроена")
        self.machine_configuration_status.setObjectName("muted")
        self.machine_configuration_status.setWordWrap(True)
        machine_form.addRow("Конфигурация:", self.machine_configuration_status)
        machine_form.addRow(self.machine_configuration_button)
        self.machine_capability_note = QLabel()
        self.machine_capability_note.setObjectName("muted")
        self.machine_capability_note.setWordWrap(True)
        machine_form.addRow(self.machine_capability_note)
        layout.addWidget(machine_group)
        self.machine_group = machine_group

        stock_group = QGroupBox("ЗАГОТОВКА И МАТЕРИАЛ")
        stock_form = QFormLayout(stock_group)

        self.stock_type = QComboBox()
        self.stock_type.addItem("Прямоугольная", "block")
        self.stock_type.addItem("Цилиндрическая", "cylinder")

        self.material = QComboBox()
        for material_id, preset in MATERIAL_LIBRARY.items():
            self.material.addItem(preset.name, material_id)

        self.source_units = QComboBox()
        self.source_units.addItem("Миллиметры (мм)", "mm")
        self.source_units.addItem("Дюймы (inch)", "inch")
        self.source_units.setToolTip(
            "STEP/IGES и Inventor автоматически приводятся к мм по единицам файла. "
            "Этот выбор применяется только к STL, у которого нет встроенных единиц."
        )

        self.allowance = self.make_spin(0.0, 100000.0, 2.0, 0.5, 3, " мм")
        stock_form.addRow("Тип:", self.stock_type)
        stock_form.addRow("Материал:", self.material)
        stock_form.addRow("Единицы STL (если выбрана сетка):", self.source_units)
        stock_form.addRow("Припуск:", self.allowance)
        layout.addWidget(stock_group)
        self.stock_group = stock_group

        wcs_group = QGroupBox("РАБОЧИЙ НУЛЬ (WCS)")
        wcs_form = QFormLayout(wcs_group)
        self.wcs_mode = QComboBox()
        self.wcs_mode.addItem("Центр снизу", "bottom_center")
        self.wcs_mode.addItem("Центр сверху", "top_center")
        self.wcs_mode.addItem("Центр заготовки", "stock_center")
        self.wcs_mode.addItem("Нижний левый угол", "lower_corner")
        wcs_form.addRow("Положение G54:", self.wcs_mode)
        layout.addWidget(wcs_group)
        self.wcs_group = wcs_group

        tool_group = QGroupBox("ИНСТРУМЕНТ")
        tool_form = QFormLayout(tool_group)
        self.tool_combo = QComboBox()
        for tool_id, tool in TOOL_LIBRARY.items():
            self.tool_combo.addItem(tool.name, tool_id)
        tool_actions = QHBoxLayout()
        self.add_tool_button = QPushButton("СОЗДАТЬ СВОЙ")
        self.add_tool_button.clicked.connect(self.add_custom_tool)
        self.edit_tool_button = QPushButton("ИЗМЕНИТЬ")
        self.edit_tool_button.clicked.connect(self.edit_custom_tool)
        self.remove_tool_button = QPushButton("УДАЛИТЬ СВОЙ")
        self.remove_tool_button.clicked.connect(self.remove_custom_tool)
        tool_actions.addWidget(self.add_tool_button)
        tool_actions.addWidget(self.edit_tool_button)
        tool_actions.addWidget(self.remove_tool_button)
        tool_form.addRow("Библиотека:", tool_actions)
        self.tool_description = QLabel()
        self.tool_description.setWordWrap(True)
        self.tool_description.setObjectName("muted")
        tool_form.addRow("Инструмент:", self.tool_combo)
        tool_form.addRow("Оснастка:", self.tool_description)
        layout.addWidget(tool_group)
        self.milling_tool_group = tool_group

        fixture_group = QGroupBox("ЗАЖИМЫ И ПРОВЕРКА СТОЛКНОВЕНИЙ")
        fixture_layout = QVBoxLayout(fixture_group)
        self.fixture_list = QListWidget()
        self.fixture_list.setMinimumHeight(78)
        fixture_layout.addWidget(self.fixture_list)
        fixture_buttons = QHBoxLayout()
        self.add_fixture_button = QPushButton("ДОБАВИТЬ")
        self.add_fixture_button.clicked.connect(self.add_fixture_box)
        self.remove_fixture_button = QPushButton("УДАЛИТЬ")
        self.remove_fixture_button.clicked.connect(self.remove_fixture_box)
        fixture_buttons.addWidget(self.add_fixture_button)
        fixture_buttons.addWidget(self.remove_fixture_button)
        fixture_layout.addLayout(fixture_buttons)
        fixture_form = QFormLayout()
        self.fixture_form = fixture_form
        self.holder_diameter = self.make_spin(1.0, 500.0, 30.0, 1.0, 2, " мм")
        self.holder_length = self.make_spin(1.0, 1000.0, 40.0, 1.0, 2, " мм")
        self.collision_clearance = self.make_spin(0.0, 100.0, 1.0, 0.5, 2, " мм")
        fixture_form.addRow("Диаметр державки:", self.holder_diameter)
        fixture_form.addRow("Длина державки:", self.holder_length)
        fixture_form.addRow("Дополнительный зазор:", self.collision_clearance)
        fixture_layout.addLayout(fixture_form)
        self.check_collisions_button = QPushButton("ПРОВЕРИТЬ СТОЛКНОВЕНИЯ")
        self.check_collisions_button.setMinimumHeight(38)
        self.check_collisions_button.clicked.connect(self.run_collision_check)
        fixture_layout.addWidget(self.check_collisions_button)
        self.collision_summary = QLabel(
            "Проверка не выполнялась. Добавьте зажимы и рассчитайте траекторию."
        )
        self.collision_summary.setObjectName("muted")
        self.collision_summary.setWordWrap(True)
        fixture_layout.addWidget(self.collision_summary)
        fixture_note = QLabel(
            "Зажим задаётся габаритным параллелепипедом: "
            "Xmin, Xmax, Ymin, Ymax, Zmin, Zmax (мм)."
        )
        fixture_note.setObjectName("muted")
        fixture_note.setWordWrap(True)
        fixture_layout.addWidget(fixture_note)

        mesh_obstacle_label = QLabel("3D-препятствия · STEP / IGES / STL / IPT")
        self.mesh_obstacle_label = mesh_obstacle_label
        mesh_obstacle_label.setObjectName("muted")
        fixture_layout.addWidget(mesh_obstacle_label)
        self.mesh_obstacle_list = QListWidget()
        self.mesh_obstacle_list.setMinimumHeight(65)
        fixture_layout.addWidget(self.mesh_obstacle_list)
        mesh_buttons = QHBoxLayout()
        self.add_mesh_obstacle_button = QPushButton("ИМПОРТ 3D")
        self.add_mesh_obstacle_button.clicked.connect(self.add_mesh_obstacle)
        self.remove_mesh_obstacle_button = QPushButton("УДАЛИТЬ 3D")
        self.remove_mesh_obstacle_button.clicked.connect(self.remove_mesh_obstacle)
        mesh_buttons.addWidget(self.add_mesh_obstacle_button)
        mesh_buttons.addWidget(self.remove_mesh_obstacle_button)
        fixture_layout.addLayout(mesh_buttons)
        self.check_mesh_collisions_button = QPushButton("ПРОВЕРИТЬ ПО 3D-СЕТКАМ")
        self.check_mesh_collisions_button.clicked.connect(self.run_mesh_collision_check)
        fixture_layout.addWidget(self.check_mesh_collisions_button)
        mesh_note = QLabel(
            "Импортированные замкнутые сетки проверяются по треугольникам VTK. "
            "Путь к исходному файлу сохраняется в CAM-проекте. "
            "Проверка дискретная, не является непрерывной симуляцией станка."
        )
        mesh_note.setObjectName("muted")
        mesh_note.setWordWrap(True)
        fixture_layout.addWidget(mesh_note)
        layout.addWidget(fixture_group)
        self.fixture_group = fixture_group

        post_group = QGroupBox("ПОСТПРОЦЕССОР")
        post_layout = QVBoxLayout(post_group)
        post_layout.addWidget(QLabel("Профиль под выбранный тип станка:"))
        self.post_profile_combo = QComboBox()
        self.post_profile_combo.setToolTip(
            "Каталог профилей Autodesk. Выбор профиля не означает, что "
            "постпроцессор уже выполняется или что NC-программа проверена."
        )
        self.post_profile_combo.currentIndexChanged.connect(
            self.update_post_profile_details
        )
        post_layout.addWidget(self.post_profile_combo)
        self.post_profile_details = QLabel()
        self.post_profile_details.setObjectName("muted")
        self.post_profile_details.setWordWrap(True)
        post_layout.addWidget(self.post_profile_details)
        self.postprocessor_label = QLabel(
            "Локальный файл .cps не выбран. Метаданные можно прочитать безопасно."
        )
        self.postprocessor_label.setObjectName("muted")
        self.postprocessor_label.setWordWrap(True)
        post_layout.addWidget(self.postprocessor_label)
        self.postprocessor_button = QPushButton("ВЫБРАТЬ ЛОКАЛЬНЫЙ ФАЙЛ .CPS")
        self.postprocessor_button.clicked.connect(self.choose_postprocessor)
        post_layout.addWidget(self.postprocessor_button)
        self.autodesk_post_engine_label = QLabel(
            "Локальный Autodesk Post Engine не выбран. Путь к движку хранится только на этом компьютере."
        )
        self.autodesk_post_engine_label.setObjectName("muted")
        self.autodesk_post_engine_label.setWordWrap(True)
        post_layout.addWidget(self.autodesk_post_engine_label)
        self.autodesk_post_engine_button = QPushButton("ВЫБРАТЬ AUTODESK post.exe")
        self.autodesk_post_engine_button.clicked.connect(self.choose_autodesk_post_engine)
        post_layout.addWidget(self.autodesk_post_engine_button)
        post_layout.addWidget(QLabel("Ревизия выбранного Autodesk Post Engine:"))
        self.autodesk_post_engine_revision = QSpinBox()
        self.autodesk_post_engine_revision.setRange(0, 999999)
        self.autodesk_post_engine_revision.setSpecialValueText("Не подтверждена")
        self.autodesk_post_engine_revision.setValue(0)
        self.autodesk_post_engine_revision.setToolTip(
            "Введите фактическую ревизию Post Engine после проверки в Autodesk CAM "
            "Help/Tutorials → About или через официальный Dumper post. "
            "Номер Version файла .cps — другой номер и сюда не подходит. "
            "Убедитесь, что выбранный post.exe относится к этой же установке Autodesk CAM."
        )
        self.autodesk_post_engine_revision.valueChanged.connect(
            self.update_autodesk_post_availability
        )
        post_layout.addWidget(self.autodesk_post_engine_revision)
        engine_revision_note = QLabel(
            "Для Doosan VMC требуется минимум 45917 либо более высокая ревизия, "
            "если она указана в самом .cps. Версия скрипта .cps не равна версии Engine. "
            "После выбора другого post.exe ревизию нужно подтвердить заново."
        )
        engine_revision_note.setObjectName("muted")
        engine_revision_note.setWordWrap(True)
        post_layout.addWidget(engine_revision_note)
        self.autodesk_post_button = QPushButton("DOOSAN VMC NC ПОКА НЕДОСТУПЕН")
        self.autodesk_post_button.setMinimumHeight(38)
        self.autodesk_post_button.setEnabled(False)
        self.autodesk_post_button.clicked.connect(self.run_autodesk_post)
        post_layout.addWidget(self.autodesk_post_button)
        self.autodesk_post_note = QLabel(
            "Экспериментальный 3-осевой APT-маршрут для Doosan VMC. CPS — внешний JavaScript-код; "
            "запуск возможен только после явного подтверждения. Doosan Mill/Turn не поддерживается."
        )
        self.autodesk_post_note.setObjectName("muted")
        self.autodesk_post_note.setWordWrap(True)
        post_layout.addWidget(self.autodesk_post_note)
        layout.addWidget(post_group)
        self.post_group = post_group

        nc_group = QGroupBox("ВЫПУСК FANUC NC — 3 ОСИ")
        nc_form = QFormLayout(nc_group)
        self.nc_program_number = self.make_spin(1, 9999, 1000, 1, 0)
        self.nc_tool_number = self.make_spin(1, 999, 1, 1, 0)
        self.nc_length_offset = self.make_spin(1, 999, 1, 1, 0)
        nc_form.addRow("Номер программы O:", self.nc_program_number)
        nc_form.addRow("Номер инструмента T:", self.nc_tool_number)
        nc_form.addRow("Корректор длины H:", self.nc_length_offset)
        self.export_nc_button = QPushButton("СФОРМИРОВАТЬ FANUC NC (ПРЕДПРОСМОТР)")
        self.export_nc_button.setMinimumHeight(38)
        self.export_nc_button.clicked.connect(self.export_fanuc_nc)
        nc_form.addRow(self.export_nc_button)
        nc_note = QLabel(
            "Предварительный 3-осевой FANUC экспорт линейных движений G0/G1 для "
            "торцевания, прямоугольного и круглого кармана, прямоугольного и кругового контуров, паза и массива отверстий. "
            "Без G81, компенсации радиуса и проверки конкретного станка; "
            "это не программа, разрешённая к запуску."
        )
        nc_note.setObjectName("muted")
        nc_note.setWordWrap(True)
        nc_form.addRow(nc_note)
        self.nc_note = nc_note
        layout.addWidget(nc_group)
        self.nc_group = nc_group
        self.nc_form = nc_form

        backplot_group = QGroupBox("NC BACKPLOT — ПОВТОРНАЯ ПРОВЕРКА ФАЙЛА")
        backplot_layout = QVBoxLayout(backplot_group)
        self.load_nc_backplot_button = QPushButton("ЗАГРУЗИТЬ NC И ПОСТРОИТЬ BACKPLOT")
        self.load_nc_backplot_button.clicked.connect(self.load_nc_backplot)
        backplot_layout.addWidget(self.load_nc_backplot_button)
        self.clear_nc_backplot_button = QPushButton("ОЧИСТИТЬ BACKPLOT")
        self.clear_nc_backplot_button.clicked.connect(self.clear_nc_backplot)
        backplot_layout.addWidget(self.clear_nc_backplot_button)
        self.nc_backplot_note = QLabel(
            "Ограниченный парсер NC ZENTRIX: фрезерование G0/G1, G81/G83; "
            "токарные G00/G01 с X в диаметрах и Z относительно G54, а также ограниченные двухблочные G75/G76. "
            "G75 показан радиальной огибающей; G76 — радиальным входом и осевой огибающей диаметра впадин. "
            "Шаги и отвод G75, винтовая линия, фаза и реальные проходы G76 не моделируются. "
            "G71–G74 и другие неописанные циклы не поддерживаются. "
            "Корректоры, оснастка, кинематика и столкновения не моделируются."
        )
        self.nc_backplot_note.setObjectName("muted")
        self.nc_backplot_note.setWordWrap(True)
        backplot_layout.addWidget(self.nc_backplot_note)
        layout.addWidget(backplot_group)

        operation_group = QGroupBox("ФРЕЗЕРНЫЕ ОПЕРАЦИИ 2.5D / 3D PREVIEW")
        self.operation_form = QFormLayout(operation_group)
        operation_form = self.operation_form

        self.operation_strategy = QComboBox()
        self.operation_strategy.addItem("Торцевание", "facing")
        self.operation_strategy.addItem("Прямоугольный карман", "pocket")
        self.operation_strategy.addItem("Круговой карман", "circular_pocket")
        self.operation_strategy.addItem("Круговой контур", "circular_contour")
        self.operation_strategy.addItem("Контур прямоугольника", "contour")
        self.operation_strategy.addItem("Прямолинейный паз", "slot")
        self.operation_strategy.addItem("Сверление: прямоугольный массив", "drilling")
        self.operation_strategy.addItem("3D Z-level черновая обработка · preview", "roughing_3d")
        operation_form.addRow("Стратегия:", self.operation_strategy)

        self.operation_capability_note = QLabel()
        self.operation_capability_note.setObjectName("muted")
        self.operation_capability_note.setWordWrap(True)
        operation_form.addRow(self.operation_capability_note)

        self.stepover = self.make_spin(10.0, 80.0, 40.0, 5.0, 1, " %")
        self.total_depth = self.make_spin(0.01, 100000.0, 0.5, 0.25, 3, " мм")
        self.depth_per_pass = self.make_spin(0.01, 100000.0, 0.5, 0.25, 3, " мм")
        self.safe_clearance = self.make_spin(0.1, 100000.0, 5.0, 1.0, 2, " мм")
        self.spindle_rpm = self.make_spin(1, 100000, 1000, 100, 0, " об/мин")
        self.feed_rate = self.make_spin(1.0, 100000.0, 500.0, 50.0, 1, " мм/мин")
        self.roughing_resolution = self.make_spin(0.25, 5.0, 1.0, 0.25, 2, " мм")
        self.roughing_stock_to_leave = self.make_spin(0.0, 100000.0, 0.3, 0.1, 2, " мм")

        operation_form.addRow("Перекрытие:", self.stepover)
        operation_form.addRow("Общая глубина:", self.total_depth)
        operation_form.addRow("Глубина за проход:", self.depth_per_pass)
        operation_form.addRow("Безопасный зазор:", self.safe_clearance)
        operation_form.addRow("Обороты шпинделя:", self.spindle_rpm)
        operation_form.addRow("Рабочая подача:", self.feed_rate)
        operation_form.addRow("Шаг 3D-сетки:", self.roughing_resolution)
        operation_form.addRow("Припуск на чистовую:", self.roughing_stock_to_leave)

        self.feature_center_x = self.make_spin(-100000, 100000, 0, 1, 3, " мм")
        self.feature_center_y = self.make_spin(-100000, 100000, 0, 1, 3, " мм")
        self.pocket_width = self.make_spin(0.1, 100000, 30, 1, 3, " мм")
        self.pocket_height = self.make_spin(0.1, 100000, 20, 1, 3, " мм")
        self.circular_pocket_diameter = self.make_spin(0.1, 100000, 20, 1, 3, " мм")
        self.circular_contour_diameter = self.make_spin(0.1, 100000, 30, 1, 3, " мм")
        self.circular_contour_chord_tolerance = self.make_spin(0.001, 10, 0.05, 0.01, 3, " мм")
        self.circular_contour_mode = QComboBox()
        self.circular_contour_mode.addItem("Внешний круговой профиль", "external")
        self.circular_contour_mode.addItem("Внутренний круговой профиль", "internal")
        self.circular_contour_entry_mode = QComboBox()
        self.circular_contour_entry_mode.addItem("Вертикальный", "vertical")
        self.circular_contour_entry_mode.addItem("Спиральный · 1 оборот/проход ≤3°", "helix")
        self.contour_corner_radius = self.make_spin(0, 100000, 3, 0.5, 3, " мм")
        self.contour_mode = QComboBox()
        self.contour_mode.addItem("Внешний контур", "external")
        self.contour_mode.addItem("Внутренний контур", "internal")
        self.facing_entry_mode = QComboBox()
        self.facing_entry_mode.addItem("Вертикальный", "vertical")
        self.facing_entry_mode.addItem("Рамповый ≤3°", "ramp")
        self.pocket_entry_mode = QComboBox()
        self.pocket_entry_mode.addItem("Вертикальный", "vertical")
        self.pocket_entry_mode.addItem("Рамповый ≤3°", "ramp")
        self.circular_pocket_entry_mode = QComboBox()
        self.circular_pocket_entry_mode.addItem("Вертикальный", "vertical")
        self.circular_pocket_entry_mode.addItem("Спиральный · 1 оборот/проход ≤3°", "helix")
        self.slot_start_x = self.make_spin(-100000, 100000, -5, 1, 3, " мм")
        self.slot_start_y = self.make_spin(-100000, 100000, 0, 1, 3, " мм")
        self.slot_end_x = self.make_spin(-100000, 100000, 5, 1, 3, " мм")
        self.slot_end_y = self.make_spin(-100000, 100000, 0, 1, 3, " мм")
        self.drill_start_x = self.make_spin(-100000, 100000, -5.0, 1, 3, " мм")
        self.drill_start_y = self.make_spin(-100000, 100000, 0.0, 1, 3, " мм")
        self.drill_columns = self.make_spin(1, 50, 2, 1, 0)
        self.drill_rows = self.make_spin(1, 50, 2, 1, 0)
        self.drill_spacing_x = self.make_spin(0, 100000, 20, 1, 3, " мм")
        self.drill_spacing_y = self.make_spin(0, 100000, 20, 1, 3, " мм")
        self.drill_pattern_mode = QComboBox()
        self.drill_pattern_mode.addItem("Прямоугольный массив", "rectangular")
        self.drill_pattern_mode.addItem("По делительной окружности PCD", "circular")
        self.drill_circle_center_x = self.make_spin(-100000, 100000, 0.0, 1, 3, " мм")
        self.drill_circle_center_y = self.make_spin(-100000, 100000, 0.0, 1, 3, " мм")
        self.drill_circle_diameter = self.make_spin(0.1, 100000, 18.0, 1, 3, " мм")
        self.drill_hole_count = self.make_spin(2, 500, 4, 1, 0)
        self.drill_start_angle = self.make_spin(-3600, 3600, 0.0, 15, 2, "°")
        self.drill_peck_mode = QComboBox()
        self.drill_peck_mode.addItem("Прямое сверление", False)
        self.drill_peck_mode.addItem("Peck · полный отвод", True)
        self.drill_peck_mode.setCurrentIndex(1)
        self.drill_peck_depth = self.make_spin(0.01, 100000, 2.0, 0.5, 3, " мм")
        self.drill_point_angle = self.make_spin(60, 179, 118, 1, 0, "°")
        operation_form.addRow("Центр кармана X:", self.feature_center_x)
        operation_form.addRow("Центр кармана Y:", self.feature_center_y)
        operation_form.addRow("Ширина кармана:", self.pocket_width)
        operation_form.addRow("Высота кармана:", self.pocket_height)
        operation_form.addRow("Диаметр круглого кармана:", self.circular_pocket_diameter)
        operation_form.addRow("Диаметр кругового контура:", self.circular_contour_diameter)
        operation_form.addRow("Режим кругового контура:", self.circular_contour_mode)
        operation_form.addRow("Заход кругового контура:", self.circular_contour_entry_mode)
        operation_form.addRow("Допуск хорды окружности:", self.circular_contour_chord_tolerance)
        operation_form.addRow("Заход при торцевании:", self.facing_entry_mode)
        operation_form.addRow("Тип контура:", self.contour_mode)
        operation_form.addRow("Радиус углов контура:", self.contour_corner_radius)
        operation_form.addRow("Заход в прямоугольный карман:", self.pocket_entry_mode)
        operation_form.addRow("Заход в круговой карман:", self.circular_pocket_entry_mode)
        operation_form.addRow("Начало паза X:", self.slot_start_x)
        operation_form.addRow("Начало паза Y:", self.slot_start_y)
        operation_form.addRow("Конец паза X:", self.slot_end_x)
        operation_form.addRow("Конец паза Y:", self.slot_end_y)
        operation_form.addRow("Схема отверстий:", self.drill_pattern_mode)
        operation_form.addRow("Начало массива X:", self.drill_start_x)
        operation_form.addRow("Начало массива Y:", self.drill_start_y)
        operation_form.addRow("Центр PCD X:", self.drill_circle_center_x)
        operation_form.addRow("Центр PCD Y:", self.drill_circle_center_y)
        operation_form.addRow("Делительный диаметр PCD:", self.drill_circle_diameter)
        operation_form.addRow("Количество отверстий:", self.drill_hole_count)
        operation_form.addRow("Начальный угол:", self.drill_start_angle)
        operation_form.addRow("Режим сверления:", self.drill_peck_mode)
        operation_form.addRow("Число отверстий по X:", self.drill_columns)
        operation_form.addRow("Число отверстий по Y:", self.drill_rows)
        operation_form.addRow("Шаг отверстий X:", self.drill_spacing_x)
        operation_form.addRow("Шаг отверстий Y:", self.drill_spacing_y)
        operation_form.addRow("Глубина одного peck:", self.drill_peck_depth)
        operation_form.addRow("Угол вершины сверла:", self.drill_point_angle)

        self.cutting_estimate = QLabel()
        self.cutting_estimate.setObjectName("muted")
        self.cutting_estimate.setWordWrap(True)
        operation_form.addRow("Расчёт режимов:", self.cutting_estimate)
        self.milling_operation_controls = [
            self.operation_strategy, self.stepover, self.total_depth,
            self.depth_per_pass, self.safe_clearance, self.spindle_rpm,
            self.feed_rate, self.feature_center_x, self.feature_center_y,
            self.pocket_width, self.pocket_height,
            self.circular_pocket_diameter, self.circular_contour_diameter,
            self.circular_contour_mode, self.circular_contour_chord_tolerance,
            self.contour_corner_radius,
            self.contour_mode, self.facing_entry_mode, self.pocket_entry_mode, self.circular_pocket_entry_mode, self.slot_start_x, self.slot_start_y,
            self.slot_end_x, self.slot_end_y, self.drill_columns,
            self.drill_rows, self.drill_spacing_x, self.drill_spacing_y,
            self.drill_start_x, self.drill_start_y, self.drill_pattern_mode,
            self.drill_circle_center_x, self.drill_circle_center_y,
            self.drill_circle_diameter, self.drill_hole_count, self.drill_start_angle,
            self.drill_peck_mode,
            self.drill_peck_depth, self.drill_point_angle, self.cutting_estimate,
            self.roughing_resolution, self.roughing_stock_to_leave,
        ]
        layout.addWidget(operation_group)
        self.milling_operation_group = operation_group

        turning_group = QGroupBox("ТОКАРНЫЕ ОПЕРАЦИИ")
        turning_form = QFormLayout(turning_group)
        self.turning_strategy_combo = QComboBox()
        self.turning_strategy_combo.addItem("Наружное продольное точение OD", "turning_od")
        self.turning_strategy_combo.addItem("Торцевание", "turning_facing")
        self.turning_strategy_combo.addItem("Внутреннее растачивание ID", "turning_id")
        self.turning_strategy_combo.addItem("Наружная радиальная канавка", "turning_grooving")
        self.turning_strategy_combo.addItem("Наружная метрическая резьба ISO 60°", "turning_threading")
        self.turning_strategy_combo.addItem("Отрезка · preview only (без NC)", "turning_parting")
        self.turning_face_combo = QComboBox()
        self.turning_face_combo.addItem("Передний торец (Z−)", "front")
        self.turning_face_combo.addItem("Задний торец (Z+)", "back")
        turning_form.addRow("Стратегия:", self.turning_strategy_combo)
        turning_form.addRow("Торец:", self.turning_face_combo)
        self.turning_target_diameter = self.make_spin(0.01, 100000.0, 30.0, 0.5, 3, " мм")
        self.turning_target_diameter_rear = self.make_spin(0.01, 100000.0, 30.0, 0.5, 3, " мм")
        self.turning_radial_step = self.make_spin(0.01, 1000.0, 0.5, 0.1, 3, " мм")
        self.turning_finish_allowance = self.make_spin(0.0, 1000.0, 0.0, 0.1, 3, " мм")
        self.turning_finish_feed = self.make_spin(1.0, 100000.0, 120.0, 20.0, 1, " мм/мин")
        turning_form.addRow("Радиальный припуск на чистовую:", self.turning_finish_allowance)
        turning_form.addRow("Подача чистового прохода:", self.turning_finish_feed)
        self.turning_initial_bore = self.make_spin(0.1, 100000.0, 14.0, 0.5, 3, " мм")
        self.turning_bore_depth = self.make_spin(0.1, 100000.0, 20.0, 1.0, 3, " мм")
        turning_form.addRow("Исходный диаметр отверстия:", self.turning_initial_bore)
        turning_form.addRow("Глубина растачивания:", self.turning_bore_depth)
        self.turning_groove_start = self.make_spin(0.0, 100000.0, 10.0, 1.0, 3, " мм")
        self.turning_groove_width = self.make_spin(0.1, 1000.0, 3.0, 0.5, 3, " мм")
        self.turning_groove_count = self.make_spin(1, 50, 1, 1, 0)
        self.turning_groove_pitch = self.make_spin(0.1, 100000.0, 8.0, 1.0, 3, " мм")
        turning_form.addRow("Отступ первой канавки от переднего торца:", self.turning_groove_start)
        turning_form.addRow("Ширина канавки:", self.turning_groove_width)
        turning_form.addRow("Количество канавок:", self.turning_groove_count)
        turning_form.addRow("Шаг между центрами канавок:", self.turning_groove_pitch)
        self.turning_parting_start = self.make_spin(0.0, 100000.0, 15.0, 1.0, 3, " мм")
        turning_form.addRow("Отступ отрезки от переднего торца:", self.turning_parting_start)
        self.turning_thread_pitch = self.make_spin(0.1, 100.0, 1.5, 0.1, 3, " мм")
        self.turning_thread_length = self.make_spin(0.1, 100000.0, 20.0, 1.0, 3, " мм")
        self.turning_thread_min_depth = self.make_spin(0.001, 10.0, 0.05, 0.01, 3, " мм")
        self.turning_thread_finishing_passes = self.make_spin(0, 9, 2, 1, 0)
        turning_form.addRow("Шаг метрической резьбы P:", self.turning_thread_pitch)
        turning_form.addRow("Длина резьбы:", self.turning_thread_length)
        turning_form.addRow("Минимальная глубина G76 Q:", self.turning_thread_min_depth)
        turning_form.addRow("Чистовые проходы G76:", self.turning_thread_finishing_passes)
        self.turning_g76_input_increment = QComboBox()
        self.turning_g76_input_increment.addItem("Не задан — экспорт G76 заблокирован", None)
        self.turning_g76_input_increment.addItem("0.001 мм (1 мкм)", 0.001)
        self.turning_g76_input_increment.addItem("0.0001 мм (0.1 мкм)", 0.0001)
        self.turning_g76_input_increment.addItem("0.01 мм (10 мкм)", 0.01)
        turning_form.addRow("Шаг ввода P/Q G76 (сверить):", self.turning_g76_input_increment)
        self.turning_g75_input_increment = QComboBox()
        self.turning_g75_input_increment.addItem("Не задан — экспорт G75 заблокирован", None)
        self.turning_g75_input_increment.addItem("0.001 мм (1 мкм)", 0.001)
        self.turning_g75_input_increment.addItem("0.0001 мм (0.1 мкм)", 0.0001)
        self.turning_g75_input_increment.addItem("0.01 мм (10 мкм)", 0.01)
        self.turning_g75_return = self.make_spin(0.001, 10.0, 0.5, 0.1, 3, " мм")
        turning_form.addRow("Шаг ввода X оси CNC (сверить):", self.turning_g75_input_increment)
        turning_form.addRow("Радиальный отвод G75 R(e):", self.turning_g75_return)
        self.turning_feed = self.make_spin(1.0, 100000.0, 200.0, 25.0, 1, " мм/мин")
        self.turning_rpm = self.make_spin(1, 100000, 1000, 100, 0, " об/мин")
        self.turning_offset_number = self.make_spin(1, 99, 1, 1, 0)
        self.turning_clearance = self.make_spin(0.1, 1000.0, 5.0, 1.0, 2, " мм")
        turning_form.addRow("Диаметр на переднем торце X:", self.turning_target_diameter)
        turning_form.addRow("Диаметр на заднем торце X:", self.turning_target_diameter_rear)
        turning_form.addRow("Глубина резания за проход:", self.turning_radial_step)
        turning_form.addRow("Подача:", self.turning_feed)
        turning_form.addRow("Обороты шпинделя:", self.turning_rpm)
        turning_form.addRow("Номер корректора T:", self.turning_offset_number)
        self.turning_form_tool_combo = QComboBox()
        self.refresh_turning_tool_combo("turn_cnmg_right")
        turning_form.addRow("Токарный инструмент:", self.turning_form_tool_combo)
        turning_tool_actions = QHBoxLayout()
        self.add_turning_tool_button = QPushButton("ДОБАВИТЬ")
        self.add_turning_tool_button.clicked.connect(self.add_custom_turning_tool)
        self.edit_turning_tool_button = QPushButton("ИЗМЕНИТЬ")
        self.edit_turning_tool_button.clicked.connect(self.edit_custom_turning_tool)
        self.remove_turning_tool_button = QPushButton("УДАЛИТЬ")
        self.remove_turning_tool_button.clicked.connect(self.remove_custom_turning_tool)
        turning_tool_actions.addWidget(self.add_turning_tool_button)
        turning_tool_actions.addWidget(self.edit_turning_tool_button)
        turning_tool_actions.addWidget(self.remove_turning_tool_button)
        turning_form.addRow("Библиотека:", turning_tool_actions)
        self.turning_tool_details = QLabel()
        self.turning_tool_details.setWordWrap(True)
        self.turning_tool_details.setObjectName("muted")
        turning_form.addRow("Параметры:", self.turning_tool_details)
        turning_form.addRow("Осевой/радиальный зазор:", self.turning_clearance)
        self.turning_capability_note = QLabel(
            "OD поддерживает цилиндрические и конические многопроходные профили между передним и задним торцами, а также отдельный чистовой проход. "
            "Коническая траектория содержит диагональные XZ-ходы и пока доступна только как preview; текущий FANUC turning post их не экспортирует. "
            "Доступны ограниченные ID, торцевание, наружная канавка G75 и геометрический preview отрезки отдельной PARTING-пластиной. "
            "Отрезка остаётся preview-only и не формирует NC. FANUC preview также поддерживает метрическую наружную резьбу G76 с отдельной резьбовой пластиной. "
            "Для G76 задаются шаг, длина и шаг ввода P/Q. Двухстрочный формат является универсальным предположением, "
            "не подтверждённым для конкретной модели ЧПУ; геометрия пластины, патрон и кинематика не моделируются."
        )
        self.turning_capability_note.setObjectName("muted")
        self.turning_capability_note.setWordWrap(True)
        turning_form.addRow(self.turning_capability_note)
        self.turning_controls = [
            self.turning_strategy_combo, self.turning_face_combo,
            self.turning_target_diameter, self.turning_target_diameter_rear, self.turning_radial_step,
            self.turning_finish_allowance, self.turning_finish_feed,
            self.turning_initial_bore, self.turning_bore_depth,
            self.turning_groove_start, self.turning_groove_width,
            self.turning_groove_count, self.turning_groove_pitch,
            self.turning_parting_start,
            self.turning_g75_input_increment, self.turning_g75_return,
            self.turning_thread_pitch, self.turning_thread_length,
            self.turning_thread_min_depth, self.turning_thread_finishing_passes,
            self.turning_g76_input_increment,
            self.turning_feed, self.turning_rpm, self.turning_clearance,
        ]
        self.turning_strategy_combo.currentIndexChanged.connect(
            self.update_turning_strategy_visibility
        )
        layout.addWidget(turning_group)
        self.turning_operation_group = turning_group
        self.update_turning_strategy_visibility()

        self.stock_button = QPushButton("РАССЧИТАТЬ ЗАГОТОВКУ")
        self.stock_button.setMinimumHeight(38)
        self.stock_button.clicked.connect(self.calculate_stock)
        layout.addWidget(self.stock_button)

        self.path_button = QPushButton("РАССЧИТАТЬ ТРАЕКТОРИЮ")
        self.path_button.setObjectName("primaryButton")
        self.path_button.setMinimumHeight(40)
        self.path_button.clicked.connect(self.calculate_toolpath)
        layout.addWidget(self.path_button)

        operations_group = QGroupBox("ИСТОРИЯ ОПЕРАЦИЙ")
        operations_layout = QVBoxLayout(operations_group)
        self.operations_list = QListWidget()
        self.operations_list.setMinimumHeight(110)
        self.operations_list.addItem("01 — Модель и установка")
        self.operations_list.currentRowChanged.connect(self.on_operation_selection_changed)
        operations_layout.addWidget(self.operations_list)
        operation_actions = QHBoxLayout()
        self.load_operation_button = QPushButton("ЗАГРУЗИТЬ")
        self.load_operation_button.clicked.connect(self.load_selected_operation)
        self.update_operation_button = QPushButton("СОХРАНИТЬ ИЗМЕНЕНИЯ")
        self.update_operation_button.clicked.connect(self.update_selected_operation)
        self.delete_operation_button = QPushButton("УДАЛИТЬ")
        self.delete_operation_button.clicked.connect(self.delete_selected_operation)
        self.load_operation_button.setEnabled(False)
        self.update_operation_button.setEnabled(False)
        self.delete_operation_button.setEnabled(False)
        self.load_operation_button.setEnabled(False)
        self.update_operation_button.setEnabled(False)
        self.delete_operation_button.setEnabled(False)
        operation_actions.addWidget(self.load_operation_button)
        operation_actions.addWidget(self.update_operation_button)
        operation_actions.addWidget(self.delete_operation_button)
        operations_layout.addLayout(operation_actions)
        operation_order_actions = QHBoxLayout()
        self.move_operation_up_button = QPushButton("ВЫШЕ")
        self.move_operation_up_button.clicked.connect(
            lambda: self.move_selected_operation(-1)
        )
        self.move_operation_down_button = QPushButton("НИЖЕ")
        self.move_operation_down_button.clicked.connect(
            lambda: self.move_selected_operation(1)
        )
        self.duplicate_operation_button = QPushButton("ДУБЛИРОВАТЬ")
        self.duplicate_operation_button.clicked.connect(
            self.duplicate_selected_operation
        )
        self.move_operation_up_button.setEnabled(False)
        self.move_operation_down_button.setEnabled(False)
        self.duplicate_operation_button.setEnabled(False)
        operation_order_actions.addWidget(self.move_operation_up_button)
        operation_order_actions.addWidget(self.move_operation_down_button)
        operation_order_actions.addWidget(self.duplicate_operation_button)
        operations_layout.addLayout(operation_order_actions)
        layout.addWidget(operations_group)

        self.stock_summary = QLabel(
            "Заготовка не рассчитана. Загрузите модель."
        )
        self.stock_summary.setWordWrap(True)
        self.stock_summary.setObjectName("muted")
        layout.addWidget(self.stock_summary)

        layout.addStretch(1)

        self.machine_type.currentIndexChanged.connect(self.update_cutting_estimate)
        self.turning_form_tool_combo.currentIndexChanged.connect(self.update_turning_tool_details)
        self.machine_type.currentIndexChanged.connect(self.update_machine_capability_ui)
        self.machine_type.currentIndexChanged.connect(
            lambda _index: self.update_post_profiles()
        )
        self.material.currentIndexChanged.connect(self.update_cutting_estimate)
        self.machine_type.currentIndexChanged.connect(self.refresh_project_tree)
        self.material.currentIndexChanged.connect(self.refresh_project_tree)
        self.tool_combo.currentIndexChanged.connect(self.refresh_project_tree)
        self.tool_combo.currentIndexChanged.connect(self.update_tool_description)
        self.tool_combo.currentIndexChanged.connect(self.update_cutting_estimate)
        self.operation_strategy.currentIndexChanged.connect(self.update_strategy_tool)
        self.operation_strategy.currentIndexChanged.connect(
            self.update_operation_parameter_visibility
        )
        self.drill_peck_mode.currentIndexChanged.connect(
            self.update_operation_parameter_visibility
        )
        self.drill_pattern_mode.currentIndexChanged.connect(
            self.update_operation_parameter_visibility
        )
        self.update_operation_parameter_visibility()
        self.material.currentIndexChanged.connect(self.update_tool_description)
        self.wcs_mode.currentIndexChanged.connect(self.update_wcs)
        self.update_tool_description()
        self.update_turning_tool_details()
        self.update_cutting_estimate()
        self.update_post_profiles()
        self.update_machine_capability_ui()
        self._active_operation_mode = self.machine_type.currentData()
        self.machine_type.currentIndexChanged.connect(self.switch_operation_mode)
        return panel

    def switch_operation_mode(self, *_args):
        """Keep milling and turning operation histories isolated when the machine changes."""
        next_mode = self.machine_type.currentData()
        previous_mode = self._active_operation_mode
        if next_mode == previous_mode:
            return

        if previous_mode in self.operation_records_by_mode:
            self.operation_records_by_mode[previous_mode] = list(self.operation_records)

        self._active_operation_mode = next_mode
        self.operation_records = list(
            self.operation_records_by_mode.get(next_mode, [])
        )
        self.operation_count = len(self.operation_records)
        self.selected_operation_id = None

        # Toolpaths and stock are machine-mode-specific. Do not reuse stale
        # geometry after changing between a block and a cylindrical setup.
        self.operation_toolpaths = {}
        self.toolpath_result = None
        self.stock_result = None
        self.wcs_origin = None
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.collision_report = None

        self.refresh_operation_list()
        self.refresh_project_tree()
        self.refresh_scene(reset_camera=False)

        if self.mesh is not None:
            # Rebuild the stock envelope for the newly selected machine mode.
            # calculate_stock() also regenerates every saved operation in this
            # mode and restores the previously selected operation when possible.
            self.calculate_stock()
            self.file_label.setText(
                "Режим станка изменён: "
                + self.machine_type.currentText()
                + ". Заготовка и сохранённая история операций пересчитаны."
            )
        else:
            self.stock_summary.setText(
                "Режим станка изменён. История операций этого режима сохранена. "
                "Загрузите CAD-модель для автоматического пересчёта заготовки и траекторий."
            )
            self.file_label.setText(
                "Активирован режим: "
                + self.machine_type.currentText()
                + ". Операции другого режима скрыты, но сохранены в проекте."
            )

    def on_operation_selection_changed(self, row):
        selected = row >= 2 and row - 2 < len(self.operation_records)
        previous_operation_id = self.selected_operation_id
        next_operation_id = (
            self.operation_records[row - 2]["id"] if selected else None
        )
        if (
            previous_operation_id != next_operation_id
            and self.collision_report is not None
        ):
            self.collision_report = None
            self.collision_summary.setText(
                "Выбрана другая операция. Проверку столкновений выполните повторно."
            )
            self.collision_summary.setStyleSheet("")
            self.collision_summary.setToolTip("")
        self.load_operation_button.setEnabled(selected)
        self.update_operation_button.setEnabled(selected)
        self.delete_operation_button.setEnabled(selected)
        self.selected_operation_id = next_operation_id
        index = row - 2 if selected else None
        self.move_operation_up_button.setEnabled(selected and index > 0)
        self.move_operation_down_button.setEnabled(
            selected and index < len(self.operation_records) - 1
        )
        self.duplicate_operation_button.setEnabled(selected)

    def invalidate_collision_report(self, reason):
        """Clear a report whenever its source geometry or toolpath may have changed."""
        self.collision_report = None
        summary = getattr(self, "collision_summary", None)
        if summary is not None:
            summary.setText(reason)
            summary.setStyleSheet("")
            summary.setToolTip("")
    def move_selected_operation(self, offset):
        index = self.selected_operation_index()
        if index is None:
            return
        operation_id = self.selected_operation_id
        self.operation_records = move_operation_record(
            self.operation_records, operation_id, offset
        )
        self.collision_report = None
        self.collision_summary.setText(
            "Порядок операций изменён. Проверку столкновений выполните повторно."
        )
        self.collision_summary.setStyleSheet("")
        self.refresh_operation_list(selected_id=operation_id)
        self.refresh_stock_simulation_sequence()
        self.refresh_scene(reset_camera=False)
        self.refresh_project_tree()
        self.file_label.setText(
            "Порядок операций изменён. NC будет сформирован в новом порядке."
        )

    def duplicate_selected_operation(self):
        index = self.selected_operation_index()
        if index is None:
            return
        original = self.operation_records[index]
        duplicate = duplicate_operation_record(original)
        self.operation_records.insert(index + 1, duplicate)
        self.operation_count = len(self.operation_records)
        self.selected_operation_id = duplicate["id"]
        self.operation_toolpaths.pop(duplicate["id"], None)
        self.toolpath_result = None
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.collision_report = None
        self.collision_summary.setText(
            "Создана копия операции. Рассчитайте её траекторию и повторите проверку."
        )
        self.collision_summary.setStyleSheet("")
        self.refresh_operation_list(selected_id=duplicate["id"])
        self.refresh_scene(reset_camera=False)
        self.refresh_project_tree()
        self.file_label.setText(
            f"Создана копия «{original['name']}». Измените параметры при необходимости "
            "и рассчитайте траекторию."
        )

    def selected_operation_index(self):
        if self.selected_operation_id is None:
            return None
        for index, record in enumerate(self.operation_records):
            if record["id"] == self.selected_operation_id:
                return index
        return None

    def load_selected_operation(self):
        index = self.selected_operation_index()
        if index is None:
            QMessageBox.information(self, "Операция не выбрана", "Выберите операцию в истории.")
            return
        record = self.operation_records[index]
        self.apply_operation_parameters(record)
        self.file_label.setText(
            "Параметры загружены: " + record["name"] +
            ". Измените значения и нажмите «Сохранить изменения»."
        )

    def update_selected_operation(self):
        index = self.selected_operation_index()
        if index is None:
            QMessageBox.information(self, "Операция не выбрана", "Выберите операцию в истории.")
            return
        old_record = self.operation_records[index]
        try:
            if old_record["operation_type"] in {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}:
                if self.machine_type.currentData() != "lathe":
                    raise ValueError("Для изменения токарной операции выберите токарный станок.")
                turning_combo = getattr(self, "turning_form_tool_combo", None)
                turning_tool_id = (
                    turning_combo.currentData() if turning_combo is not None
                    else old_record.get("tool_id")
                ) or old_record.get("parameters", {}).get("turning_tool_id") or "turn_cnmg_right"
                if turning_tool_id == TURNING_PREVIEW_TOOL_ID:
                    turning_tool_id = "turn_cnmg_right"
                strategy_combo = getattr(self, "turning_strategy_combo", None)
                turning_operation_type = (
                    strategy_combo.currentData() if strategy_combo is not None
                    else old_record["operation_type"]
                ) or old_record["operation_type"]
                if turning_operation_type not in {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}:
                    raise ValueError("Выберите поддерживаемую токарную стратегию.")
                turning_parameters = dict(self.capture_operation_parameters())
                turning_parameters["turning_tool_id"] = turning_tool_id
                updated = make_operation_record(
                    operation_type=turning_operation_type,
                    parameters=turning_parameters,
                    tool_id=turning_tool_id,
                    name=old_record["name"],
                    operation_id=old_record["id"],
                )
            else:
                updated = make_operation_record(
                    operation_type=self.operation_strategy.currentData(),
                    parameters=self.capture_operation_parameters(),
                    tool_id=self.tool_combo.currentData(),
                    name=old_record["name"],
                    operation_id=old_record["id"],
                )
            self.operation_records[index] = updated
            self.operation_toolpaths.pop(updated["id"], None)
            self.selected_operation_id = updated["id"]
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            if hasattr(self, "turning_simulation_error"):
                self.turning_simulation_error = None
            self.collision_report = None
            self.collision_summary.setText(
                "Параметры операции изменены. Проверку столкновений выполните повторно."
            )
            self.collision_summary.setStyleSheet("")

            can_recalculate = (
                getattr(self, "stock_result", None) is not None
                and self.machine_type.currentData() in {"mill", "lathe"}
            )
            if can_recalculate:
                self.recalculate_active_operation_history(
                    preferred_operation_id=updated["id"]
                )
                return

            self.refresh_scene(reset_camera=False)
            self.refresh_operation_list(selected_id=updated["id"])
            self.refresh_project_tree()
            if getattr(self, "stock_result", None) is None:
                status = "Рассчитайте заготовку, чтобы автоматически перестроить траектории."
            else:
                status = "Автоматический пересчёт недоступен для текущего станка."
            self.file_label.setText(
                f"Параметры операции «{updated['name']}» обновлены. {status}"
            )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка операции", str(exc))
    def delete_selected_operation(self):
        index = self.selected_operation_index()
        if index is None:
            QMessageBox.information(self, "Операция не выбрана", "Выберите операцию в истории.")
            return
        record = self.operation_records[index]
        answer = QMessageBox.question(
            self, "Удалить операцию", "Удалить операцию «" + record["name"] + "»?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        del self.operation_records[index]
        self.operation_toolpaths.pop(record["id"], None)
        self.operation_count = len(self.operation_records)
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.collision_report = None
        self.collision_summary.setText(
            "История операций изменена. Проверку столкновений выполните повторно."
        )
        self.collision_summary.setStyleSheet("")

        remaining_index = min(index, len(self.operation_records) - 1)
        preferred_operation_id = (
            self.operation_records[remaining_index]["id"]
            if self.operation_records else None
        )
        self.selected_operation_id = preferred_operation_id
        self.toolpath_result = None

        can_recalculate = (
            self.stock_result is not None
            and self.machine_type.currentData() in {"mill", "lathe"}
        )
        if can_recalculate:
            self.recalculate_active_operation_history(
                preferred_operation_id=preferred_operation_id
            )
            if not self.operation_records:
                self.file_label.setText(
                    f"Операция «{record['name']}» удалена. История операций пуста."
                )
            return

        self.toolpath_result = self.operation_toolpaths.get(preferred_operation_id)
        self.refresh_scene(reset_camera=False)
        self.refresh_operation_list(selected_id=preferred_operation_id)
        self.refresh_project_tree()
        if not self.operation_records:
            detail = "История операций пуста."
        elif self.stock_result is None:
            detail = "Рассчитайте заготовку, чтобы перестроить оставшиеся траектории."
        else:
            detail = "Автоматический пересчёт недоступен для текущего типа станка."
        self.file_label.setText(
            f"Операция «{record['name']}» удалена. {detail}"
        )

    def refresh_operation_list(self, selected_id=None):
        self.operations_list.blockSignals(True)
        self.operations_list.clear()
        self.operations_list.addItem("01 — Модель и установка")
        self.operations_list.addItem("02 — Заготовка и G54")
        selected_row = 0
        for index, record in enumerate(self.operation_records, start=1):
            self.operations_list.addItem(str(index + 2).zfill(2) + " — " + record["name"])
            if record["id"] == selected_id:
                selected_row = index + 1
        self.operations_list.blockSignals(False)
        self.operations_list.setCurrentRow(selected_row)
        self.on_operation_selection_changed(selected_row)
        if hasattr(self, "export_nc_button"):
            MainWindow.update_nc_export_availability(self)
        if hasattr(self, "autodesk_post_button"):
            MainWindow.update_autodesk_post_availability(self)
    @staticmethod
    def make_spin(minimum, maximum, value, step, decimals, suffix=""):
        spin = QDoubleSpinBox()
        spin.setRange(float(minimum), float(maximum))
        spin.setDecimals(decimals)
        spin.setSingleStep(float(step))
        spin.setValue(float(value))
        spin.setSuffix(suffix)
        return spin

    def current_machine(self):
        return MACHINE_LIBRARY[self.machine_type.currentData()]

    def available_tools(self):
        return {**TOOL_LIBRARY, **self.custom_tools}

    def current_tool(self):
        return self.available_tools()[self.tool_combo.currentData()]

    def available_turning_tools(self):
        return {**TURNING_TOOL_LIBRARY, **self.custom_turning_tools}

    def refresh_turning_tool_combo(self, selected_id=None):
        combo = getattr(self, "turning_form_tool_combo", None)
        if combo is None:
            return
        previous = selected_id or combo.currentData() or "turn_cnmg_right"
        combo.blockSignals(True)
        combo.clear()
        for tool_id, tool in self.available_turning_tools().items():
            combo.addItem(tool.name, tool_id)
        index = combo.findData(previous)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)
        self.update_turning_tool_details()

    def update_turning_strategy_visibility(self, *_args):
        strategy = self.turning_strategy_combo.currentData()
        is_facing = strategy == "turning_facing"
        is_id = strategy == "turning_id"
        is_grooving = strategy == "turning_grooving"
        is_threading = strategy == "turning_threading"
        is_parting = strategy == "turning_parting"
        is_od = strategy == "turning_od"
        if is_id:
            selected_tool_id = self.turning_form_tool_combo.currentData()
            if selected_tool_id in {"turn_cnmg_right", "turn_dnmg_right", "turn_ccmt_boring_right"}:
                boring_index = self.turning_form_tool_combo.findData("turn_ccmt_boring_right")
                if boring_index >= 0:
                    self.turning_form_tool_combo.setCurrentIndex(boring_index)
            selected_tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
            if selected_tool is not None and self.turning_initial_bore.value() <= max(
                selected_tool.holder_width_mm, selected_tool.holder_height_mm
            ):
                self.turning_initial_bore.setValue(max(
                    selected_tool.holder_width_mm, selected_tool.holder_height_mm
                ) + 2.0)
            maximum_bore_diameter = None
            stock = getattr(self, "stock_result", None)
            if stock is not None and getattr(stock, "kind", None) == "cylinder":
                stock_radius = float(stock.dimensions[0]) / 2.0
                maximum_bore_diameter = max(
                    0.01,
                    2.0 * (stock_radius - float(stock.allowance) - 1.0),
                )
            minimum_target = self.turning_initial_bore.value() + 2.0
            if (
                self.turning_target_diameter.value() <= self.turning_initial_bore.value()
                or (
                    maximum_bore_diameter is not None
                    and self.turning_target_diameter.value() > maximum_bore_diameter
                )
            ):
                self.turning_target_diameter.setValue(
                    min(minimum_target, maximum_bore_diameter)
                    if maximum_bore_diameter is not None else minimum_target
                )
            if (
                self.turning_target_diameter_rear.value() <= self.turning_initial_bore.value()
                or (
                    maximum_bore_diameter is not None
                    and self.turning_target_diameter_rear.value() > maximum_bore_diameter
                )
            ):
                self.turning_target_diameter_rear.setValue(self.turning_target_diameter.value())
        elif is_threading:
            current_tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
            if current_tool is None or current_tool.insert_shape != "THREADING":
                thread_tool_id = next(
                    (tool_id for tool_id, tool in self.available_turning_tools().items()
                     if tool.insert_shape == "THREADING"),
                    None,
                )
                if thread_tool_id is not None:
                    thread_index = self.turning_form_tool_combo.findData(thread_tool_id)
                    if thread_index >= 0:
                        self.turning_form_tool_combo.setCurrentIndex(thread_index)
        elif is_grooving:
            current_tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
            if current_tool is None or current_tool.insert_shape != "GROOVING":
                grooving_tool_id = next(
                    (tool_id for tool_id, tool in self.available_turning_tools().items()
                     if tool.insert_shape == "GROOVING"),
                    None,
                )
                if grooving_tool_id is not None:
                    grooving_index = self.turning_form_tool_combo.findData(grooving_tool_id)
                    if grooving_index >= 0:
                        self.turning_form_tool_combo.setCurrentIndex(grooving_index)
        elif is_parting:
            current_tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
            if current_tool is None or current_tool.insert_shape != "PARTING":
                parting_tool_id = next(
                    (tool_id for tool_id, tool in self.available_turning_tools().items()
                     if tool.insert_shape == "PARTING"),
                    None,
                )
                if parting_tool_id is not None:
                    parting_index = self.turning_form_tool_combo.findData(parting_tool_id)
                    if parting_index >= 0:
                        self.turning_form_tool_combo.setCurrentIndex(parting_index)
        else:
            current_tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
            if current_tool is not None and current_tool.insert_shape in {"THREADING", "GROOVING", "PARTING"}:
                fallback_index = self.turning_form_tool_combo.findData("turn_cnmg_right")
                if fallback_index >= 0:
                    self.turning_form_tool_combo.setCurrentIndex(fallback_index)
            elif self.turning_form_tool_combo.currentData() == "turn_ccmt_boring_right":
                od_index = self.turning_form_tool_combo.findData("turn_cnmg_right")
                if od_index >= 0:
                    self.turning_form_tool_combo.setCurrentIndex(od_index)
        self.turning_target_diameter.setVisible(not is_facing and not is_parting)
        self.turning_target_diameter_rear.setVisible(is_od or is_id)
        rear_diameter_label = self.turning_operation_group.layout().labelForField(self.turning_target_diameter_rear)
        if rear_diameter_label is not None:
            rear_diameter_label.setVisible(is_od or is_id)
            rear_diameter_label.setText(
                "Диаметр отверстия в конце глубины X:" if is_id
                else "Диаметр на заднем торце X:"
            )
        target_label = self.turning_operation_group.layout().labelForField(self.turning_target_diameter)
        if target_label is not None:
            target_label.setVisible(not is_facing and not is_parting)
        self.turning_radial_step.setVisible(not is_facing)
        radial_label = self.turning_operation_group.layout().labelForField(self.turning_radial_step)
        if radial_label is not None:
            radial_label.setVisible(not is_facing)
        for widget in (
            getattr(self, "turning_finish_allowance", None),
            getattr(self, "turning_finish_feed", None),
        ):
            if widget is None:
                continue
            widget.setVisible(is_od or is_id)
            label = self.turning_operation_group.layout().labelForField(widget)
            if label is not None:
                label.setVisible(is_od or is_id)
                label.setText(
                    "Радиальный припуск на чистовую расточку:"
                    if is_id and widget is getattr(self, "turning_finish_allowance", None)
                    else "Подача чистовой расточки:"
                    if is_id and widget is getattr(self, "turning_finish_feed", None)
                    else "Радиальный припуск на чистовую:"
                    if widget is getattr(self, "turning_finish_allowance", None)
                    else "Подача чистового прохода:"
                )
        for widget in (self.turning_initial_bore, self.turning_bore_depth):
            widget.setVisible(is_id)
            label = self.turning_operation_group.layout().labelForField(widget)
            if label is not None:
                label.setVisible(is_id)
        self.turning_face_combo.setVisible(is_facing)
        face_label = self.turning_operation_group.layout().labelForField(self.turning_face_combo)
        if face_label is not None:
            face_label.setVisible(is_facing)
        for attribute in (
            "turning_groove_start", "turning_groove_width",
            "turning_groove_count", "turning_groove_pitch",
            "turning_g75_input_increment", "turning_g75_return",
        ):
            widget = getattr(self, attribute, None)
            if widget is None:
                continue
            widget.setVisible(is_grooving)
            label = self.turning_operation_group.layout().labelForField(widget)
            if label is not None:
                label.setVisible(is_grooving)
        for attribute in ("turning_parting_start",):
            widget = getattr(self, attribute, None)
            if widget is not None:
                widget.setVisible(is_parting)
                label = self.turning_operation_group.layout().labelForField(widget)
                if label is not None:
                    label.setVisible(is_parting)
        for attribute in (
            "turning_thread_pitch", "turning_thread_length",
            "turning_thread_min_depth", "turning_thread_finishing_passes",
            "turning_g76_input_increment",
        ):
            widget = getattr(self, attribute, None)
            if widget is not None:
                widget.setVisible(is_threading)
                label = self.turning_operation_group.layout().labelForField(widget)
                if label is not None:
                    label.setVisible(is_threading)
        target_label = self.turning_operation_group.layout().labelForField(self.turning_target_diameter)
        if target_label is not None:
            target_label.setText(
                "Диаметр дна канавки X:" if is_grooving else
                "Номинальный диаметр резьбы X:" if is_threading else
                "Диаметр отверстия на входе X:" if is_id else
                "Диаметр на переднем торце X:" if is_od else
                "Чистовой диаметр X:"
            )

    def update_turning_tool_details(self, *_args):
        if not hasattr(self, "turning_tool_details"):
            return
        tool = self.available_turning_tools().get(self.turning_form_tool_combo.currentData())
        if tool is None:
            self.turning_tool_details.setText("Токарный инструмент не выбран.")
            return
        self.turning_tool_details.setText(
            f"{tool.insert_code} · {tool.insert_shape} · {tool.hand}\n"
            f"R вершины {tool.nose_radius_mm:g} мм · державка {tool.holder_model or 'не указана'} "
            f"{tool.holder_width_mm:g}×{tool.holder_height_mm:g}×{tool.holder_length_mm:g} мм\n"
            f"Ориентация {tool.orientation_code} · предел {tool.max_rpm} об/мин / "
            f"{tool.max_feed_mm_min:g} мм/мин\nR-компенсация и столкновения державки не рассчитываются."
        )

    def export_tool_library(self):
        """Export user-created milling and turning tools to one portable .ztlib file."""
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Экспорт библиотеки инструментов",
            str(Path.home() / "zentrix_tools.ztlib"),
            "ZENTRIX Tool Library (*.ztlib)",
        )
        if not filename:
            return
        destination = Path(filename)
        if destination.suffix.lower() != ".ztlib":
            destination = destination.with_suffix(".ztlib")
        try:
            output = write_tool_library(
                destination,
                self.custom_tools.values(),
                self.custom_turning_tools.values(),
            )
            self.file_label.setText(
                f"Библиотека инструментов экспортирована: {output.name}"
            )
            QMessageBox.information(
                self,
                "Библиотека инструментов",
                f"Экспортировано фрез: {len(self.custom_tools)}; "
                f"токарных инструментов: {len(self.custom_turning_tools)}.",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Экспорт библиотеки инструментов", str(exc))

    def import_tool_library(self):
        """Validate an entire .ztlib file before adding any custom tool to this project."""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Импорт библиотеки инструментов",
            str(Path.home()),
            "ZENTRIX Tool Library (*.ztlib)",
        )
        if not filename:
            return
        try:
            milling_additions, turning_additions = read_tool_library(
                filename,
                existing_milling_tools=self.available_tools(),
                existing_turning_tools=self.available_turning_tools(),
            )
            if not milling_additions and not turning_additions:
                QMessageBox.information(
                    self,
                    "Библиотека инструментов",
                    "Файл корректен, но не содержит новых пользовательских инструментов.",
                )
                return
            selected_milling_id = self.tool_combo.currentData()
            selected_turning_id = self.turning_form_tool_combo.currentData()
            # Mutate only after the complete file has passed schema, geometry,
            # ID and case-insensitive name validation for both tool families.
            self.custom_tools.update(milling_additions)
            self.custom_turning_tools.update(turning_additions)
            self.refresh_tool_combo(selected_milling_id)
            self.refresh_turning_tool_combo(selected_turning_id)
            self.refresh_project_tree()
            self.file_label.setText(
                f"Импортирована библиотека: фрез {len(milling_additions)}, "
                f"токарных инструментов {len(turning_additions)}."
            )
            QMessageBox.information(
                self,
                "Библиотека инструментов",
                f"Добавлено фрез: {len(milling_additions)}; "
                f"токарных инструментов: {len(turning_additions)}. "
                "Сохраните CAM-проект, чтобы закрепить импортированные записи.",
            )
        except Exception as exc:
            QMessageBox.warning(self, "Импорт библиотеки инструментов", str(exc))

    def prompt_custom_turning_tool(self, existing=None):
        from zentrix_cam.turning_tools import turning_tool_to_record
        dialog = TurningToolDialog(
            self, existing=turning_tool_to_record(existing) if existing else None,
            existing_tools=self.custom_turning_tools,
        )
        return dialog.result_tool if dialog.exec() else None

    def add_custom_turning_tool(self):
        try:
            tool = self.prompt_custom_turning_tool()
            if tool is None:
                return
            self.custom_turning_tools[tool.tool_id] = tool
            self.refresh_turning_tool_combo(tool.tool_id)
            self.file_label.setText(f"Добавлен токарный инструмент: {tool.name}")
        except Exception as exc:
            QMessageBox.warning(self, "Токарный инструмент", str(exc))

    def edit_custom_turning_tool(self):
        tool_id = self.turning_form_tool_combo.currentData()
        tool = self.custom_turning_tools.get(tool_id)
        if tool is None:
            QMessageBox.information(self, "Токарный инструмент", "Встроенные записи нельзя изменять. Создайте пользовательскую копию.")
            return
        try:
            updated = self.prompt_custom_turning_tool(tool)
            if updated is None:
                return
            self.custom_turning_tools[tool_id] = updated
            self.refresh_turning_tool_combo(tool_id)
            self.invalidate_turning_tool_operations(tool_id)
        except Exception as exc:
            QMessageBox.warning(self, "Токарный инструмент", str(exc))

    def remove_custom_turning_tool(self):
        tool_id = self.turning_form_tool_combo.currentData()
        tool = self.custom_turning_tools.get(tool_id)
        if tool is None:
            QMessageBox.information(self, "Токарный инструмент", "Удалять можно только пользовательские записи.")
            return
        used = [record.get("name", "OD") for record in self.operation_records if record.get("tool_id") == tool_id]
        if used:
            QMessageBox.warning(self, "Инструмент используется", "Сначала удалите или переназначьте операции: " + ", ".join(used))
            return
        del self.custom_turning_tools[tool_id]
        self.refresh_turning_tool_combo("turn_cnmg_right")

    def invalidate_turning_tool_operations(self, tool_id):
        affected = [record for record in self.operation_records if record.get("tool_id") == tool_id]
        for record in affected:
            self.operation_toolpaths.pop(record["id"], None)
        if affected:
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            MainWindow.invalidate_collision_report(self, 
                "Геометрия токарного инструмента изменена. Проверку столкновений выполните повторно."
            )
            self.refresh_scene(reset_camera=False)
            self.refresh_operation_list(selected_id=self.selected_operation_id)
            self.file_label.setText("Геометрия токарного инструмента изменена. Пересчитайте OD-траекторию.")

    def refresh_tool_combo(self, selected_id=None):
        previous = selected_id or self.tool_combo.currentData()
        self.tool_combo.blockSignals(True)
        self.tool_combo.clear()
        for tool_id, tool in self.available_tools().items():
            self.tool_combo.addItem(tool.name, tool_id)
        index = self.tool_combo.findData(previous)
        self.tool_combo.setCurrentIndex(index if index >= 0 else 0)
        self.tool_combo.blockSignals(False)
        self.update_tool_description()
        self.update_cutting_estimate()
        self.refresh_project_tree()

    def prompt_custom_tool(self, existing=None):
        existing = dict(existing or {})
        dialog = CustomToolDialog(
            self,
            existing=existing,
            material=self.current_material(),
            machine=self.current_machine(),
            tool_id=existing.get("tool_id") or f"custom_{uuid.uuid4().hex}",
        )
        if not dialog.exec():
            return None
        return dialog.result_tool

    def add_custom_tool(self):
        try:
            tool = self.prompt_custom_tool()
            if tool is None:
                return
            validate_custom_tool_name(tool, self.available_tools())
            self.custom_tools[tool.tool_id] = tool
            self.refresh_tool_combo(tool.tool_id)
            self.file_label.setText(f"Добавлен пользовательский инструмент: {tool.name}")
        except Exception as exc:
            QMessageBox.warning(self, "Некорректный инструмент", str(exc))

    def edit_custom_tool(self):
        tool_id = self.tool_combo.currentData()
        if tool_id not in self.custom_tools:
            QMessageBox.information(self, "Библиотека инструментов", "Изменять можно только пользовательские инструменты.")
            return
        try:
            updated = self.prompt_custom_tool(tool_to_record(self.custom_tools[tool_id]))
            if updated is None:
                return
            validate_custom_tool_name(
                updated, self.available_tools(), exclude_tool_id=tool_id
            )
            self.custom_tools[tool_id] = updated
            self.refresh_tool_combo(tool_id)
            self.invalidate_tool_operations(tool_id)
        except Exception as exc:
            QMessageBox.warning(self, "Некорректный инструмент", str(exc))

    def remove_custom_tool(self):
        tool_id = self.tool_combo.currentData()
        tool = self.custom_tools.get(tool_id)
        if tool is None:
            QMessageBox.information(self, "Библиотека инструментов", "Удалять можно только пользовательские инструменты.")
            return
        used = [record["name"] for record in self.operation_records if record.get("tool_id") == tool_id]
        if used:
            QMessageBox.warning(
                self, "Инструмент используется",
                "Нельзя удалить инструмент, пока он назначен операциям:\n" + "\n".join(used)
            )
            return
        self.custom_tools.pop(tool_id)
        self.refresh_tool_combo("em10")
        self.file_label.setText(f"Удалён пользовательский инструмент: {tool.name}")

    def invalidate_tool_operations(self, tool_id):
        affected = [record["id"] for record in self.operation_records if record.get("tool_id") == tool_id]
        for operation_id in affected:
            self.operation_toolpaths.pop(operation_id, None)
        if affected:
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            self.collision_report = None
            self.refresh_operation_list()
            self.refresh_scene(reset_camera=False)
            self.file_label.setText(
                "Параметры инструмента изменены. Пересчитайте связанные операции и повторите проверку столкновений."
            )

    def refresh_fixture_list(self):
        self.fixture_list.clear()
        for fixture in self.fixture_boxes:
            bounds_text = ", ".join(f"{value:g}" for value in fixture.bounds)
            self.fixture_list.addItem(f"{fixture.name} · {bounds_text} мм")
        self.refresh_project_tree()

    def refresh_mesh_obstacle_list(self):
        if not hasattr(self, "mesh_obstacle_list"):
            return
        self.mesh_obstacle_list.clear()
        for obstacle in self.mesh_obstacles:
            self.mesh_obstacle_list.addItem(obstacle.name)
        self.refresh_project_tree()

    def add_mesh_obstacle(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Импортировать 3D-препятствие / зажим",
            str(Path.home()),
            "CAD и сетки (*.step *.stp *.iges *.igs *.stl *.ipt *.iam);;Все файлы (*.*)",
        )
        if not filename:
            return
        source_units = "mm"
        if Path(filename).suffix.casefold() == ".stl":
            units, accepted = QInputDialog.getItem(
                self,
                "Единицы STL-препятствия",
                "STL не содержит единиц. Выберите единицы координат:",
                ["Миллиметры (мм)", "Дюймы (inch)"],
                0,
                False,
            )
            if not accepted:
                return
            source_units = "inch" if units.startswith("Дюймы") else "mm"
        try:
            geometry = load_cad(filename, **self.freecad_ipt_import_options())
            scale = cad_scale_to_mm(filename, source_units)
            obstacle_id = f"mesh-obstacle-{len(self.mesh_obstacles) + 1:02d}"
            while any(item.obstacle_id == obstacle_id for item in self.mesh_obstacles):
                obstacle_id = f"mesh-obstacle-{int(obstacle_id.split('-')[-1]) + 1:02d}"
            obstacle = make_mesh_obstacle(
                obstacle_id, Path(filename).stem, geometry, scale_to_mm=scale
            )
            self.mesh_obstacles.append(obstacle)
            self._mesh_obstacle_sources[obstacle_id] = {
                "path": str(Path(filename).expanduser().resolve()),
                "scale_to_mm": scale,
            }
            self.refresh_mesh_obstacle_list()
            self.refresh_scene(reset_camera=False)
            self.file_label.setText(f"3D-препятствие импортировано: {Path(filename).name}")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка импорта 3D-препятствия", str(exc))

    def remove_mesh_obstacle(self):
        row = self.mesh_obstacle_list.currentRow()
        if row < 0:
            return
        obstacle = self.mesh_obstacles.pop(row)
        self._mesh_obstacle_sources.pop(obstacle.obstacle_id, None)
        self.collision_report = None
        self.collision_summary.setText("Состав 3D-препятствий изменён. Выполните проверку заново.")
        self.collision_summary.setStyleSheet("")
        self.refresh_mesh_obstacle_list()
        self.refresh_scene(reset_camera=False)

    def run_mesh_collision_check(self):
        selected_record = next(
            (
                item for item in self.operation_records
                if item["id"] == self.selected_operation_id
            ),
            None,
        )
        if selected_record and selected_record.get("operation_type") in {
            "turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"
        }:
            QMessageBox.information(
                self,
                "Токарная 3D-проверка недоступна",
                "Текущая 3D-проверка использует геометрию фрезерного инструмента. "
                "Для токарной операции она отключена, чтобы не выдавать "
                "неверный результат. Доступна консервативная проверка "
                "огибающей токарного инструмента по прямоугольным зажимам.",
            )
            return
        if self.toolpath_result is None:
            QMessageBox.information(self, "Нет траектории", "Сначала рассчитайте активную траекторию.")
            return
        if not self.mesh_obstacles:
            QMessageBox.information(self, "Нет 3D-препятствий", "Импортируйте STEP, IGES, STL или IPT зажим.")
            return
        self.check_mesh_collisions_button.setEnabled(False)
        self.file_label.setText("Проверка столкновений по 3D-сеткам VTK...")
        QApplication.processEvents()
        try:
            report = check_mesh_collisions(
                self.toolpath_result,
                self.current_tool(),
                self.mesh_obstacles,
                holder_diameter_mm=self.holder_diameter.value(),
                holder_length_mm=self.holder_length.value(),
                max_sample_step_mm=0.5,
                clearance_mm=self.collision_clearance.value(),
            )
            self.collision_report = report
            visible_warnings = (
                "\n\nОГРАНИЧЕНИЯ УПРОЩЁННОЙ ПРОВЕРКИ:\n"
                + "\n".join(f"— {warning}" for warning in report.warnings)
            )
            if report.issues:
                lines = [
                    f"Движение {issue.move_index}: {issue.component} — {issue.fixture_name}"
                    for issue in report.issues[:8]
                ]
                extra = f"\n… и ещё {len(report.issues) - 8}" if len(report.issues) > 8 else ""
                self.collision_summary.setText(
                    f"3D-ПРОВЕРКА: ВОЗМОЖНЫЕ СТОЛКНОВЕНИЯ — {len(report.issues)}\n"
                    + "\n".join(lines) + extra
                    + visible_warnings
                )
                self.collision_summary.setStyleSheet("color: #ff8c78; font-weight: 700;")
            else:
                self.collision_summary.setText(
                    f"На проверенных положениях пересечений не найдено. Проверено движений: {report.checked_moves}."
                    + visible_warnings
                )
                # A clear simplified check is not machine-safety approval.
                # Keep the status neutral rather than showing an unconditional green success state.
                self.collision_summary.setStyleSheet("")
            self.collision_summary.setToolTip("\n".join(report.warnings))
            self.file_label.setText("3D-проверка завершена. Изучите предупреждения и ограничения.")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка 3D-проверки", str(exc))
        finally:
            self.check_mesh_collisions_button.setEnabled(True)

    def add_fixture_box(self):
        name, accepted = QInputDialog.getText(
            self, "Новый зажим", "Название зажима:"
        )
        if not accepted:
            return
        name = name.strip()
        if not name:
            QMessageBox.warning(self, "Зажим", "Укажите название зажима.")
            return
        bounds_text, accepted = QInputDialog.getText(
            self,
            "Габариты зажима",
            "Введите через запятую: Xmin, Xmax, Ymin, Ymax, Zmin, Zmax (мм)",
            text="-20, -10, -20, 20, 0, 15",
        )
        if not accepted:
            return
        try:
            values = tuple(float(part.strip()) for part in bounds_text.split(","))
            if len(values) != 6:
                raise ValueError("Нужно ввести ровно шесть чисел.")
            fixture_id = f"fixture-{len(self.fixture_boxes) + 1:02d}"
            while any(item.fixture_id == fixture_id for item in self.fixture_boxes):
                fixture_id = f"fixture-{int(fixture_id.split('-')[-1]) + 1:02d}"
            fixture = FixtureBox(fixture_id, name, values)
            fixture.validate()
            self.fixture_boxes.append(fixture)
            self.collision_report = None
            self.collision_summary.setText("Состав зажимов изменён. Запустите проверку заново.")
            self.refresh_fixture_list()
            self.refresh_scene(reset_camera=False)
        except (TypeError, ValueError) as exc:
            QMessageBox.warning(self, "Некорректные габариты", str(exc))

    def remove_fixture_box(self):
        row = self.fixture_list.currentRow()
        if row < 0:
            return
        del self.fixture_boxes[row]
        self.collision_report = None
        self.collision_summary.setText("Состав зажимов изменён. Запустите проверку заново.")
        self.refresh_fixture_list()
        self.refresh_scene(reset_camera=False)

    def run_collision_check(self):
        if self.stock_result is None or self.toolpath_result is None:
            QMessageBox.information(
                self, "Нет траектории",
                "Сначала рассчитайте заготовку и активную траекторию."
            )
            return
        try:
            selected_record = next(
                (
                    item for item in self.operation_records
                    if item["id"] == self.selected_operation_id
                ),
                None,
            )
            if selected_record and selected_record.get("operation_type") in {
                "turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"
            }:
                turning_tool = self.available_turning_tools().get(
                    selected_record.get("tool_id")
                )
                if turning_tool is None:
                    raise ValueError(
                        "Токарный инструмент выбранной операции отсутствует в библиотеке."
                    )
                report = check_turning_fixture_collisions(
                    self.toolpath_result,
                    turning_tool,
                    self.fixture_boxes,
                    clearance_mm=self.collision_clearance.value(),
                )
            else:
                report = check_fixture_collisions(
                    self.toolpath_result,
                    self.current_tool(),
                    self.stock_result,
                    self.fixture_boxes,
                    holder_diameter_mm=self.holder_diameter.value(),
                    holder_length_mm=self.holder_length.value(),
                    clearance_mm=self.collision_clearance.value(),
                )
            self.collision_report = report
            visible_warnings = (
                "\n\nОГРАНИЧЕНИЯ УПРОЩЁННОЙ ПРОВЕРКИ:\n"
                + "\n".join(f"— {warning}" for warning in report.warnings)
            )
            if report.issues:
                issue_lines = [
                    f"Движение {issue.move_index}: {issue.component} — {issue.fixture_name}"
                    for issue in report.issues[:8]
                ]
                extra = (
                    f"\n… и ещё {len(report.issues) - 8}"
                    if len(report.issues) > 8 else ""
                )
                self.collision_summary.setText(
                    f"3D-ПРОВЕРКА: ВОЗМОЖНЫЕ СТОЛКНОВЕНИЯ — {len(report.issues)}\n"
                    + "\n".join(issue_lines) + extra
                    + visible_warnings
                )
                self.collision_summary.setStyleSheet("color: #ff8c78; font-weight: 700;")
            else:
                self.collision_summary.setText(
                    f"На проверенных положениях пересечений не найдено. "
                    f"Проверено движений: {report.checked_moves}."
                    + visible_warnings
                )
                self.collision_summary.setStyleSheet("")
            self.collision_summary.setToolTip("\n".join(report.warnings))
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка проверки столкновений", str(exc))

    def current_material(self):
        return MATERIAL_LIBRARY[self.material.currentData()]

    def update_post_profiles(self, preferred_profile_id=None):
        profiles = profiles_for_machine(self.machine_type.currentData())
        previous_id = (
            preferred_profile_id
            if preferred_profile_id is not None
            else self.post_profile_combo.currentData()
        )

        self.post_profile_combo.blockSignals(True)
        self.post_profile_combo.clear()
        if profiles:
            self.post_profile_combo.addItem(
                "— Выберите профиль станка / ЧПУ —",
                None,
            )
            for profile in profiles:
                self.post_profile_combo.addItem(
                    profile.display_name,
                    profile.profile_id,
                )
            selected_index = self.post_profile_combo.findData(previous_id)
            self.post_profile_combo.setCurrentIndex(
                selected_index if selected_index >= 0 else 0
            )
            self.post_profile_combo.setEnabled(True)
        else:
            self.post_profile_combo.addItem(
                "Профиль для этого типа станка пока не добавлен",
                None,
            )
            self.post_profile_combo.setCurrentIndex(0)
            self.post_profile_combo.setEnabled(False)
        self.post_profile_combo.blockSignals(False)
        self.update_post_profile_details()

    def update_nc_export_availability(self):
        """Enable only the native NC preview that is actually wired for this machine/profile."""
        machine_type = self.machine_type.currentData()
        profile_combo = getattr(self, "post_profile_combo", None)
        profile_id = profile_combo.currentData() if profile_combo is not None else None
        supported_profiles = {
            "mill": "fanuc_milling",
            "lathe": "fanuc_turning",
        }
        assembly_preview = MainWindow.is_assembly_preview_active(self)
        preview_only_3d = any(
            record.get("operation_type") == "roughing_3d"
            for record in getattr(self, "operation_records", [])
            if isinstance(record, dict)
        )
        enabled = (
            not assembly_preview
            and not preview_only_3d
            and supported_profiles.get(machine_type) == profile_id
        )
        self.export_nc_button.setEnabled(enabled)
        if assembly_preview:
            self.export_nc_button.setText("NC-ЭКСПОРТ ДЛЯ IAM-СБОРКИ ЗАБЛОКИРОВАН")
            tooltip = (
                "IAM импортируется как объединённая сетка для просмотра. "
                "Выберите отдельную деталь для CAM и NC."
            )
        elif preview_only_3d:
            self.export_nc_button.setText("3D Z-LEVEL: NC-ЭКСПОРТ ЗАБЛОКИРОВАН")
            tooltip = (
                "В списке операций есть 3D Z-level preview по дискретной верхней огибающей. "
                "Эта стратегия не поддерживается текущими NC-постпроцессорами."
            )
        elif enabled and machine_type == "lathe":
            self.export_nc_button.setText("СФОРМИРОВАТЬ FANUC TURNING NC (PREVIEW)")
            tooltip = (
                "Ограниченный общий FANUC turning preview. Это не официальный "
                "Doosan post и не проверено на конкретном станке."
            )
        elif enabled:
            self.export_nc_button.setText("СФОРМИРОВАТЬ FANUC MILLING NC (ПРЕДПРОСМОТР)")
            tooltip = (
                "Ограниченный общий 3-осевой FANUC preview. Это не официальный "
                "Doosan post и не проверено на конкретном станке."
            )
        else:
            self.export_nc_button.setText("NC-ЭКСПОРТ ДЛЯ ПРОФИЛЯ НЕДОСТУПЕН")
            tooltip = (
                "Для выбранного профиля генератор NC ещё не реализован. "
                "Профили Doosan VMC и Doosan Mill/Turn пока являются только "
                "каталожными метаданными; локальный CPS не выполняется."
            )
        set_tooltip = getattr(self.export_nc_button, "setToolTip", None)
        if callable(set_tooltip):
            set_tooltip(tooltip)

    def update_post_profile_details(self, *_args):
        MainWindow.update_nc_export_availability(self)
        MainWindow.update_autodesk_post_availability(self)
        profile = find_post_profile(self.post_profile_combo.currentData())
        if profile is None:
            self.controller_label.setText("Не выбран")
            self.post_profile_details.setText(
                "Профиль не выбран. Укажите точную модель станка и семейство ЧПУ. "
                "Выбор только по названию контроллера не подтверждает совместимость."
            )
            return

        self.controller_label.setText(profile.controller)
        post_version = (
            str(profile.post_version)
            if profile.post_version is not None
            else "не указана"
        )
        engine_version = (
            str(profile.minimum_engine_version)
            if profile.minimum_engine_version is not None
            else "не указана"
        )
        extension = (
            f".{profile.output_extension}"
            if profile.output_extension
            else "не указано"
        )
        if profile.profile_id == "fanuc_milling":
            export_status = (
                "ZENTRIX: доступен ограниченный общий 3-осевой FANUC NC preview "
                "для торцевания. Autodesk CPS не выполняется; совместимость "
                "с конкретным станком не подтверждена."
            )
        elif profile.profile_id == "doosan_vmc_fanuc":
            export_status = (
                "ZENTRIX: экспериментальный 3-осевой APT-адаптер для локального Autodesk Post Engine. "
                "Нужны локальные post.exe и Doosan VMC FANUC .cps с подходящими метаданными; "
                "перед запуском требуется подтверждение. NC не проверен для конкретной модели станка. "
                "Mill/Turn не поддерживается."
            )
        elif profile.profile_id == "fanuc_turning":
            export_status = (
                "ZENTRIX: доступен ограниченный 2-осевой FANUC turning preview: OD, торцевание, "
                "ограниченный цилиндрический ID, многопозиционные наружные канавки G75 и отдельный двухблочный G76. "
                "Линейный OD-конус экспортируется только после отдельного подтверждения; конический ID "
                "и отрезка NC заблокированы. Для G75 требуется GROOVING-пластина и заданный шаг ввода X; "
                "для G76 — THREADING-пластина и шаг ввода P/Q. X выводится в диаметрах, Z относительно G54. "
                "Это общий FANUC preview, не Doosan-пост, и он не проверен для конкретного станка. Autodesk CPS этим путём не выполняется."
            )
        else:
            export_status = (
                "ZENTRIX: профиль пока используется только как каталог метаданных. "
                "Для него NC preview не реализован. Autodesk CPS не выполняется."
            )
        self.post_profile_details.setText(
            f"Управление: {profile.controller} | Назначение: {profile.purpose}\n"
            f"Кинематический класс: {profile.axis_capability}\n"
            f"Версия карточки Autodesk: {post_version} | "
            f"Мин. версия движка: {engine_version} | Выход: {extension}\n"
            f"{profile.compatibility_note}\n"
            f"{export_status}\n"
            "Профиль не допущен к производственному использованию.\n"
            f"Источник: {profile.source_url}"
        )

    def update_autodesk_post_availability(self):
        """Enable the experimental bridge only for a recognised 3-axis Doosan VMC CPS."""
        button = getattr(self, "autodesk_post_button", None)
        if button is None:
            return False

        machine_combo = getattr(self, "machine_type", None)
        machine_type = machine_combo.currentData() if machine_combo is not None else None
        profile_combo = getattr(self, "post_profile_combo", None)
        profile_id = profile_combo.currentData() if profile_combo is not None else None
        info = getattr(self, "postprocessor_info", None)

        identity = " ".join(
            str(getattr(info, field, "") or "")
            for field in ("name", "description")
        ).casefold()
        normalized_identity = " ".join(
            part for part in re.sub(r"[^a-z0-9]+", " ", identity).split()
        )
        compact_identity = normalized_identity.replace(" ", "")
        turning_markers = (
            "mill turn",
            "millturn",
            "turn mill",
            "turnmill",
            "turning",
            "lathe",
            "sub spindle",
            "subspindle",
            "multi task",
            "multitask",
        )
        extension = str(getattr(info, "extension", "") or "").strip().lstrip(".").casefold()
        is_doosan_vmc_cps = (
            ("doosan" in identity or "dn solutions" in identity)
            and "vmc" in identity
            and "fanuc" in identity
            and not any(marker in normalized_identity for marker in turning_markers)
            and not any(
                marker.replace(" ", "") in compact_identity
                for marker in turning_markers
            )
            and extension == "nc"
        )

        try:
            cps_path = Path(info.path).expanduser() if info is not None else None
            cps_ready = cps_path is not None and cps_path.is_file()
        except (OSError, TypeError, ValueError):
            cps_path = None
            cps_ready = False

        engine_value = getattr(self, "autodesk_post_engine_path", None)
        try:
            engine_path = Path(engine_value).expanduser() if engine_value else None
            engine_ready = (
                engine_path is not None
                and engine_path.suffix.casefold() == ".exe"
                and engine_path.is_file()
            )
        except (OSError, TypeError, ValueError):
            engine_path = None
            engine_ready = False

        profile = find_post_profile(profile_id)
        profile_minimum_revision = (
            profile.minimum_engine_version if profile is not None else None
        )
        cps_minimum_revision = (
            getattr(info, "minimum_revision", None) if info is not None else None
        )
        revision_control = getattr(self, "autodesk_post_engine_revision", None)
        try:
            observed_engine_revision = (
                int(revision_control.value()) if revision_control is not None else None
            )
        except (TypeError, ValueError, OverflowError):
            observed_engine_revision = None
        if observed_engine_revision is not None and observed_engine_revision <= 0:
            observed_engine_revision = None
        try:
            compatibility = evaluate_post_engine_compatibility(
                profile_minimum_revision,
                cps_minimum_revision,
                observed_engine_revision,
            )
        except ValueError:
            # Invalid metadata must never enable external code execution.
            compatibility = evaluate_post_engine_compatibility(None, None, None)
        toolpath_ready = getattr(self, "toolpath_result", None) is not None
        wcs_ready = getattr(self, "wcs_origin", None) is not None
        preview_only_3d = any(
            record.get("operation_type") == "roughing_3d"
            for record in getattr(self, "operation_records", [])
            if isinstance(record, dict)
        )
        assembly_preview = MainWindow.is_assembly_preview_active(self)
        enabled = (
            not assembly_preview
            and not preview_only_3d
            and machine_type == "mill"
            and profile_id == "doosan_vmc_fanuc"
            and is_doosan_vmc_cps
            and cps_ready
            and engine_ready
            and compatibility.compatible
            and toolpath_ready
            and wcs_ready
        )

        if assembly_preview:
            reason = (
                "IAM-сборка доступна только для просмотра как единая сетка. "
                "Загрузите отдельную деталь для расчёта CAM."
            )
        elif preview_only_3d:
            reason = (
                "3D Z-level roughing является дискретным preview и не допускается "
                "к Autodesk NC-экспорту. Выведите отдельные поддерживаемые 2.5D операции."
            )
        elif machine_type != "mill" or profile_id != "doosan_vmc_fanuc":
            reason = (
                "Этот APT-мост рассчитан только на 3-осевой Doosan VMC. "
                "Doosan Mill/Turn остаётся заблокирован."
            )
        elif info is None or not cps_ready:
            reason = "Выберите существующий локальный Doosan VMC FANUC .cps."
        elif not is_doosan_vmc_cps:
            reason = (
                "Статические метаданные .cps не подтверждают Doosan VMC FANUC "
                "и расширение .nc; запуск заблокирован."
            )
        elif not engine_ready:
            reason = "Выберите существующий локальный Autodesk post.exe."
        elif compatibility.status == "unknown_engine_revision":
            reason = (
                f"Ревизия выбранного Post Engine не подтверждена. Требуется "
                f"{compatibility.required_revision} или выше. Проверьте About в "
                "Autodesk CAM или используйте Dumper post; Version .cps сюда не подходит."
            )
        elif compatibility.status == "outdated":
            reason = (
                f"Post Engine {compatibility.observed_revision} ниже минимальной "
                f"ревизии {compatibility.required_revision}. Обновите установленный "
                "Autodesk CAM/Post Engine или выберите совместимый CPS."
            )
        elif compatibility.status == "unknown_requirement":
            reason = (
                "Не удалось определить минимальную ревизию Post Engine из профиля "
                "или CPS. Запуск заблокирован."
            )
        elif not toolpath_ready or not wcs_ready:
            reason = "Сначала загрузите модель, рассчитайте заготовку, WCS и CAM-траекторию."
        else:
            reason = (
                "Готов к ограниченному 3-осевому APT-выпуску. CPS будет исполнен "
                "только после отдельного подтверждения."
            )

        button.setEnabled(enabled)
        button.setText(
            "СФОРМИРОВАТЬ DOOSAN VMC NC ЧЕРЕЗ POST ENGINE"
            if enabled else "DOOSAN VMC POST НЕДОСТУПЕН"
        )
        set_tooltip = getattr(button, "setToolTip", None)
        if callable(set_tooltip):
            set_tooltip(
                "Запускается локальный CPS через Autodesk Post Engine. "
                "Это не подтверждает совместимость с конкретной моделью станка."
            )

        status_label = getattr(self, "autodesk_post_engine_label", None)
        if status_label is not None:
            engine_text = (
                f"Post Engine: {engine_path}"
                if engine_ready else "Post Engine: не выбран"
            )
            if compatibility.required_revision is not None:
                engine_text += (
                    f"\nМинимальная ревизия: {compatibility.required_revision}; "
                    f"указанная ревизия: "
                    f"{compatibility.observed_revision or 'не подтверждена'}"
                )
            status_label.setText(f"{engine_text}\n{reason}")
        return enabled

    def choose_autodesk_post_engine(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Выбрать Autodesk Post Engine",
            str(Path.home()),
            "Autodesk Post Engine (post.exe);;Executable files (*.exe)",
        )
        if not filename:
            return
        engine_path = Path(filename)
        if engine_path.suffix.casefold() != ".exe" or not engine_path.is_file():
            QMessageBox.warning(
                self,
                "Неверный файл движка",
                "Выберите существующий исполняемый файл Autodesk post.exe.",
            )
            return
        self.autodesk_post_engine_path = engine_path
        revision_control = getattr(self, "autodesk_post_engine_revision", None)
        if revision_control is not None:
            revision_control.setValue(0)
        self.update_autodesk_post_availability()

    def run_autodesk_post(self):
        """Run the selected Doosan VMC CPS only after an explicit user confirmation."""
        if MainWindow.block_assembly_preview_action(self, "запуск Autodesk Post Engine"):
            return
        if any(
            isinstance(record, dict) and record.get("operation_type") == "roughing_3d"
            for record in getattr(self, "operation_records", [])
        ):
            QMessageBox.warning(
                self,
                "3D Z-level NC недоступен",
                "3D Z-level построен по дискретной верхней огибающей и пока остаётся preview-only. "
                "Выпуск NC через Autodesk Post Engine для этого списка операций заблокирован.",
            )
            return
        if not MainWindow.update_autodesk_post_availability(self):
            QMessageBox.warning(
                self,
                "Doosan VMC post недоступен",
                "Проверьте тип станка, профиль, .cps, post.exe и рассчитанную траекторию.",
            )
            return
        if (
            getattr(self, "stock_result", None) is None
            or getattr(self, "toolpath_result", None) is None
            or getattr(self, "wcs_origin", None) is None
        ):
            QMessageBox.warning(
                self,
                "Нет рассчитанной траектории",
                "Сначала загрузите деталь, рассчитайте заготовку, WCS и CAM-траекторию.",
            )
            return

        try:
            apt_source = generate_autodesk_apt(
                self.toolpath_result,
                self.current_tool(),
                self.current_machine(),
                self.wcs_origin,
                tool_number=int(self.nc_tool_number.value()),
                spindle_rpm=int(self.spindle_rpm.value()),
                part_name="ZENTRIX CAM",
            )
        except Exception as exc:
            QMessageBox.warning(self, "APT не сформирован", str(exc))
            return

        info = self.postprocessor_info
        extension = str(info.extension).strip().lstrip(".")
        suggested = str(Path.home() / f"zentrix_doosan_vmc.{extension}")
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить NC после постпроцессора Doosan VMC",
            suggested,
            f"NC files (*.{extension})",
        )
        if not filename:
            return
        destination = Path(filename)
        if not destination.suffix:
            destination = destination.with_suffix(f".{extension}")
        if destination.suffix.casefold() != f".{extension}".casefold():
            QMessageBox.warning(
                self,
                "Неверное расширение",
                f"Для выбранного CPS требуется расширение .{extension}.",
            )
            return

        confirmation = QMessageBox.question(
            self,
            "Подтвердите запуск внешнего CPS",
            "Autodesk Post Engine выполнит выбранный локальный .cps. Это внешний JavaScript-код. "
            "Запускайте только доверенный файл. Полученный NC не проверен для конкретной модели "
            "станка и не является разрешением на запуск. Продолжить?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if confirmation != QMessageBox.StandardButton.Yes:
            return

        try:
            result = run_autodesk_post_engine(
                self.autodesk_post_engine_path,
                info.path,
                apt_source,
                destination,
                timeout_seconds=300,
                expected_cps_sha256=info.sha256,
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Autodesk Post Engine не создал NC",
                str(exc),
            )
            return

        size_bytes = result.output_path.stat().st_size
        self.file_label.setText(
            f"NC создан внешним Autodesk Post Engine: {result.output_path.name}; "
            f"{size_bytes} байт. Проверьте программу на точной модели станка "
            "и в независимом CNC-симуляторе."
        )
        QMessageBox.information(
            self,
            "NC-файл создан",
            f"Файл: {result.output_path}\nРазмер: {size_bytes} байт.\n"
            "Это не подтверждение безопасности или совместимости со станком.",
        )

    def choose_postprocessor(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Выбрать постпроцессор Autodesk",
            str(Path.home()),
            "Autodesk post processors (*.cps)",
        )
        if filename:
            try:
                self.set_postprocessor(filename)
            except Exception as exc:
                QMessageBox.critical(
                    self, "Ошибка чтения постпроцессора", str(exc)
                )

    def set_postprocessor(self, filename):
        info = inspect_cps_file(filename)
        self.postprocessor_info = info
        revision = (
            str(info.minimum_revision)
            if info.minimum_revision is not None
            else "не указана"
        )
        self.postprocessor_label.setText(
            f"{info.name} / {info.vendor}\n"
            f"Выходной формат: .{info.extension}\n"
            f"Минимальная ревизия движка: {revision}\n"
            "Метаданные прочитаны безопасно. Для Doosan VMC можно выбрать локальный "
            "post.exe и явно подтвердить запуск CPS; другие профили пока не выполняются."
        )
        self.update_autodesk_post_availability()

    def update_strategy_tool(self, *_args):
        strategy = self.operation_strategy.currentData()
        if strategy == "drilling":
            target_tool = "drill8"
        elif strategy == "roughing_3d":
            if self.current_tool().kind == "end_mill":
                return
            target_tool = "em10"
        elif self.current_tool().kind == "drill":
            target_tool = "em10"
        else:
            return
        index = self.tool_combo.findData(target_tool)
        if index >= 0:
            self.tool_combo.setCurrentIndex(index)

    def configure_machine(self):
        """Edit the stored Mill/Turn machine definition; never enables NC output."""
        if self.machine_type.currentData() != "mill_turn":
            return
        initial = self.machine_configuration or MachineConfiguration(
            machine_id="doosan-mill-turn"
        )
        dialog = MachineConfigurationDialog(initial, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.machine_configuration = dialog.configuration
            self.update_machine_configuration_status()
            self.refresh_project_tree()

    def update_machine_configuration_status(self):
        """Show the configuration completeness state without implying machine approval."""
        button = getattr(self, "machine_configuration_button", None)
        label = getattr(self, "machine_configuration_status", None)
        if button is None or label is None:
            return
        is_mill_turn = self.machine_type.currentData() == "mill_turn"
        button.setVisible(is_mill_turn)
        if not is_mill_turn:
            label.setText("Используется только в режиме Mill/Turn.")
            return
        if self.machine_configuration is None:
            label.setText(
                "Статус поста: только каталог. Конфигурация станка не заполнена; NC заблокирован."
            )
            label.setToolTip(
                "Профиль Doosan Mill/Turn содержит справочные метаданные, но не является "
                "исполняемым или одобренным постом. Укажите точную модель, ЧПУ, оси, "
                "шпиндели, револьверы и установленные опции."
            )
            return
        readiness = self.machine_configuration.evaluate_readiness()
        if readiness.status == "incomplete":
            label.setText(
                f"Неполная · блокирующих пунктов: {len(readiness.blocking_reasons)}. NC заблокирован."
            )
            label.setToolTip("\n".join(readiness.blocking_reasons))
        else:
            label.setText("Заполнена, но не проверена. NC заблокирован.")
            label.setToolTip(
                "Ввод данных не подтверждает кинематику, постпроцессор или безопасность станка."
            )

    def update_machine_capability_ui(self, *_args):
        """Show only controls belonging to the selected machine mode."""
        machine_type = self.machine_type.currentData()
        milling_enabled = machine_type == "mill"
        turning_enabled = machine_type == "lathe"
        mill_turn_selected = machine_type == "mill_turn"
        supported_mode = milling_enabled or turning_enabled
        update_configuration_status = getattr(
            self, "update_machine_configuration_status", None
        )
        if callable(update_configuration_status):
            update_configuration_status()

        # A combined machine displays both workbenches, but keeps them locked
        # until C-axis / driven-tool kinematics and synchronized post support exist.
        self.milling_tool_group.setVisible(milling_enabled or mill_turn_selected)
        self.milling_tool_group.setEnabled(milling_enabled)
        self.milling_operation_group.setVisible(milling_enabled or mill_turn_selected)
        self.milling_operation_group.setEnabled(milling_enabled)
        self.turning_operation_group.setVisible(turning_enabled or mill_turn_selected)
        self.turning_operation_group.setEnabled(turning_enabled)

        for control in self.milling_operation_controls:
            control.setEnabled(milling_enabled)

        self.fixture_group.setVisible(not mill_turn_selected)
        self.fixture_group.setEnabled(supported_mode)
        self.check_collisions_button.setEnabled(supported_mode)
        self.check_mesh_collisions_button.setEnabled(milling_enabled)
        for widget in (
            self.mesh_obstacle_label, self.mesh_obstacle_list,
            self.add_mesh_obstacle_button, self.remove_mesh_obstacle_button,
            self.check_mesh_collisions_button,
        ):
            widget.setVisible(milling_enabled)
        mesh_note = self.mesh_obstacle_label.parentWidget()
        if mesh_note is not None:
            for label in mesh_note.findChildren(QLabel):
                if "Импортированные замкнутые сетки" in label.text():
                    label.setVisible(milling_enabled)

        # Holder dimensions in the fixture checker describe a milling holder;
        # turning uses the insert and holder dimensions stored with its tool.
        self.fixture_form.setRowVisible(self.holder_diameter, milling_enabled)
        self.fixture_form.setRowVisible(self.holder_length, milling_enabled)

        self.post_group.setEnabled(supported_mode)
        self.nc_group.setVisible(supported_mode)
        self.nc_group.setEnabled(supported_mode)
        self.nc_group.setTitle(
            "ВЫПУСК FANUC NC — ТОЧЕНИЕ" if turning_enabled
            else "ВЫПУСК FANUC NC — ФРЕЗЕРОВАНИЕ"
        )
        self.nc_form.setRowVisible(self.nc_tool_number, supported_mode)
        self.nc_form.setRowVisible(self.nc_length_offset, milling_enabled)
        if turning_enabled:
            self.nc_note.setText(
                "Предварительный 2-осевой FANUC Turning preview: X в диаметрах, Z "
                "относительно G54. Используйте токарный инструмент и T-корректор. "
                "Проверьте патрон, кулачки, направление шпинделя и безопасные отводы. "
                "Файл не проверен для конкретного станка и не разрешён к запуску."
            )
        else:
            self.nc_note.setText(
                "Предварительный 3-осевой FANUC Milling preview линейных движений G0/G1 "
                "для доступных 2.5D стратегий. Без полноценной компенсации радиуса и "
                "проверки конкретного станка; файл не разрешён к запуску."
            )

        stock_id = "cylinder" if (turning_enabled or mill_turn_selected) else "block"
        stock_index = self.stock_type.findData(stock_id)
        if stock_index >= 0 and self.stock_type.currentData() != stock_id:
            self.stock_type.setCurrentIndex(stock_index)
        self.stock_type.setEnabled(milling_enabled)

        assembly_preview = MainWindow.is_assembly_preview_active(self)
        stock_button = getattr(self, "stock_button", None)
        if stock_button is not None:
            stock_button.setEnabled(not assembly_preview)
        self.path_button.setEnabled(supported_mode and not assembly_preview)
        self.path_button.setText(
            "РАССЧИТАТЬ ТОКАРНУЮ ОПЕРАЦИЮ" if turning_enabled
            else "РАССЧИТАТЬ ТРАЕКТОРИЮ" if milling_enabled
            else "РАСЧЁТ MILL-TURN ПОКА НЕДОСТУПЕН"
        )
        MainWindow.update_nc_export_availability(self)
        MainWindow.update_autodesk_post_availability(self)
        if assembly_preview:
            self.nc_note.setText(
                "IAM-сборка загружена как объединённая сетка только для просмотра. "
                "Расчёт заготовки, траекторий и NC-экспорт отключены. "
                "Загрузите отдельную деталь для обработки."
            )

        if turning_enabled:
            message = (
                "ТОКАРНЫЙ РЕЖИМ: доступны ограниченное OD-продольное точение, ID-расточка, торцевание "
                "и геометрический preview наружной канавки. Ширина канавки задаётся вручную; "
                "FANUC NC preview её пока не поддерживает. "
                "Работа выполняется по одной операции с одним инструментом и корректором. "
                "Фрезерные инструменты и стратегии скрыты. Отрезка доступна только как preview без NC; G76 остаётся общим предварительным форматом и требует сверки с руководством ЧПУ."
            )
        elif mill_turn_selected:
            message = (
                "Mill/Turn пока не поддерживается: обе группы операций показаны только "
                "для ознакомления; расчёт и NC-экспорт заблокированы до реализации приводного "
                "инструмента, оси C/Y, синхронизации шпинделей и кинематической проверки."
            )
        else:
            message = (
                "ФРЕЗЕРНЫЙ РЕЖИМ: показаны фрезерные инструменты, фрезерные операции, "
                "зажимы и фрезерный FANUC preview. Токарные инструменты и операции скрыты. "
                "Доступны размерные 2.5D стратегии и экспериментальная 3D Z-level верхняя огибающая. "
                "3D-режим является только preview и пока не допускается к NC-экспорту."
            )
        self.operation_capability_note.setText(message)
        self.machine_capability_note.setText(message)

    def update_operation_parameter_visibility(self, *_args):
        """Show only parameters that apply to the selected CAM strategy."""
        strategy = self.operation_strategy.currentData()
        is_drilling = strategy == "drilling"
        is_3d_roughing = strategy == "roughing_3d"
        pattern_mode = self.drill_pattern_mode.currentData()
        rectangular_drilling = is_drilling and pattern_mode == "rectangular"
        circular_drilling = is_drilling and pattern_mode == "circular"
        visibility = {
            self.stepover: strategy in {"facing", "pocket", "circular_pocket", "roughing_3d"},
            self.facing_entry_mode: strategy == "facing",
            self.depth_per_pass: strategy != "drilling",
            self.feature_center_x: strategy in {"pocket", "circular_pocket", "contour", "circular_contour"},
            self.feature_center_y: strategy in {"pocket", "circular_pocket", "contour", "circular_contour"},
            self.pocket_width: strategy in {"pocket", "contour"},
            self.pocket_height: strategy in {"pocket", "contour"},
            self.circular_pocket_diameter: strategy == "circular_pocket",
            self.contour_mode: strategy == "contour",
            self.contour_corner_radius: strategy == "contour",
            self.slot_start_x: strategy == "slot",
            self.slot_start_y: strategy == "slot",
            self.slot_end_x: strategy == "slot",
            self.slot_end_y: strategy == "slot",
            self.drill_pattern_mode: is_drilling,
            self.drill_start_x: rectangular_drilling,
            self.drill_start_y: rectangular_drilling,
            self.drill_columns: rectangular_drilling,
            self.drill_rows: rectangular_drilling,
            self.drill_spacing_x: rectangular_drilling,
            self.drill_spacing_y: rectangular_drilling,
            self.drill_circle_center_x: circular_drilling,
            self.drill_circle_center_y: circular_drilling,
            self.drill_circle_diameter: circular_drilling,
            self.drill_hole_count: circular_drilling,
            self.drill_start_angle: circular_drilling,
            self.drill_peck_mode: is_drilling,
            self.drill_peck_depth: (
                is_drilling and self.drill_peck_mode.currentData() is True
            ),
            self.drill_point_angle: is_drilling,
        }
        for attribute in (
            "circular_contour_diameter",
            "circular_contour_mode",
            "circular_contour_chord_tolerance",
            "circular_contour_entry_mode",
        ):
            widget = getattr(self, attribute, None)
            if widget is not None:
                visibility[widget] = strategy == "circular_contour"
        total_depth_control = getattr(self, "total_depth", None)
        if total_depth_control is not None:
            visibility[total_depth_control] = not is_3d_roughing
        for attribute in ("roughing_resolution", "roughing_stock_to_leave"):
            widget = getattr(self, attribute, None)
            if widget is not None:
                visibility[widget] = is_3d_roughing
        for widget, visible in visibility.items():
            self.operation_form.setRowVisible(widget, visible)

    def update_tool_description(self):
        tool = self.current_tool()
        kind_labels = {
            "end_mill": "Концевая фреза",
            "face_mill": "Торцевая фреза",
            "ball_end_mill": "Сферическая фреза",
            "drill": "Сверло",
        }
        plunge = "осевое врезание разрешено" if tool.center_cutting else "осевое врезание не подтверждено"
        self.tool_description.setText(
            f"{kind_labels.get(tool.kind, tool.kind)} · Ø{tool.diameter_mm:g} мм · "
            f"{tool.flute_count} зуб.\n"
            f"Вылет {tool.stickout_mm:g} мм · {tool.holder}\n"
            f"Пределы: {tool.max_rpm:,} об/мин · {tool.max_feed_mm_min:g} мм/мин\n"
            f"{plunge}. {tool.description}"
        )

    def update_cutting_estimate(self):
        try:
            estimate = calculate_cutting_data(
                self.current_tool(),
                self.current_material(),
                self.current_machine(),
            )
            self.cutting_estimate.setText(
                f"Vc ≈ {estimate.cutting_speed_m_min:.1f} м/мин; "
                f"fz ≈ {estimate.chipload_mm_tooth:.3f} мм/зуб. "
                "Это ориентировочная оценка, не рекомендация к запуску."
            )
            self.spindle_rpm.setValue(estimate.spindle_rpm)
            self.feed_rate.setValue(estimate.feed_rate_mm_min)
        except Exception as exc:
            self.cutting_estimate.setText(f"Нет оценки: {exc}")

    def freecad_ipt_import_options(self):
        """Return user-local FreeCAD bridge paths; these paths are not stored in .zcam."""
        settings = QSettings("ZENTRIX CAM", "ZENTRIX CAM")
        executable = str(settings.value("cad/freecad_executable", "") or "").strip()
        addon = str(settings.value("cad/inventor_loader_dir", "") or "").strip()
        if not executable and not addon:
            return {}
        return {
            "freecad_executable": executable or None,
            "inventor_loader_dir": addon or None,
        }

    def configure_freecad_ipt_import(self):
        """Configure an optional external FreeCAD Portable + user-installed InventorLoader."""
        settings = QSettings("ZENTRIX CAM", "ZENTRIX CAM")
        current_executable = str(settings.value("cad/freecad_executable", "") or "")
        current_addon = str(settings.value("cad/inventor_loader_dir", "") or "")
        executable, _ = QFileDialog.getOpenFileName(
            self,
            "Выберите FreeCAD.exe",
            current_executable or str(Path.home()),
            "FreeCAD GUI (FreeCAD.exe)",
        )
        if not executable:
            return
        addon = QFileDialog.getExistingDirectory(
            self,
            "Выберите папку установленного InventorLoader",
            current_addon or str(Path.home()),
        )
        if not addon:
            return
        try:
            executable_path, addon_path = validate_freecad_bridge_configuration(executable, addon)
        except Exception as exc:
            QMessageBox.warning(self, "Настройка FreeCAD Portable", str(exc))
            return
        consent = QMessageBox.question(
            self,
            "Экспериментальный импорт IPT",
            "ZENTRIX CAM будет запускать выбранный FreeCAD.exe и внешний модуль "
            "InventorLoader из указанной папки. Этот модуль не входит в ZENTRIX "
            "и распространяется отдельно под GPL-2.0; совместимость его версии "
            "с вашим FreeCAD не гарантируется. Поддерживаются только детали IPT, "
            "не IAM-сборки. Продолжить и сохранить эти локальные пути?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if consent != QMessageBox.Yes:
            return
        settings.setValue("cad/freecad_executable", str(executable_path))
        settings.setValue("cad/inventor_loader_dir", str(addon_path))
        settings.sync()
        QMessageBox.information(
            self,
            "FreeCAD Portable настроен",
            "Для .ipt будет использоваться отдельный FreeCAD-процесс и InventorLoader. "
            "Сначала проверьте импорт на копии детали: версия InventorLoader старая, "
            "а реальная совместимость определяется конкретной сборкой FreeCAD.",
        )

    def open_model(self):
        self.source_units.setEnabled(True)
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Импорт CAD-модели",
            str(Path.home()),
            "CAD-модели (*.step *.stp *.iges *.igs *.stl *.ipt *.iam);;Все файлы (*.*)",
        )
        if not filename:
            self.source_units.setEnabled(self.mesh is None)
            return
        self.import_model_path(filename)

    @staticmethod
    def prepare_cad_import(
        filename,
        source_units,
        *,
        freecad_executable=None,
        inventor_loader_dir=None,
    ):
        """Load and validate candidate CAD geometry without mutating the active project."""
        if not isinstance(source_units, str) or source_units not in UNIT_TO_MM:
            raise ValueError("Неизвестные единицы CAD-модели.")
        import_options = {}
        if freecad_executable or inventor_loader_dir:
            import_options = {
                "freecad_executable": freecad_executable,
                "inventor_loader_dir": inventor_loader_dir,
            }
        mesh = load_cad(filename, **import_options)
        if mesh is None or mesh.n_points == 0:
            raise RuntimeError("В выбранном файле не найдена геометрия.")

        scale_to_mm = cad_scale_to_mm(filename, source_units)
        if scale_to_mm != 1.0:
            mesh.points = mesh.points * scale_to_mm

        bounds = tuple(float(value) for value in mesh.bounds)
        if len(bounds) != 6 or not all(
            math.isfinite(value) and abs(value) < 1e9 for value in bounds
        ):
            raise RuntimeError("Габариты модели выходят за допустимый диапазон.")
        return mesh, bounds

    @staticmethod
    def is_assembly_preview_path(path) -> bool:
        """Return True only for an Inventor IAM assembly source."""
        if not path:
            return False
        try:
            return Path(path).suffix.casefold() == ".iam"
        except (TypeError, ValueError, OSError):
            return False

    @staticmethod
    def is_assembly_preview_active(window) -> bool:
        """Detect the flattened IAM preview even after a project is reopened."""
        return bool(
            getattr(window, "assembly_preview_only", False)
            or MainWindow.is_assembly_preview_path(
                getattr(window, "part_path", None)
            )
        )

    @staticmethod
    def block_assembly_preview_action(window, action: str) -> bool:
        """Prevent treating a flattened Inventor assembly as one machinable part."""
        if not MainWindow.is_assembly_preview_active(window):
            return False
        QMessageBox.warning(
            window,
            "Сборка IAM — только просмотр",
            f"Действие «{action}» заблокировано. IAM импортируется как одна "
            "объединённая сетка без дерева компонентов и сборочных связей. "
            "Загрузите отдельную деталь .ipt, .step или .stl для расчёта "
            "заготовки, траектории и NC.",
        )
        return True

    def import_model_path(self, filename, *, prepared_cad=None):
        self.open_button.setEnabled(False)
        self.file_label.setText("Загрузка и проверка геометрии...")
        QApplication.processEvents()

        try:
            if prepared_cad is None:
                prepared_cad = self.prepare_cad_import(
                    filename,
                    self.source_units.currentData(),
                    **self.freecad_ipt_import_options(),
                )
            mesh, bounds = prepared_cad

            self.mesh = mesh
            self.part_path = str(Path(filename).expanduser().resolve())
            if cad_units_are_embedded(self.part_path):
                millimeter_index = self.source_units.findData("mm")
                if millimeter_index >= 0:
                    self.source_units.setCurrentIndex(millimeter_index)
            self.assembly_preview_only = MainWindow.is_assembly_preview_path(self.part_path)
            self.stock_result = None
            self.wcs_origin = None
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            self.fixture_boxes = []
            self.collision_report = None
            self.refresh_fixture_list()
            self.operations_list.clear()
            self.operation_count = 0
            self.operation_records = []
            self.operation_records_by_mode = {"mill": [], "lathe": []}
            self._active_operation_mode = self.machine_type.currentData()
            self.operation_toolpaths = {}
            self.selected_operation_id = None
            if self.assembly_preview_only:
                self.operations_list.addItem(
                    "01 — IAM-сборка импортирована · только просмотр"
                )
                self.stock_summary.setText(
                    "IAM-сборка загружена как единая сетка. "
                    "CAM-расчёт и NC-экспорт заблокированы: дерево компонентов "
                    "и сборочные связи не сохранены. Для обработки загрузите "
                    "отдельную деталь."
                )
            else:
                self.operations_list.addItem("01 — CAD-модель импортирована")
                self.stock_summary.setText(
                    "Модель загружена. Рассчитайте заготовку."
                )
            self.source_units.setEnabled(False)
            self.refresh_scene(reset_camera=True)
            self.refresh_project_tree()
            update_capability_ui = getattr(self, "update_machine_capability_ui", None)
            if callable(update_capability_ui):
                update_capability_ui()

            xmin, xmax, ymin, ymax, zmin, zmax = bounds
            assembly_prefix = (
                "IAM-СБОРКА · ТОЛЬКО ПРОСМОТР | "
                if self.assembly_preview_only else ""
            )
            self.file_label.setText(
                f"{assembly_prefix}Загружено: {Path(filename).name} | "
                f"X {xmax - xmin:.3f} мм · "
                f"Y {ymax - ymin:.3f} мм · "
                f"Z {zmax - zmin:.3f} мм | "
                f"Точек: {mesh.n_points:,} · Полигонов: {mesh.n_cells:,}"
            )
        except Exception as exc:
            self.file_label.setText("Не удалось импортировать выбранную модель.")
            QMessageBox.critical(
                self,
                "Ошибка импорта",
                f"Файл: {filename}\n\nПричина: {exc}",
            )
            self.source_units.setEnabled(self.mesh is None)
        finally:
            self.open_button.setEnabled(True)

    def calculate_stock(self):
        if MainWindow.block_assembly_preview_action(self, "расчёт заготовки"):
            return
        if self.mesh is None:
            QMessageBox.information(
                self, "Нет модели", "Сначала загрузите CAD-модель."
            )
            return

        MainWindow.invalidate_collision_report(self, 
            "Заготовка пересчитана. Проверку столкновений выполните повторно."
        )
        try:
            stock_kind = (
                "cylinder" if self.machine_type.currentData() == "lathe"
                else self.stock_type.currentData()
            )
            self.stock_result = create_stock(
                self.mesh,
                kind=stock_kind,
                allowance=self.allowance.value(),
            )
            self.wcs_origin = get_wcs_origin(
                self.stock_result,
                mode=self.wcs_mode.currentData(),
            )
            preferred_operation_id = self.selected_operation_id
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            self.operation_toolpaths.clear()
            self.refresh_scene(reset_camera=True)

            dx, dy, dz = self.stock_result.dimensions
            x, y, z = self.wcs_origin
            if self.machine_type.currentData() == "lathe":
                minimum_diameter = max(0.01, dx - 2.0 * self.stock_result.allowance + 1.01)
                self.turning_target_diameter.setValue(minimum_diameter)
                self.turning_target_diameter_rear.setValue(minimum_diameter)
            self.stock_summary.setText(
                f"Заготовка: {self.stock_type.currentText()}\n"
                f"X: {dx:.3f} мм\nY: {dy:.3f} мм\nZ: {dz:.3f} мм\n\n"
                f"G54 / X0 Y0 Z0:\nX {x:.3f}\nY {y:.3f}\nZ {z:.3f}"
            )
            self.refresh_operation_list(selected_id=preferred_operation_id)
            self.refresh_project_tree()
            if self.operation_records:
                self.recalculate_active_operation_history(
                    preferred_operation_id=preferred_operation_id
                )
            else:
                self.file_label.setText(
                    "Заготовка рассчитана. Можно создавать операцию."
                )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка заготовки", str(exc))

    def recalculate_active_operation_history(self, preferred_operation_id=None):
        """Rebuild active-mode toolpaths from saved operation parameter snapshots."""
        if MainWindow.is_assembly_preview_active(self):
            return []
        machine_mode = self.machine_type.currentData()
        if machine_mode not in {"mill", "lathe"} or self.stock_result is None:
            return []

        records = list(self.operation_records)
        self.operation_toolpaths.clear()
        self.toolpath_result = None
        self.stock_simulation_result = None
        self.turning_simulation_result = None

        if not records:
            self.selected_operation_id = None
            self.refresh_stock_simulation_sequence()
            self.refresh_operation_list()
            self.refresh_scene(reset_camera=False)
            self.refresh_project_tree()
            return []

        requested_id = preferred_operation_id or self.selected_operation_id
        record_ids = {record["id"] for record in records}
        if requested_id not in record_ids:
            requested_id = records[-1]["id"]

        failures = []
        successful_ids = []
        for record in records:
            operation_id = record["id"]
            self.selected_operation_id = operation_id
            try:
                self.apply_operation_parameters(record)
                self.calculate_toolpath(record_operation=False)
            except Exception as exc:
                failures.append(f"{record['name']}: {exc}")
                continue

            if operation_id in self.operation_toolpaths:
                successful_ids.append(operation_id)
            else:
                failures.append(
                    f"{record['name']}: траектория не была создана"
                )

        if requested_id in successful_ids:
            restored_id = requested_id
        elif successful_ids:
            restored_id = successful_ids[-1]
        else:
            restored_id = None

        self.selected_operation_id = restored_id
        restored_record = next(
            (record for record in records if record["id"] == restored_id),
            None,
        )
        if restored_record is not None:
            self.apply_operation_parameters(restored_record)
            self.toolpath_result = self.operation_toolpaths.get(restored_id)
        else:
            self.toolpath_result = None

        self.refresh_stock_simulation_sequence()

        self.refresh_operation_list(selected_id=restored_id)
        self.refresh_scene(reset_camera=False)
        self.refresh_project_tree()

        if failures:
            visible_failures = "; ".join(failures[:4])
            more = f"; ещё {len(failures) - 4}" if len(failures) > 4 else ""
            self.file_label.setText(
                f"Пересчёт операций завершён частично: "
                f"{len(successful_ids)} из {len(records)}. "
                f"Не рассчитано: {visible_failures}{more}"
            )
        else:
            self.file_label.setText(
                f"Заготовка рассчитана. Перестроено траекторий: "
                f"{len(successful_ids)} из {len(records)}."
            )
        return failures

    def refresh_stock_simulation_sequence(self):
        """Rebuild the remaining-stock preview in the current operation order."""
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.turning_simulation_error = None
        machine_mode = self.machine_type.currentData()
        if machine_mode not in {"mill", "lathe"}:
            return None
        if not self.operation_records:
            if machine_mode == "lathe":
                self.stock_summary.setText("Токарная последовательность пуста; профиль остатка сброшен.")
            return None
        if self.stock_result is None:
            return None
        missing = [
            record["name"] for record in self.operation_records
            if record["id"] not in self.operation_toolpaths
        ]
        if missing:
            if machine_mode == "lathe":
                self.turning_simulation_error = (
                    "не рассчитаны траектории: " + ", ".join(missing[:4])
                )
                self.stock_summary.setText(
                    "Профиль остатка не обновлён: " + self.turning_simulation_error
                )
            return None

        if machine_mode == "lathe":
            steps = [
                (
                    self.operation_toolpaths[record["id"]],
                    record["operation_type"],
                    record.get("parameters", {}),
                )
                for record in self.operation_records
            ]
            try:
                self.turning_simulation_result = simulate_turning_stock_sequence(
                    self.stock_result, steps, resolution_mm=0.5,
                )
                result = self.turning_simulation_result
                self.stock_summary.setText(
                    f"Токарная последовательность: {len(steps)} операций\n"
                    f"Остаток после точения: снято {result.removed_volume_mm3:.1f} мм³; "
                    f"осталось {result.remaining_volume_mm3:.1f} мм³.\n"
                    "Показан осесимметричный профиль по сетке 0.5 мм. "
                    "Державка, револьвер, патрон и кулачки не моделируются.\n"
                    + "\n".join(result.warnings)
                )
                return result
            except Exception as simulation_error:
                self.turning_simulation_error = str(simulation_error)
                self.stock_summary.setText(
                    "Профиль остатка недоступен: " + self.turning_simulation_error
                )
                self.file_label.setText(
                    "Токарные траектории рассчитаны, но профиль остатка недоступен: "
                    f"{simulation_error}"
                )
                return None

        steps = []
        for record in self.operation_records:
            tool = self.available_tools().get(record.get("tool_id"))
            if tool is None:
                self.file_label.setText(
                    "Последовательная визуализация недоступна: инструмент операции не найден."
                )
                return None
            step = (
                tool,
                self.operation_toolpaths[record["id"]],
                record.get("parameters", {}).get("drill_point_angle_deg", 118.0),
            )
            steps.append(step)

        try:
            self.stock_simulation_result = simulate_2p5d_stock_sequence(
                self.stock_result, steps, resolution_mm=0.5,
            )
        except ValueError as simulation_error:
            self.file_label.setText(
                "Траектории рассчитаны, но общая высотная визуализация недоступна: "
                f"{simulation_error}"
            )
        return self.stock_simulation_result

    def calculate_turning_preview(self, record_operation=True):
        """Build and optionally store a limited OD turning centreline preview."""
        if MainWindow.block_assembly_preview_action(self, "расчёт токарной операции"):
            return
        if self.machine_type.currentData() != "lathe":
            QMessageBox.warning(self, "Несовместимый режим", "Токарные операции доступны только для токарного станка.")
            return
        if self.stock_result is None:
            QMessageBox.information(
                self, "Нет заготовки", "Сначала рассчитайте цилиндрическую заготовку."
            )
            return
        MainWindow.invalidate_collision_report(self, 
            "Токарная траектория пересчитывается. Проверку столкновений выполните повторно."
        )
        try:
            # Clear stale previews before attempting a new strategy calculation.
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            machine = self.current_machine()
            turning_combo = getattr(self, "turning_form_tool_combo", None)
            turning_tool_id = (
                turning_combo.currentData() if turning_combo is not None else None
            ) or "turn_cnmg_right"
            turning_tools_getter = getattr(self, "available_turning_tools", None)
            turning_tools = (
                turning_tools_getter() if callable(turning_tools_getter)
                else TURNING_TOOL_LIBRARY
            )
            turning_tool = turning_tools.get(turning_tool_id)
            if turning_tool is None:
                raise ValueError("Выбранный токарный инструмент отсутствует в библиотеке.")
            turning_tool.validate()
            turning_feed = self.turning_feed.value()
            turning_rpm = int(self.turning_rpm.value())
            validate_turning_tool_limits(
                turning_tool, spindle_rpm=turning_rpm,
                feed_rate_mm_min=turning_feed,
            )
            strategy_combo = getattr(self, "turning_strategy_combo", None)
            operation_type = (
                strategy_combo.currentData() if strategy_combo is not None else "turning_od"
            ) or "turning_od"
            if operation_type == "turning_grooving":
                validate_grooving_tool(turning_tool, groove_width_mm=self.turning_groove_width.value())
            elif operation_type == "turning_threading":
                validate_threading_tool(turning_tool, thread_pitch_mm=self.turning_thread_pitch.value())
                validate_turning_tool_limits(
                    turning_tool, spindle_rpm=turning_rpm,
                    feed_rate_mm_min=self.turning_thread_pitch.value() * turning_rpm,
                )
            elif operation_type == "turning_parting":
                validate_parting_tool(turning_tool)
            common_limits = {
                "feed_rate_mm_min": turning_feed,
                "rapid_rate_mm_min": machine.rapid_rate_mm_min,
                "safe_clearance_mm": self.turning_clearance.value(),
                "max_feed_mm_min": min(machine.max_feed_mm_min, turning_tool.max_feed_mm_min),
                "spindle_rpm": turning_rpm,
                "max_spindle_rpm": min(machine.max_spindle_rpm, turning_tool.max_rpm),
            }
            if operation_type == "turning_id":
                finish_allowance_control = getattr(self, "turning_finish_allowance", None)
                finish_feed_control = getattr(self, "turning_finish_feed", None)
                finish_allowance = finish_allowance_control.value() if finish_allowance_control is not None else 0.0
                finish_feed = finish_feed_control.value() if finish_feed_control is not None else turning_feed
                self.toolpath_result = generate_id_boring_preview(
                    self.stock_result,
                    initial_bore_diameter_mm=self.turning_initial_bore.value(),
                    target_bore_diameter_mm=self.turning_target_diameter.value(),
                    target_bore_diameter_rear_mm=self.turning_target_diameter_rear.value(),
                    bore_depth_mm=self.turning_bore_depth.value(),
                    boring_bar_width_mm=max(turning_tool.holder_width_mm, turning_tool.holder_height_mm),
                    radial_depth_per_pass_mm=self.turning_radial_step.value(),
                    finish_allowance_mm=finish_allowance,
                    finish_feed_rate_mm_min=finish_feed,
                    **common_limits,
                )
            elif operation_type == "turning_grooving":
                self.toolpath_result = generate_od_grooving_preview(
                    self.stock_result,
                    target_diameter_mm=self.turning_target_diameter.value(),
                    groove_start_from_front_mm=self.turning_groove_start.value(),
                    groove_width_mm=self.turning_groove_width.value(),
                    groove_count=int(getattr(self, "turning_groove_count", None).value())
                    if getattr(self, "turning_groove_count", None) is not None else 1,
                    groove_pitch_mm=getattr(self, "turning_groove_pitch", None).value()
                    if getattr(self, "turning_groove_pitch", None) is not None else 8.0,
                    radial_depth_per_pass_mm=self.turning_radial_step.value(),
                    **common_limits,
                )
            elif operation_type == "turning_threading":
                self.toolpath_result = generate_od_threading_preview(
                    self.stock_result,
                    major_diameter_mm=self.turning_target_diameter.value(),
                    thread_pitch_mm=self.turning_thread_pitch.value(),
                    thread_length_mm=self.turning_thread_length.value(),
                    radial_depth_per_pass_mm=self.turning_radial_step.value(),
                    thread_min_cut_depth_mm=self.turning_thread_min_depth.value(),
                    finishing_passes=int(self.turning_thread_finishing_passes.value()),
                    **common_limits,
                )
            elif operation_type == "turning_parting":
                self.toolpath_result = generate_od_parting_preview(
                    self.stock_result,
                    parting_start_from_front_mm=self.turning_parting_start.value(),
                    parting_width_mm=turning_tool.cutting_width_mm,
                    radial_depth_per_pass_mm=self.turning_radial_step.value(),
                    **common_limits,
                )
            elif operation_type == "turning_facing":
                face_combo = getattr(self, "turning_face_combo", None)
                face = face_combo.currentData() if face_combo is not None else "front"
                self.toolpath_result = generate_facing_turning_preview(
                    self.stock_result, face=face, **common_limits,
                )
            elif operation_type == "turning_od":
                finish_allowance_control = getattr(self, "turning_finish_allowance", None)
                finish_feed_control = getattr(self, "turning_finish_feed", None)
                finish_allowance = (
                    finish_allowance_control.value() if finish_allowance_control is not None else 0.0
                )
                finish_feed = finish_feed_control.value() if finish_feed_control is not None else turning_feed
                self.toolpath_result = generate_od_roughing_preview(
                    self.stock_result,
                    target_diameter_mm=self.turning_target_diameter.value(),
                    target_diameter_rear_mm=(
                        getattr(self, "turning_target_diameter_rear", self.turning_target_diameter).value()
                        if getattr(self, "turning_target_diameter_rear", None) is not None
                        else self.turning_target_diameter.value()
                    ),
                    radial_depth_per_pass_mm=self.turning_radial_step.value(),
                    finish_allowance_mm=finish_allowance,
                    finish_feed_rate_mm_min=finish_feed,
                    **common_limits,
                )
            else:
                raise ValueError(f"Неподдерживаемая токарная стратегия: {operation_type}")
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            if any(
                record.get("operation_type") not in {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}
                for record in self.operation_records
            ):
                raise ValueError(
                    "В проекте уже есть фрезерные операции. Смешанный проект "
                    "Mill/Lathe пока не поддерживается; создайте отдельный проект для точения."
                )
            result = self.toolpath_result
            if record_operation:
                turning_combo = getattr(self, "turning_form_tool_combo", None)
                turning_parameters = dict(self.capture_operation_parameters())
                turning_parameters["turning_tool_id"] = turning_tool_id
                record = make_operation_record(
                    operation_type=operation_type,
                    parameters=turning_parameters,
                    tool_id=turning_tool_id,
                    name=result.name,
                )
                self.operation_records.append(record)
                self.operation_count = len(self.operation_records)
                self.operation_toolpaths[record["id"]] = result
                self.refresh_operation_list(selected_id=record["id"])
            elif self.selected_operation_id in {
                item["id"] for item in self.operation_records
            }:
                self.operation_toolpaths[self.selected_operation_id] = result

            turning_simulation = MainWindow.refresh_stock_simulation_sequence(self)
            if turning_simulation is not None:
                turning_simulation_summary = (
                    f"Остаток после точения: снято "
                    f"{turning_simulation.removed_volume_mm3:.1f} мм³; "
                    f"осталось {turning_simulation.remaining_volume_mm3:.1f} мм³. "
                    "Показан осесимметричный профиль по сетке 0.5 мм. "
                    "Не проверяются столкновения; державка, револьвер, патрон и кулачки не моделируются.\n"
                    + (
                        "\n".join(turning_simulation.warnings) + "\n"
                        if turning_simulation.parting_gap_bands_mm else ""
                    )
                )
            else:
                turning_simulation_summary = (
                    "Профиль остатка недоступен: "
                    f"{self.turning_simulation_error or 'не все траектории рассчитаны'}\n"
                )

            self.refresh_scene(reset_camera=False)
            cut_length = sum(
                math.dist(move.start, move.end)
                for move in result.moves if move.motion == "cut"
            )
            turning_summary = (
                f"{result.name}\n"
                f"Проходы: {result.lane_count}\n"
                + (
                    f"Конус OD (Z− → Z+): {self.turning_target_diameter.value():.3f} → {self.turning_target_diameter_rear.value():.3f} мм\n"
                    if operation_type == "turning_od" and is_tapered_od_operation_record({"operation_type": operation_type, "parameters": self.capture_operation_parameters()}) else
                    f"Диаметр: {self.turning_target_diameter.value():.3f} мм\n"
                    if operation_type == "turning_od" else
                    f"Конус ID (вход → конец глубины): {self.turning_target_diameter.value():.3f} → {self.turning_target_diameter_rear.value():.3f} мм\nИсходное отверстие: {self.turning_initial_bore.value():.3f} мм\n"
                    if operation_type == "turning_id" and is_tapered_id_operation_record({"operation_type": operation_type, "parameters": self.capture_operation_parameters()}) else
                    f"Диаметр отверстия: {self.turning_target_diameter.value():.3f} мм\nИсходное отверстие: {self.turning_initial_bore.value():.3f} мм\n"
                    if operation_type == "turning_id" else
                    f"Канавки: {int(getattr(self, 'turning_groove_count', None).value()) if getattr(self, 'turning_groove_count', None) is not None else 1}; "
                    f"первая от переднего торца: {self.turning_groove_start.value():.3f} мм; "
                    f"ширина: {self.turning_groove_width.value():.3f} мм; "
                    f"межцентровый шаг: {getattr(self, 'turning_groove_pitch', None).value() if getattr(self, 'turning_groove_pitch', None) is not None else 8.0:.3f} мм; "
                    f"диаметр дна: {self.turning_target_diameter.value():.3f} мм\n"
                    if operation_type == "turning_grooving" else
                    f"Резьба ISO 60°: шаг {self.turning_thread_pitch.value():.3f} мм; длина {self.turning_thread_length.value():.3f} мм; расчётный диаметр впадин {self.turning_target_diameter.value() - 1.22687 * self.turning_thread_pitch.value():.3f} мм\n"
                    if operation_type == "turning_threading" else
                    f"Отрезка: отступ {self.turning_parting_start.value():.3f} мм; ширина {turning_tool.cutting_width_mm:.3f} мм; проход до осевой линии (preview only)\n"
                    if operation_type == "turning_parting" else
                    f"Сторона: {self.turning_face_combo.currentText()}\n"
                )
                + turning_simulation_summary
                + f"Длина резания: {cut_length:.1f} мм\n"
                + f"Оценка времени: {result.estimated_time_seconds / 60.0:.2f} мин\n\n"
                + "\n".join(result.warnings)
            )
            self.stock_summary.setText(turning_summary)
            self.file_label.setText(
                "Построен геометрический preview токарной операции. NC-код не сформирован."
            )
            self.refresh_project_tree()
        except Exception as exc:
            self.toolpath_result = None
            self.refresh_scene(reset_camera=False)
            QMessageBox.warning(self, "Ошибка расчёта точения", str(exc))

    def calculate_toolpath(self, record_operation=True):
        if MainWindow.block_assembly_preview_action(self, "расчёт CAM-траектории"):
            return
        if self.machine_type.currentData() == "lathe":
            self.calculate_turning_preview(record_operation=record_operation)
            return
        if self.stock_result is None:
            QMessageBox.information(
                self, "Нет заготовки", "Сначала рассчитайте заготовку."
            )
            return
        MainWindow.invalidate_collision_report(self, 
            "Фрезерная траектория пересчитывается. Проверку столкновений выполните повторно."
        )
        self.toolpath_result = None
        self.stock_simulation_result = None
        self.turning_simulation_result = None
        self.refresh_scene(reset_camera=False)
        if self.machine_type.currentData() != "mill":
            machine_label = (
                "токарного станка"
                if self.machine_type.currentData() == "lathe"
                else "станка Mill/Turn"
            )
            QMessageBox.warning(
                self,
                "Несовместимая операция",
                f"2.5D фрезерные стратегии пока недоступны для {machine_label}. "
                "Выберите фрезерный станок. Токарные и Mill/Turn стратегии "
                "будут добавлены отдельными модулями.",
            )
            return

        try:
            strategy = self.operation_strategy.currentData()
            common = {
                "total_depth_mm": self.total_depth.value(),
                "depth_per_pass_mm": self.depth_per_pass.value(),
                "feed_rate_mm_min": self.feed_rate.value(),
                "rapid_rate_mm_min": self.current_machine().rapid_rate_mm_min,
                "safe_clearance_mm": self.safe_clearance.value(),
            }
            if strategy == "facing":
                self.toolpath_result = generate_facing_toolpath(
                    self.stock_result, self.current_tool(),
                    stepover_percent=self.stepover.value(),
                    spindle_rpm=int(self.spindle_rpm.value()),
                    entry_mode=self.facing_entry_mode.currentData(), **common,
                )
            elif strategy == "pocket":
                self.toolpath_result = generate_rectangular_pocket_toolpath(
                    self.stock_result, self.current_tool(),
                    center_x_mm=self.feature_center_x.value(),
                    center_y_mm=self.feature_center_y.value(),
                    width_mm=self.pocket_width.value(),
                    height_mm=self.pocket_height.value(),
                    stepover_percent=self.stepover.value(),
                    entry_mode=self.pocket_entry_mode.currentData(), **common,
                )
            elif strategy == "contour":
                self.toolpath_result = generate_rectangular_contour_toolpath(
                    self.stock_result, self.current_tool(),
                    center_x_mm=self.feature_center_x.value(),
                    center_y_mm=self.feature_center_y.value(),
                    width_mm=self.pocket_width.value(),
                    height_mm=self.pocket_height.value(),
                    corner_radius_mm=self.contour_corner_radius.value(),
                    contour_mode=self.contour_mode.currentData(), **common,
                )
            elif strategy == "circular_pocket":
                self.toolpath_result = generate_circular_pocket_toolpath(
                    self.stock_result, self.current_tool(),
                    center_x_mm=self.feature_center_x.value(),
                    center_y_mm=self.feature_center_y.value(),
                    diameter_mm=self.circular_pocket_diameter.value(),
                    stepover_percent=self.stepover.value(),
                    entry_mode=self.circular_pocket_entry_mode.currentData(), **common,
                )
            elif strategy == "circular_contour":
                self.toolpath_result = generate_circular_contour_toolpath(
                    self.stock_result, self.current_tool(),
                    center_x_mm=self.feature_center_x.value(),
                    center_y_mm=self.feature_center_y.value(),
                    diameter_mm=self.circular_contour_diameter.value(),
                    contour_mode=self.circular_contour_mode.currentData(),
                    chord_tolerance_mm=self.circular_contour_chord_tolerance.value(),
                    entry_mode=self.circular_contour_entry_mode.currentData(),
                    **common,
                )
            elif strategy == "slot":
                self.toolpath_result = generate_linear_slot_toolpath(
                    self.stock_result, self.current_tool(),
                    start_x_mm=self.slot_start_x.value(),
                    start_y_mm=self.slot_start_y.value(),
                    end_x_mm=self.slot_end_x.value(),
                    end_y_mm=self.slot_end_y.value(), **common,
                )
            elif strategy == "roughing_3d":
                if self.mesh is None:
                    raise ValueError("Для 3D Z-level сначала загрузите CAD-модель.")
                self.toolpath_result = generate_3d_roughing_toolpath(
                    self.mesh,
                    self.stock_result,
                    self.current_tool(),
                    stepover_percent=self.stepover.value(),
                    depth_per_pass_mm=self.depth_per_pass.value(),
                    feed_rate_mm_min=self.feed_rate.value(),
                    rapid_rate_mm_min=self.current_machine().rapid_rate_mm_min,
                    safe_clearance_mm=self.safe_clearance.value(),
                    resolution_mm=self.roughing_resolution.value(),
                    stock_to_leave_mm=self.roughing_stock_to_leave.value(),
                )
            elif strategy == "drilling":
                peck_depth = (
                    self.drill_peck_depth.value()
                    if self.drill_peck_mode.currentData() is True
                    else None
                )
                pattern_mode = self.drill_pattern_mode.currentData()
                if pattern_mode == "circular":
                    self.toolpath_result = generate_circular_drilling_pattern_toolpath(
                        self.stock_result,
                        self.current_tool(),
                        center_x_mm=self.drill_circle_center_x.value(),
                        center_y_mm=self.drill_circle_center_y.value(),
                        circle_diameter_mm=self.drill_circle_diameter.value(),
                        hole_count=int(self.drill_hole_count.value()),
                        start_angle_deg=self.drill_start_angle.value(),
                        total_depth_mm=self.total_depth.value(),
                        peck_depth_mm=peck_depth,
                        feed_rate_mm_min=self.feed_rate.value(),
                        rapid_rate_mm_min=self.current_machine().rapid_rate_mm_min,
                        safe_clearance_mm=self.safe_clearance.value(),
                    )
                elif pattern_mode == "rectangular":
                    self.toolpath_result = generate_drilling_pattern_toolpath(
                        self.stock_result, self.current_tool(),
                        start_x_mm=self.drill_start_x.value(),
                        start_y_mm=self.drill_start_y.value(),
                        columns=int(self.drill_columns.value()),
                        rows=int(self.drill_rows.value()),
                        spacing_x_mm=self.drill_spacing_x.value(),
                        spacing_y_mm=self.drill_spacing_y.value(),
                        total_depth_mm=self.total_depth.value(),
                        peck_depth_mm=peck_depth,
                        feed_rate_mm_min=self.feed_rate.value(),
                        rapid_rate_mm_min=self.current_machine().rapid_rate_mm_min,
                        safe_clearance_mm=self.safe_clearance.value(),
                    )
                else:
                    raise ValueError("Неизвестная схема сверления.")
            else:
                raise ValueError(f"Неизвестная CAM-стратегия: {strategy!r}")
            validate_toolpath_result(
                self.toolpath_result,
                self.stock_result,
                self.current_tool(),
                self.current_machine(),
                safe_clearance_mm=self.safe_clearance.value(),
                spindle_rpm=int(self.spindle_rpm.value()),
            )
            self.refresh_scene(reset_camera=False)

            result = self.toolpath_result
            if record_operation:
                record = make_operation_record(
                    operation_type=strategy,
                    parameters=self.capture_operation_parameters(),
                    tool_id=self.tool_combo.currentData(),
                    name=result.name,
                )
                self.operation_records.append(record)
                self.operation_count = len(self.operation_records)
                self.operation_toolpaths[record["id"]] = result
                self.refresh_operation_list(selected_id=record["id"])
            elif self.selected_operation_id in {item["id"] for item in self.operation_records}:
                self.operation_toolpaths[self.selected_operation_id] = result
            self.refresh_stock_simulation_sequence()
            self.refresh_scene(reset_camera=False)
            self.refresh_project_tree()
            cutting_length = sum(
                math.dist(move.start, move.end)
                for move in result.moves
                if move.motion == "cut"
            )
            simulation_summary = (
                f"Остаток по высотной сетке: удалено ≈ "
                f"{self.stock_simulation_result.removed_volume_mm3:.1f} мм³; "
                f"сетка {len(self.stock_simulation_result.x_values_mm)} × "
                f"{len(self.stock_simulation_result.y_values_mm)} узлов."
                if self.stock_simulation_result is not None
                else (
                    "Высотная визуализация не построена. "
                    "Проверьте шаг сетки, глубину и габариты траектории сверления."
                    if strategy == "drilling"
                    else "Высотная визуализация недоступна для этих параметров."
                )
            )
            self.stock_summary.setText(
                f"{result.name}\n"
                f"Линий прохода: {result.lane_count}\n"
                f"Перекрытие: {result.stepover_mm:.3f} мм\n"
                f"Уровни Z: {len(result.pass_levels_mm)}\n"
                f"Длина резания: {cutting_length:.1f} мм\n"
                f"Оценка времени: {result.estimated_time_seconds / 60.0:.2f} мин\n"
                f"{simulation_summary}\n\n"
                "Траектория и остаток показаны в 3D. Это ограниченный preview; "
                "оснастка, корпус инструмента и кинематика станка не проверяются."
            )
            self.file_label.setText(
                (
                    "3D Z-level preview рассчитан по дискретной верхней огибающей. "
                    "NC-экспорт для этой стратегии заблокирован."
                )
                if strategy == "roughing_3d"
                else (
                    "2.5D траектория рассчитана для предварительного просмотра. "
                    "Проверьте геометрию, зажимы и режимы; G-code не сформирован."
                )
            )
        except Exception as exc:
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            self.refresh_scene(reset_camera=False)
            QMessageBox.critical(self, "Ошибка расчёта траектории", str(exc))

    def export_fanuc_turning_nc(self):
        if MainWindow.block_assembly_preview_action(self, "токарный NC-экспорт"):
            return
        if self.post_profile_combo.currentData() != "fanuc_turning":
            QMessageBox.warning(
                self,
                "Профиль FANUC не выбран",
                "Выберите профиль «FANUC — точение» для токарного NC preview.",
            )
            return
        if self.stock_result is None or self.stock_result.kind != "cylinder":
            QMessageBox.information(
                self, "Нет цилиндрической заготовки",
                "Сначала рассчитайте цилиндрическую заготовку для токарного станка.",
            )
            return
        index = self.selected_operation_index()
        if index is None:
            QMessageBox.information(
                self, "Операция не выбрана",
                "Выберите рассчитанную токарную операцию в истории.",
            )
            return
        record = self.operation_records[index]
        supported_types = {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading"}
        if record.get("operation_type") not in supported_types:
            QMessageBox.warning(
                self, "Неподдерживаемая операция",
                "Токарный FANUC preview поддерживает OD, торцевание, ограниченное ID, канавки G75 и отдельную наружную резьбу G76. Отрезка доступна только в геометрическом preview и намеренно исключена из NC-экспорта.",
            )
            return

        all_same_tool = (
            len(self.operation_records) > 1
            and all(item.get("operation_type") in supported_types and item.get("operation_type") != "turning_threading" for item in self.operation_records)
            and len({item.get("tool_id") for item in self.operation_records}) == 1
        )
        sequence_records = self.operation_records if all_same_tool else [record]
        has_tapered_od = any(is_tapered_od_operation_record(item) for item in sequence_records)
        has_tapered_id = any(is_tapered_id_operation_record(item) for item in sequence_records)
        if has_tapered_id:
            QMessageBox.warning(
                self,
                "Коническое ID — NC недоступен",
                "Коническое растачивание содержит диагональные XZ-проходы. Текущий общий FANUC turning post допускает такую интерполяцию только для наружного OD; экспорт ID заблокирован до отдельной реализации и проверки постпроцессора.",
            )
            return
        if has_tapered_od:
            confirmation = QMessageBox.question(
                self,
                "Подтвердить предварительный NC для конуса",
                "Траектория содержит линейные диагональные XZ-проходы. ZENTRIX сформирует "
                "каждый такой рез одним блоком G01 X... Z... F... в плоскости G18. "
                "Это общий предварительный FANUC-диалект: он не проверен для конкретной "
                "стойки, модели станка, инструмента, корректора, патрона или кулачков. "
                "Сохраняйте файл только для независимой проверки в симуляторе конкретного ЧПУ. "
                "Продолжить?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirmation != QMessageBox.StandardButton.Yes:
                return

        try:
            available_tools = self.available_turning_tools()
            turning_tool = available_tools.get(record.get("tool_id"))
            if turning_tool is None:
                raise ValueError("Токарный инструмент операции отсутствует в библиотеке проекта.")
            turning_tool.validate()
            origin = get_wcs_origin(
                self.stock_result,
                mode=self.wcs_mode.currentData(),
            )
            steps = []
            for sequence_record in sequence_records:
                operation_type = sequence_record.get("operation_type")
                if operation_type not in supported_types:
                    raise ValueError("В последовательности обнаружена неподдерживаемая токарная операция.")
                if sequence_record.get("tool_id") != record.get("tool_id"):
                    raise ValueError("Для последовательности требуется один общий токарный инструмент.")
                toolpath = self.operation_toolpaths.get(sequence_record["id"])
                if toolpath is None:
                    raise ValueError(
                        f"Для операции «{sequence_record.get('name', operation_type)}» "
                        "не найдена рассчитанная траектория."
                    )
                operation_tool = available_tools.get(sequence_record.get("tool_id"))
                if operation_tool is None:
                    raise ValueError("Токарный инструмент операции отсутствует в библиотеке проекта.")
                operation_tool.validate()
                spindle_rpm = int(sequence_record["parameters"]["spindle_rpm"])
                cut_moves = [move for move in toolpath.moves if move.motion == "cut"]
                if not cut_moves:
                    raise ValueError("В траектории нет движений резания.")
                for move in cut_moves:
                    validate_turning_tool_limits(
                        operation_tool,
                        spindle_rpm=spindle_rpm,
                        feed_rate_mm_min=move.feed_rate_mm_min,
                    )
                operation_parameters = sequence_record.get("parameters", {})
                if operation_type == "turning_grooving":
                    validate_grooving_tool(operation_tool, groove_width_mm=float(operation_parameters["groove_width_mm"]))
                elif operation_type == "turning_threading":
                    validate_threading_tool(
                        operation_tool,
                        thread_pitch_mm=float(operation_parameters["thread_pitch_mm"]),
                    )
                config = FanucTurningPostConfig(
                    operation_mode=operation_type,
                    program_number=int(self.nc_program_number.value()),
                    tool_number=int(self.nc_tool_number.value()),
                    geometry_offset_number=int(self.turning_offset_number.value()),
                    spindle_rpm=spindle_rpm,
                    work_offset="G54",
                    initial_bore_diameter_mm=(
                        float(operation_parameters["initial_bore_diameter_mm"])
                        if operation_type == "turning_id" else None
                    ),
                    groove_start_from_front_mm=(
                        float(operation_parameters["groove_start_from_front_mm"])
                        if operation_type == "turning_grooving" else None
                    ),
                    groove_width_mm=(
                        float(operation_parameters["groove_width_mm"])
                        if operation_type == "turning_grooving" else None
                    ),
                    groove_count=(
                        int(operation_parameters.get("groove_count", 1))
                        if operation_type == "turning_grooving" else 1
                    ),
                    groove_pitch_mm=(
                        float(operation_parameters.get("groove_pitch_mm", operation_parameters["groove_width_mm"]))
                        if operation_type == "turning_grooving" else None
                    ),
                    grooving_insert_width_mm=(
                        float(operation_tool.cutting_width_mm)
                        if operation_type == "turning_grooving" else None
                    ),
                    g75_input_increment_mm=(
                        operation_parameters.get("g75_input_increment_mm")
                        if operation_type == "turning_grooving" else None
                    ),
                    g75_return_mm=(
                        float(operation_parameters.get("g75_return_mm", 0.5))
                        if operation_type == "turning_grooving" else 0.5
                    ),
                    thread_major_diameter_mm=(
                        float(operation_parameters["target_diameter_mm"])
                        if operation_type == "turning_threading" else None
                    ),
                    thread_pitch_mm=(
                        float(operation_parameters["thread_pitch_mm"])
                        if operation_type == "turning_threading" else None
                    ),
                    thread_length_mm=(
                        float(operation_parameters["thread_length_mm"])
                        if operation_type == "turning_threading" else None
                    ),
                    thread_min_cut_depth_mm=(
                        float(operation_parameters.get("thread_min_cut_depth_mm", 0.05))
                        if operation_type == "turning_threading" else 0.05
                    ),
                    g76_input_increment_mm=(
                        operation_parameters.get("g76_input_increment_mm")
                        if operation_type == "turning_threading" else None
                    ),
                    thread_finishing_passes=(
                        int(operation_parameters.get("thread_finishing_passes", 2))
                        if operation_type == "turning_threading" else 2
                    ),
                )
                steps.append((toolpath, config))

            if len(steps) > 1:
                program = generate_fanuc_turning_sequence_program(
                    steps, self.current_machine(), self.stock_result, origin,
                )
            else:
                program = generate_fanuc_turning_program(
                    steps[0][0],
                    self.current_machine(),
                    self.stock_result,
                    origin,
                    steps[0][1],
                )
            suffix = (
                "_fanuc_turning_sequence_preview.nc"
                if len(steps) > 1 else "_fanuc_turning_preview.nc"
            )
            default_name = (
                f"{Path(self.part_path).stem}{suffix}"
                if self.part_path else f"zentrix{suffix}"
            )
            filename, _ = QFileDialog.getSaveFileName(
                self,
                "Сохранить FANUC Turning NC — предварительная программа",
                str(Path.home() / default_name),
                "FANUC NC (*.nc);;TAP (*.tap);;Text (*.txt)",
            )
            if not filename:
                return
            output = write_fanuc_program(filename, program)
            self.file_label.setText(
                f"Токарный NC preview сохранён: {output.name}"
            )
            if len(steps) > 1:
                sequence_notice = (
                    f"Создана последовательность из {len(steps)} токарных операций "
                    "с одним инструментом и общим корректором. Межоперационные "
                    "переходы отводят инструмент ниже переднего торца и наружу "
                    "габарита заготовки; патрон и кулачки не моделируются. "
                )
            else:
                sequence_notice = (
                    "Создан общий FANUC 2-осевой preview для одной токарной операции. "
                    "X выведен в диаметрах, Z — относительно G54. "
                    "Для ID используется введённый исходный диаметр отверстия. "
                    + (
                        "Каждая наружная канавка выведена отдельным G75-циклом; "
                        "адрес P рассчитан по выбранному шагу ввода CNC. "
                        if record.get("operation_type") == "turning_grooving" else
                        "Выведен общий двухстрочный G76 для метрической наружной резьбы 60°; P/Q и диалект требуют проверки по руководству конкретного ЧПУ. "
                        if record.get("operation_type") == "turning_threading" else ""
                    )
                )
                if len(self.operation_records) > 1:
                    sequence_notice += (
                        "В файл включена только выбранная операция; остальные операции "
                        "проекта не включены. Общая последовательность пока допускает "
                        "только один физический токарный инструмент и общий корректор. "
                    )
            if has_tapered_od:
                sequence_notice += (
                    "Конические проходы выведены совместной линейной интерполяцией G01 X/Z "
                    "после отдельного подтверждения. Этот диалект не проверен на конкретном ЧПУ. "
                )
            QMessageBox.warning(
                self,
                "Токарный NC — только предварительный просмотр",
                sequence_notice
                + "Код НЕ проверен на конкретном станке и не разрешён для запуска. "
                f"Инструмент: {turning_tool.name}; ориентация {turning_tool.orientation_code}; "
                "проверьте T/корректор, направление шпинделя, патрон, кулачки, заднюю бабку, G54 "
                "и все безопасные перемещения в симуляторе конкретного ЧПУ. "
                "В программе оставлена остановка M00.",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка токарного FANUC preview", str(exc))

    def export_fanuc_nc(self):
        if MainWindow.block_assembly_preview_action(self, "NC-экспорт"):
            return
        if any(
            isinstance(record, dict) and record.get("operation_type") == "roughing_3d"
            for record in getattr(self, "operation_records", [])
        ):
            QMessageBox.warning(
                self,
                "3D Z-level NC недоступен",
                "3D Z-level построен по дискретной верхней огибающей и пока остаётся preview-only. "
                "FANUC NC-экспорт для списка с этой стратегией заблокирован.",
            )
            return
        if self.machine_type.currentData() == "lathe":
            self.export_fanuc_turning_nc()
            return
        if self.machine_type.currentData() != "mill":
            QMessageBox.warning(
                self,
                "Неподдерживаемый тип станка",
                "Первая версия NC-экспорта предназначена только для 3-осевого "
                "фрезерования. Точение и Mill/Turn будут подключены отдельными постами.",
            )
            return
        if self.post_profile_combo.currentData() != "fanuc_milling":
            QMessageBox.warning(
                self,
                "Профиль FANUC не выбран",
                "Выберите именно профиль «FANUC — фрезерование». "
                "Пост Doosan VMC и остальные профили пока доступны только в каталоге.",
            )
            return
        if self.stock_result is None or not self.operation_records:
            QMessageBox.information(
                self,
                "Нет операций",
                "Сначала рассчитайте заготовку и создайте CAM-операции.",
            )
            return

        try:
            ordered_tool_ids = list(dict.fromkeys(
                operation.get("tool_id") for operation in self.operation_records
            ))
            tool_offsets = {}
            next_tool_number = int(self.nc_tool_number.value())
            next_length_offset = int(self.nc_length_offset.value())
            for index, tool_id in enumerate(ordered_tool_ids):
                tool = self.available_tools().get(tool_id)
                if tool is None:
                    raise ValueError(f"Инструмент {tool_id!r} отсутствует в библиотеке.")
                tool_number, accepted = QInputDialog.getInt(
                    self,
                    "Назначение инструмента FANUC",
                    f"{tool.name}\nВведите номер инструмента T:",
                    next_tool_number + index,
                    1, 999, 1,
                )
                if not accepted:
                    return
                length_offset, accepted = QInputDialog.getInt(
                    self,
                    "Корректор длины FANUC",
                    f"{tool.name}\nВведите номер корректора длины H:",
                    next_length_offset + index,
                    1, 999, 1,
                )
                if not accepted:
                    return
                tool_offsets[tool_id] = (tool_number, length_offset)

            origin = get_wcs_origin(
                self.stock_result,
                mode=self.wcs_mode.currentData(),
            )
            program = generate_fanuc_sequence_program(
                self.operation_records,
                self.operation_toolpaths,
                self.available_tools(),
                self.current_machine(),
                self.stock_result,
                origin,
                tool_offsets,
                program_number=int(self.nc_program_number.value()),
                work_offset="G54",
            )
            default_name = (
                f"{Path(self.part_path).stem}_fanuc_preview.nc"
                if self.part_path
                else "zentrix_fanuc_preview.nc"
            )
            filename, _ = QFileDialog.getSaveFileName(
                self,
                "Сохранить FANUC NC — предварительная программа",
                str(Path.home() / default_name),
                "FANUC NC (*.nc);;TAP (*.tap);;Text (*.txt)",
            )
            if not filename:
                return
            output = write_fanuc_program(filename, program)
            self.file_label.setText(
                f"Общая последовательность из {len(self.operation_records)} операций сохранена: {output.name}"
            )
            QMessageBox.warning(
                self,
                "NC-файл сформирован — только предварительный просмотр",
                "Файл создан собственным генератором ZENTRIX. Он НЕ проверен "
                "для конкретной модели станка и не разрешён для запуска.\n\n"
                "Последовательность поддерживает отдельные T/H и обороты для каждого инструмента. "
                "Перед запуском проверьте таблицу инструмента, корректора, безопасные позиции и смену инструмента.\n\n"
                "До применения необходимо проверить кинематику, G54, T/H, "
                "безопасные позиции, M-коды и пределы станка в симуляторе "
                "конкретного ЧПУ. В программе оставлена остановка M00 для проверки.",
            )
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Ошибка формирования FANUC NC",
                str(exc),
            )

    def update_wcs(self):
        if self.stock_result is None:
            return
        self.wcs_origin = get_wcs_origin(
            self.stock_result,
            mode=self.wcs_mode.currentData(),
        )
        self.refresh_scene(reset_camera=False)

    def load_nc_backplot(self):
        """Load a text NC file and overlay its parsed moves in the current WCS."""
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть NC для backplot",
            str(Path(self.nc_backplot_file).parent)
            if self.nc_backplot_file else str(Path.home()),
            "NC files (*.nc *.tap *.txt);;All files (*.*)",
        )
        if not filename:
            return
        try:
            content = Path(filename).read_text(encoding="utf-8-sig")
            result = parse_zentrix_fanuc_program(content)
            offset = getattr(self, "wcs_origin", None) or (0.0, 0.0, 0.0)
            translated_moves = tuple(
                replace(
                    move,
                    start=tuple(move.start[axis] + float(offset[axis]) for axis in range(3)),
                    end=tuple(move.end[axis] + float(offset[axis]) for axis in range(3)),
                )
                for move in result.toolpath.moves
            )
            display_toolpath = replace(result.toolpath, moves=translated_moves)
            self.nc_backplot_result = replace(result, toolpath=display_toolpath)
            self.nc_backplot_file = Path(filename)
            self.refresh_scene(reset_camera=False)
            if result.dialect == "turning":
                has_g75 = any("G75:" in warning for warning in result.toolpath.warnings)
                has_g76 = any("G76:" in warning for warning in result.toolpath.warnings)
                cycle_notes = []
                if has_g75:
                    cycle_notes.append("G75 показан радиальной огибающей; P-peck и R-отвод не моделируются.")
                if has_g76:
                    cycle_notes.append(
                        "G76 показан радиальным входом и осевой огибающей диаметра впадин; "
                        "винтовая линия, проходы и отвод не моделируются."
                    )
                if not cycle_notes:
                    cycle_notes.append("Циклы G75/G76 не найдены; другие токарные циклы не поддерживаются.")
                self.file_label.setText(
                    f"Токарный FANUC backplot O{result.program_number:04d}: "
                    f"{self.nc_backplot_file.name}; X отображён как радиус X/2, "
                    f"движений {len(result.toolpath.moves)}. {' '.join(cycle_notes)} "
                    "Это ограниченный preview, не симуляция станка."
                )
            else:
                cycles = ", ".join(result.drilling_cycles) if result.drilling_cycles else "нет"
                self.file_label.setText(
                    f"Фрезерный FANUC backplot O{result.program_number:04d}: "
                    f"{self.nc_backplot_file.name}; движений {len(result.toolpath.moves)}, "
                    f"отверстий {result.drilled_hole_count}, циклы {cycles}. "
                    "Это ограниченный preview, не симуляция станка."
                )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "NC не поддерживается backplot-парсером",
                str(exc),
            )

    def clear_nc_backplot(self):
        """Remove the independently loaded NC overlay from the 3D viewport."""
        self.nc_backplot_result = None
        self.nc_backplot_file = None
        self.refresh_scene(reset_camera=False)
        self.file_label.setText("NC backplot очищен.")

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
                opacity=0.18,
                show_edges=True,
                line_width=1,
            )

        if self.stock_simulation_result is not None:
            self.plotter.add_mesh(
                self.stock_simulation_result.surface,
                color="#4aa987",
                opacity=0.96,
                show_edges=False,
                smooth_shading=False,
            )

        if self.turning_simulation_result is not None:
            self.plotter.add_mesh(
                self.turning_simulation_result.mesh,
                color="#4aa987",
                opacity=0.94,
                show_edges=False,
                smooth_shading=True,
            )

        for obstacle in self.mesh_obstacles:
            self.plotter.add_mesh(
                obstacle.geometry,
                color="#b58be8",
                opacity=0.38,
                show_edges=True,
                edge_color="#d5b9ff",
                line_width=1,
            )

        for fixture in self.fixture_boxes:
            fixture_mesh = pv.Cube(bounds=fixture.bounds)
            self.plotter.add_mesh(
                fixture_mesh,
                color="#e45f62",
                opacity=0.42,
                show_edges=True,
                line_width=2,
            )

        if self.nc_backplot_result is not None:
            backplot_rapid = path_polydata(self.nc_backplot_result.toolpath, "rapid")
            backplot_cut = path_polydata(self.nc_backplot_result.toolpath, "cut")
            if backplot_rapid is not None:
                self.plotter.add_mesh(
                    backplot_rapid,
                    color="#b58be8",
                    line_width=2,
                    render_lines_as_tubes=True,
                )
            if backplot_cut is not None:
                self.plotter.add_mesh(
                    backplot_cut,
                    color="#ff6f91",
                    line_width=3,
                    render_lines_as_tubes=True,
                )

        if self.toolpath_result is not None:
            rapid = path_polydata(self.toolpath_result, "rapid")
            cutting = path_polydata(self.toolpath_result, "cut")
            if rapid is not None:
                self.plotter.add_mesh(
                    rapid,
                    color="#e5a34b",
                    line_width=2,
                    render_lines_as_tubes=True,
                )
            if cutting is not None:
                self.plotter.add_mesh(
                    cutting,
                    color="#65d59a",
                    line_width=3,
                    render_lines_as_tubes=True,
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

            origin = pv.Sphere(radius=axis_length * 0.035, center=self.wcs_origin)
            self.plotter.add_mesh(origin, color="#ffffff", lighting=False)

        if reset_camera:
            self.plotter.reset_camera()
        MainWindow.update_autodesk_post_availability(self)

    def capture_operation_parameters(self):
        """Capture every UI parameter needed to restore one CAM operation."""
        if self.machine_type.currentData() == "lathe":
            parameters = {
                "target_diameter_mm": self.turning_target_diameter.value(),
                "radial_depth_per_pass_mm": self.turning_radial_step.value(),
                "initial_bore_diameter_mm": self.turning_initial_bore.value(),
                "bore_depth_mm": self.turning_bore_depth.value(),
                "groove_start_from_front_mm": (
                    self.turning_groove_start.value()
                    if getattr(self, "turning_groove_start", None) is not None else 10.0
                ),
                "groove_width_mm": (
                    self.turning_groove_width.value()
                    if getattr(self, "turning_groove_width", None) is not None else 3.0
                ),
                "feed_rate_mm_min": self.turning_feed.value(),
                "spindle_rpm": int(self.turning_rpm.value()),
                "safe_clearance_mm": self.turning_clearance.value(),
                "turning_strategy": (
                    self.turning_strategy_combo.currentData()
                    if getattr(self, "turning_strategy_combo", None) is not None
                    else "turning_od"
                ),
                "turning_face": (
                    self.turning_face_combo.currentData()
                    if getattr(self, "turning_face_combo", None) is not None
                    else "front"
                ),
                "turning_tool_id": (
                    self.turning_form_tool_combo.currentData()
                    if getattr(self, "turning_form_tool_combo", None) is not None
                    else "turn_cnmg_right"
                ),
            }
            if parameters["turning_strategy"] in {"turning_od", "turning_id"}:
                rear_control = getattr(self, "turning_target_diameter_rear", None)
                parameters["target_diameter_rear_mm"] = (
                    rear_control.value() if rear_control is not None else parameters["target_diameter_mm"]
                )
            if parameters["turning_strategy"] in {"turning_od", "turning_id"}:
                finish_allowance_control = getattr(self, "turning_finish_allowance", None)
                finish_feed_control = getattr(self, "turning_finish_feed", None)
                parameters["finish_allowance_mm"] = (
                    finish_allowance_control.value() if finish_allowance_control is not None else 0.0
                )
                parameters["finish_feed_rate_mm_min"] = (
                    finish_feed_control.value() if finish_feed_control is not None else parameters["feed_rate_mm_min"]
                )
            if parameters["turning_strategy"] == "turning_grooving":
                count_control = getattr(self, "turning_groove_count", None)
                pitch_control = getattr(self, "turning_groove_pitch", None)
                parameters["groove_count"] = int(count_control.value()) if count_control is not None else 1
                parameters["groove_pitch_mm"] = pitch_control.value() if pitch_control is not None else 8.0
                increment_combo = getattr(self, "turning_g75_input_increment", None)
                increment = increment_combo.currentData() if increment_combo is not None else None
                if increment is not None:
                    parameters["g75_input_increment_mm"] = float(increment)
                return_spin = getattr(self, "turning_g75_return", None)
                parameters["g75_return_mm"] = return_spin.value() if return_spin is not None else 0.5
            if parameters["turning_strategy"] == "turning_parting":
                parameters["parting_start_from_front_mm"] = getattr(self, "turning_parting_start").value()
                tool_catalog_getter = getattr(self, "available_turning_tools", None)
                tool_catalog = tool_catalog_getter() if callable(tool_catalog_getter) else TURNING_TOOL_LIBRARY
                selected_parting_tool = tool_catalog.get(parameters["turning_tool_id"])
                if selected_parting_tool is None or selected_parting_tool.insert_shape != "PARTING":
                    raise ValueError("Для отрезки выберите отдельную PARTING-пластину.")
                parameters["parting_width_mm"] = float(selected_parting_tool.cutting_width_mm)
            if parameters["turning_strategy"] == "turning_threading":
                parameters["thread_pitch_mm"] = getattr(self, "turning_thread_pitch").value()
                parameters["thread_length_mm"] = getattr(self, "turning_thread_length").value()
                parameters["thread_min_cut_depth_mm"] = getattr(self, "turning_thread_min_depth").value()
                parameters["thread_finishing_passes"] = int(getattr(self, "turning_thread_finishing_passes").value())
                g76_combo = getattr(self, "turning_g76_input_increment", None)
                increment = g76_combo.currentData() if g76_combo is not None else None
                if increment is not None:
                    parameters["g76_input_increment_mm"] = float(increment)
            return parameters
        parameters = {
            "stepover_percent": self.stepover.value(),
            "total_depth_mm": self.total_depth.value(),
            "depth_per_pass_mm": self.depth_per_pass.value(),
            "feed_rate_mm_min": self.feed_rate.value(),
            "spindle_rpm": int(self.spindle_rpm.value()),
            "safe_clearance_mm": self.safe_clearance.value(),
            "center_x_mm": self.feature_center_x.value(),
            "center_y_mm": self.feature_center_y.value(),
            "width_mm": self.pocket_width.value(),
            "height_mm": self.pocket_height.value(),
            "circular_pocket_diameter_mm": self.circular_pocket_diameter.value(),
            "contour_mode": self.contour_mode.currentData(),
            "pocket_entry_mode": self.pocket_entry_mode.currentData(),
            "circular_pocket_entry_mode": self.circular_pocket_entry_mode.currentData(),
            "facing_entry_mode": self.facing_entry_mode.currentData(),
            "contour_corner_radius_mm": self.contour_corner_radius.value(),
            "slot_start_x_mm": self.slot_start_x.value(),
            "slot_start_y_mm": self.slot_start_y.value(),
            "slot_end_x_mm": self.slot_end_x.value(),
            "slot_end_y_mm": self.slot_end_y.value(),
            "drill_start_x_mm": self.drill_start_x.value(),
            "drill_start_y_mm": self.drill_start_y.value(),
            "drill_pattern_mode": self.drill_pattern_mode.currentData() or "rectangular",
            "drill_circle_center_x_mm": self.drill_circle_center_x.value(),
            "drill_circle_center_y_mm": self.drill_circle_center_y.value(),
            "drill_circle_diameter_mm": self.drill_circle_diameter.value(),
            "drill_hole_count": int(self.drill_hole_count.value()),
            "drill_start_angle_deg": self.drill_start_angle.value(),
            "drill_peck_enabled": self.drill_peck_mode.currentData() is True,
            "drill_columns": int(self.drill_columns.value()),
            "drill_rows": int(self.drill_rows.value()),
            "drill_spacing_x_mm": self.drill_spacing_x.value(),
            "drill_spacing_y_mm": self.drill_spacing_y.value(),
            "drill_peck_depth_mm": self.drill_peck_depth.value(),
        }
        circular_contour_diameter = getattr(self, "circular_contour_diameter", None)
        circular_contour_mode = getattr(self, "circular_contour_mode", None)
        circular_contour_chord = getattr(self, "circular_contour_chord_tolerance", None)
        circular_contour_entry = getattr(self, "circular_contour_entry_mode", None)
        if circular_contour_diameter is not None:
            parameters["circular_contour_diameter_mm"] = circular_contour_diameter.value()
        if circular_contour_mode is not None:
            parameters["circular_contour_mode"] = circular_contour_mode.currentData()
        if circular_contour_chord is not None:
            parameters["circular_contour_chord_tolerance_mm"] = circular_contour_chord.value()
        if circular_contour_entry is not None:
            parameters["circular_contour_entry_mode"] = circular_contour_entry.currentData()
        if self.operation_strategy.currentData() == "drilling":
            parameters["drill_point_angle_deg"] = self.drill_point_angle.value()
        if self.operation_strategy.currentData() == "roughing_3d":
            parameters["roughing_resolution_mm"] = self.roughing_resolution.value()
            parameters["roughing_stock_to_leave_mm"] = self.roughing_stock_to_leave.value()
        return parameters

    def apply_operation_parameters(self, operation):
        """Restore strategy, tool and parameter values from a saved record."""
        operation_type = operation["operation_type"]
        if operation_type in {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}:
            parameters = operation.get("parameters", {})
            controls = {
                "target_diameter_mm": self.turning_target_diameter,
                "target_diameter_rear_mm": getattr(self, "turning_target_diameter_rear", None),
                "radial_depth_per_pass_mm": self.turning_radial_step,
                "finish_allowance_mm": getattr(self, "turning_finish_allowance", None),
                "finish_feed_rate_mm_min": getattr(self, "turning_finish_feed", None),
                "initial_bore_diameter_mm": self.turning_initial_bore,
                "bore_depth_mm": self.turning_bore_depth,
                "feed_rate_mm_min": self.turning_feed,
                "spindle_rpm": self.turning_rpm,
                "safe_clearance_mm": self.turning_clearance,
                "parting_start_from_front_mm": getattr(self, "turning_parting_start", None),
            }
            turning_defaults = {
                "target_diameter_mm": 30.0,
                "radial_depth_per_pass_mm": 0.5,
                "finish_allowance_mm": 0.0,
                "finish_feed_rate_mm_min": 120.0,
                "initial_bore_diameter_mm": 14.0,
                "bore_depth_mm": 20.0,
                "groove_start_from_front_mm": 10.0,
                "groove_width_mm": 3.0,
                "groove_count": 1,
                "groove_pitch_mm": 8.0,
                "g75_return_mm": 0.5,
                "thread_pitch_mm": 1.5,
                "thread_length_mm": 20.0,
                "thread_min_cut_depth_mm": 0.05,
                "thread_finishing_passes": 2,
                "parting_start_from_front_mm": 15.0,
                "feed_rate_mm_min": 200.0,
                "spindle_rpm": 1000,
                "safe_clearance_mm": 5.0,
            }
            for key, control in controls.items():
                if control is not None:
                    if key == "target_diameter_rear_mm":
                        value = parameters.get(key, parameters.get("target_diameter_mm", turning_defaults["target_diameter_mm"]))
                    else:
                        value = parameters.get(key, turning_defaults[key])
                    control.setValue(value)
            for key, attribute in (
                ("groove_start_from_front_mm", "turning_groove_start"),
                ("groove_width_mm", "turning_groove_width"),
                ("groove_count", "turning_groove_count"),
                ("groove_pitch_mm", "turning_groove_pitch"),
                ("g75_return_mm", "turning_g75_return"),
            ):
                control = getattr(self, attribute, None)
                if control is not None:
                    control.setValue(parameters.get(key, turning_defaults[key]))
            for key, attribute in (
                ("thread_pitch_mm", "turning_thread_pitch"),
                ("thread_length_mm", "turning_thread_length"),
                ("thread_min_cut_depth_mm", "turning_thread_min_depth"),
                ("thread_finishing_passes", "turning_thread_finishing_passes"),
            ):
                control = getattr(self, attribute, None)
                if control is not None:
                    control.setValue(parameters.get(key, turning_defaults[key]))
            g76_combo = getattr(self, "turning_g76_input_increment", None)
            if g76_combo is not None:
                value = parameters.get("g76_input_increment_mm")
                index = g76_combo.findData(value)
                g76_combo.setCurrentIndex(index if index >= 0 else 0)
            increment_combo = getattr(self, "turning_g75_input_increment", None)
            if increment_combo is not None:
                increment = parameters.get("g75_input_increment_mm")
                increment_index = increment_combo.findData(increment)
                increment_combo.setCurrentIndex(increment_index if increment_index >= 0 else 0)
            strategy_combo = getattr(self, "turning_strategy_combo", None)
            if strategy_combo is not None:
                strategy_index = strategy_combo.findData(operation_type)
                if strategy_index >= 0:
                    strategy_combo.setCurrentIndex(strategy_index)
            face_combo = getattr(self, "turning_face_combo", None)
            if face_combo is not None:
                face_index = face_combo.findData(parameters.get("turning_face", "front"))
                if face_index >= 0:
                    face_combo.setCurrentIndex(face_index)
            turning_tool_id = operation.get("tool_id") or parameters.get("turning_tool_id")
            if turning_tool_id == TURNING_PREVIEW_TOOL_ID:
                turning_tool_id = "turn_cnmg_right"
            refresh_turning_tools = getattr(self, "refresh_turning_tool_combo", None)
            if callable(refresh_turning_tools):
                refresh_turning_tools(turning_tool_id)
            return
        strategy_index = self.operation_strategy.findData(operation_type)
        if strategy_index >= 0:
            self.operation_strategy.setCurrentIndex(strategy_index)
        tool_index = self.tool_combo.findData(operation.get("tool_id", "em10"))
        if tool_index >= 0:
            self.tool_combo.setCurrentIndex(tool_index)
        parameters = operation.get("parameters", {})
        controls = {
            "stepover_percent": self.stepover,
            "total_depth_mm": self.total_depth,
            "depth_per_pass_mm": self.depth_per_pass,
            "feed_rate_mm_min": self.feed_rate,
            "spindle_rpm": self.spindle_rpm,
            "safe_clearance_mm": self.safe_clearance,
            "center_x_mm": self.feature_center_x,
            "center_y_mm": self.feature_center_y,
            "width_mm": self.pocket_width,
            "height_mm": self.pocket_height,
            "circular_pocket_diameter_mm": self.circular_pocket_diameter,
            "circular_contour_diameter_mm": getattr(self, "circular_contour_diameter", None),
            "circular_contour_chord_tolerance_mm": getattr(self, "circular_contour_chord_tolerance", None),
            "contour_corner_radius_mm": self.contour_corner_radius,
            "slot_start_x_mm": self.slot_start_x,
            "slot_start_y_mm": self.slot_start_y,
            "slot_end_x_mm": self.slot_end_x,
            "slot_end_y_mm": self.slot_end_y,
            "drill_start_x_mm": self.drill_start_x,
            "drill_start_y_mm": self.drill_start_y,
            "drill_circle_center_x_mm": getattr(self, "drill_circle_center_x", None),
            "drill_circle_center_y_mm": getattr(self, "drill_circle_center_y", None),
            "drill_circle_diameter_mm": getattr(self, "drill_circle_diameter", None),
            "drill_hole_count": getattr(self, "drill_hole_count", None),
            "drill_start_angle_deg": getattr(self, "drill_start_angle", None),
            "drill_columns": self.drill_columns,
            "drill_rows": self.drill_rows,
            "drill_spacing_x_mm": self.drill_spacing_x,
            "drill_spacing_y_mm": self.drill_spacing_y,
            "drill_peck_depth_mm": self.drill_peck_depth,
            "drill_point_angle_deg": self.drill_point_angle,
            "roughing_resolution_mm": getattr(self, "roughing_resolution", None),
            "roughing_stock_to_leave_mm": getattr(self, "roughing_stock_to_leave", None),
        }
        milling_defaults = {
            "stepover_percent": 40.0,
            "total_depth_mm": 0.5,
            "depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 500.0,
            "spindle_rpm": 1000,
            "safe_clearance_mm": 5.0,
            "center_x_mm": 0.0,
            "center_y_mm": 0.0,
            "width_mm": 30.0,
            "height_mm": 20.0,
            "circular_pocket_diameter_mm": 20.0,
            "circular_contour_diameter_mm": 30.0,
            "circular_contour_chord_tolerance_mm": 0.05,
            "contour_corner_radius_mm": 3.0,
            "slot_start_x_mm": -5.0,
            "slot_start_y_mm": 0.0,
            "slot_end_x_mm": 5.0,
            "slot_end_y_mm": 0.0,
            "drill_start_x_mm": -5.0,
            "drill_start_y_mm": 0.0,
            "drill_circle_center_x_mm": 0.0,
            "drill_circle_center_y_mm": 0.0,
            "drill_circle_diameter_mm": 18.0,
            "drill_hole_count": 4,
            "drill_start_angle_deg": 0.0,
            "drill_columns": 2,
            "drill_rows": 2,
            "drill_spacing_x_mm": 20.0,
            "drill_spacing_y_mm": 20.0,
            "drill_peck_depth_mm": 2.0,
            "drill_point_angle_deg": 118.0,
            "roughing_resolution_mm": 1.0,
            "roughing_stock_to_leave_mm": 0.3,
        }
        for key, control in controls.items():
            if control is not None:
                control.setValue(parameters.get(key, milling_defaults[key]))
        peck_enabled = parameters.get(
            "drill_peck_enabled", "drill_peck_depth_mm" in parameters
        )
        pattern_combo = getattr(self, "drill_pattern_mode", None)
        if pattern_combo is not None:
            pattern_index = pattern_combo.findData(
                parameters.get("drill_pattern_mode", "rectangular")
            )
            pattern_combo.setCurrentIndex(pattern_index if pattern_index >= 0 else 0)
        peck_index = self.drill_peck_mode.findData(peck_enabled)
        self.drill_peck_mode.setCurrentIndex(peck_index if peck_index >= 0 else 0)
        contour_index = self.contour_mode.findData(
            parameters.get("contour_mode", "external")
        )
        if contour_index >= 0:
            self.contour_mode.setCurrentIndex(contour_index)
        circular_contour_mode = getattr(self, "circular_contour_mode", None)
        if circular_contour_mode is not None:
            circular_contour_index = circular_contour_mode.findData(
                parameters.get("circular_contour_mode", "external")
            )
            if circular_contour_index >= 0:
                circular_contour_mode.setCurrentIndex(circular_contour_index)
        circular_contour_entry_mode = getattr(self, "circular_contour_entry_mode", None)
        if circular_contour_entry_mode is not None:
            circular_entry_index = circular_contour_entry_mode.findData(
                parameters.get("circular_contour_entry_mode", "vertical")
            )
            if circular_entry_index >= 0:
                circular_contour_entry_mode.setCurrentIndex(circular_entry_index)
        pocket_entry_mode = getattr(self, "pocket_entry_mode", None)
        if pocket_entry_mode is not None:
            entry_index = pocket_entry_mode.findData(
                parameters.get("pocket_entry_mode", "vertical")
            )
            if entry_index >= 0:
                pocket_entry_mode.setCurrentIndex(entry_index)
        circular_pocket_entry_mode = getattr(self, "circular_pocket_entry_mode", None)
        if circular_pocket_entry_mode is not None:
            circular_entry_index = circular_pocket_entry_mode.findData(
                parameters.get("circular_pocket_entry_mode", "vertical")
            )
            if circular_entry_index >= 0:
                circular_pocket_entry_mode.setCurrentIndex(circular_entry_index)
        facing_entry_mode = getattr(self, "facing_entry_mode", None)
        if facing_entry_mode is not None:
            facing_entry_index = facing_entry_mode.findData(
                parameters.get("facing_entry_mode", "vertical")
            )
            if facing_entry_index >= 0:
                facing_entry_mode.setCurrentIndex(facing_entry_index)

    @staticmethod
    def machine_configuration_to_project_record(
        machine_type: str,
        configuration: MachineConfiguration | None,
    ) -> dict | None:
        """Serialize machine configuration only for Mill/Turn CAM projects."""
        if machine_type != "mill_turn" or configuration is None:
            return None
        if not isinstance(configuration, MachineConfiguration):
            raise TypeError("Machine configuration must be a MachineConfiguration record.")
        return configuration.to_record()

    @staticmethod
    def machine_configuration_from_project_data(
        project_data: dict,
    ) -> MachineConfiguration | None:
        """Restore the saved Mill/Turn record without inferring missing machine data."""
        if not isinstance(project_data, dict):
            raise ValueError("CAM project data must be an object.")
        record = project_data.get("machine_configuration")
        if record is None:
            return None
        return MachineConfiguration.from_record(record)

    def create_project_snapshot(self):
        selected_post_profile = find_post_profile(
            self.post_profile_combo.currentData()
        )
        return {
            "part": {
                "path": self.part_path or "",
                "source_units": self.source_units.currentData(),
                "internal_units": "mm",
            },
            "machine": {
                "type": self.machine_type.currentData(),
                "controller": (
                    selected_post_profile.controller
                    if selected_post_profile is not None
                    else ""
                ),
                "post_profile_id": (
                    selected_post_profile.profile_id
                    if selected_post_profile is not None
                    else None
                ),
            },
            "machine_configuration": self.machine_configuration_to_project_record(
                self.machine_type.currentData(),
                self.machine_configuration,
            ),
            "stock": {
                "kind": self.stock_type.currentData(),
                "allowance_mm": self.allowance.value(),
                "material_id": self.material.currentData(),
                "calculated": self.stock_result is not None,
                "wcs_mode": self.wcs_mode.currentData(),
            },
            "tool": {
                "tool_id": self.tool_combo.currentData(),
                "spindle_rpm": int(self.spindle_rpm.value()),
                "feed_rate_mm_min": self.feed_rate.value(),
            },
            "custom_tools": [
                tool_to_record(tool) for tool in self.custom_tools.values()
            ],
            "turning_tools": [
                turning_tool_to_record(tool) for tool in self.custom_turning_tools.values()
            ],
            "turning_tool_id": self.turning_form_tool_combo.currentData(),
            "nc_settings": {
                "program_number": int(self.nc_program_number.value()),
                "tool_number": int(self.nc_tool_number.value()),
                "length_offset_number": int(self.nc_length_offset.value()),
                "turning_offset_number": int(self.turning_offset_number.value()),
            },
            "operations": list(self.operation_records),
            "operation_histories": {
                "mill": list(
                    self.operation_records
                    if self.machine_type.currentData() == "mill"
                    else self.operation_records_by_mode.get("mill", [])
                ),
                "lathe": list(
                    self.operation_records
                    if self.machine_type.currentData() == "lathe"
                    else self.operation_records_by_mode.get("lathe", [])
                ),
            },
            "fixtures": [
                {
                    "fixture_id": fixture.fixture_id,
                    "name": fixture.name,
                    "bounds": list(fixture.bounds),
                }
                for fixture in self.fixture_boxes
            ],
            "mesh_obstacles": [
                {
                    "obstacle_id": obstacle.obstacle_id,
                    "name": obstacle.name,
                    **self._mesh_obstacle_sources.get(obstacle.obstacle_id, {}),
                }
                for obstacle in self.mesh_obstacles
                if obstacle.obstacle_id in self._mesh_obstacle_sources
            ],
            "postprocessor": (
                {
                    "path": self.postprocessor_info.path,
                    "name": self.postprocessor_info.name,
                    "vendor": self.postprocessor_info.vendor,
                    "extension": self.postprocessor_info.extension,
                    "sha256": self.postprocessor_info.sha256,
                }
                if self.postprocessor_info is not None
                else None
            ),
        }

    def save_project(self):
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить CAM-проект",
            str(Path(self.part_path).with_suffix(".zcam") if self.part_path else Path.home() / "project.zcam"),
            "ZENTRIX CAM Project (*.zcam)",
        )
        if not filename:
            return
        try:
            path = save_cam_project(filename, self.create_project_snapshot())
            self.file_label.setText(f"CAM-проект сохранён: {path.name}")
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка сохранения проекта", str(exc))

    def open_project(self):
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Открыть CAM-проект",
            str(Path.home()),
            "ZENTRIX CAM Project (*.zcam)",
        )
        if not filename:
            return
        try:
            data = load_cam_project(filename)
            missing_project_files = find_missing_project_files(data)
            part_candidate = data["part"]
            candidate_path = part_candidate.get("path", "")
            prepared_cad = None
            if candidate_path and Path(candidate_path).is_file():
                freecad_options_getter = getattr(
                    self, "freecad_ipt_import_options", None
                )
                freecad_options = (
                    freecad_options_getter()
                    if callable(freecad_options_getter)
                    else {}
                )
                prepared_cad = MainWindow.prepare_cad_import(
                    candidate_path,
                    part_candidate.get("source_units", "mm"),
                    **freecad_options,
                )
            self.mesh = None
            self.part_path = None
            self.stock_result = None
            self.wcs_origin = None
            self.toolpath_result = None
            self.stock_simulation_result = None
            self.turning_simulation_result = None
            self.operations_list.clear()
            self.operation_count = 0
            self.operation_records = []
            self.operation_toolpaths = {}
            self.selected_operation_id = None
            self.stock_summary.setText("Загрузка сохранённого CAM-проекта...")
            self.plotter.clear()
            saved_post = data.get("postprocessor")
            self.postprocessor_info = None
            if saved_post and saved_post.get("path"):
                saved_post_path = Path(saved_post["path"])
                if saved_post_path.is_file():
                    self.set_postprocessor(saved_post_path)
                else:
                    self.postprocessor_label.setText(
                        "Файл постпроцессора из проекта не найден. "
                        "Выберите локальный .cps заново."
                    )
            else:
                self.postprocessor_label.setText("Постпроцессор не выбран.")
            part = data["part"]
            stock = data["stock"]
            machine = data["machine"]
            tool = data["tool"]
            self.custom_tools = normalize_custom_tools(data.get("custom_tools", []))
            self.custom_turning_tools = normalize_custom_turning_tools(data.get("turning_tools", []))
            self.refresh_turning_tool_combo(data.get("turning_tool_id", "turn_cnmg_right"))
            self.refresh_tool_combo(tool.get("tool_id", "em10"))
            nc_settings = data.get("nc_settings", {})

            self.nc_program_number.setValue(
                int(nc_settings.get("program_number", 1000))
            )
            self.nc_tool_number.setValue(
                int(nc_settings.get("tool_number", 1))
            )
            self.nc_length_offset.setValue(
                int(nc_settings.get("length_offset_number", 1))
            )
            self.turning_offset_number.setValue(
                int(nc_settings.get("turning_offset_number", 1))
            )

            units_index = self.source_units.findData(part.get("source_units", "mm"))
            if units_index >= 0:
                self.source_units.setCurrentIndex(units_index)
            machine_index = self.machine_type.findData(machine.get("type", "mill"))
            if machine_index >= 0:
                self.machine_type.setCurrentIndex(machine_index)
            self.update_post_profiles(machine.get("post_profile_id"))
            self.machine_configuration = self.machine_configuration_from_project_data(data)
            self.update_machine_configuration_status()
            stock_index = self.stock_type.findData(stock.get("kind", "block"))
            if stock_index >= 0:
                self.stock_type.setCurrentIndex(stock_index)
            material_index = self.material.findData(stock.get("material_id", "steel"))
            if material_index >= 0:
                self.material.setCurrentIndex(material_index)
            wcs_index = self.wcs_mode.findData(stock.get("wcs_mode", "bottom_center"))
            if wcs_index >= 0:
                self.wcs_mode.setCurrentIndex(wcs_index)
            tool_index = self.tool_combo.findData(tool.get("tool_id", "em10"))
            if tool_index >= 0:
                self.tool_combo.setCurrentIndex(tool_index)

            part_path = part.get("path", "")
            self.source_units.setEnabled(True)
            if part_path and Path(part_path).is_file():
                self.import_model_path(part_path, prepared_cad=prepared_cad)
            else:
                self.mesh = None
                self.part_path = part_path or None
                self.assembly_preview_only = MainWindow.is_assembly_preview_path(part_path)
                self.source_units.setEnabled(True)
                self.file_label.setText(
                    "Проект открыт, но исходная CAD-модель не найдена. "
                    "Загрузите модель вручную."
                )
                update_capability_ui = getattr(self, "update_machine_capability_ui", None)
                if callable(update_capability_ui):
                    update_capability_ui()

            self.allowance.setValue(float(stock.get("allowance_mm", 2.0)))
            if (
                self.mesh is not None
                and stock.get("calculated", False)
                and not MainWindow.is_assembly_preview_active(self)
            ):
                self.calculate_stock()

            self.mesh_obstacles = []
            self._mesh_obstacle_sources = {}
            for item in data.get("mesh_obstacles", []):
                obstacle_path = Path(item.get("path", ""))
                if not obstacle_path.is_file():
                    continue
                try:
                    obstacle_geometry = load_cad(
                        str(obstacle_path),
                        **self.freecad_ipt_import_options(),
                    )
                    scale = float(item.get("scale_to_mm", 1.0))
                    if cad_units_are_embedded(obstacle_path):
                        # Older projects may have stored an extra 25.4 multiplier
                        # for STEP/IGES/Inventor files; OCCT already normalized them to mm.
                        scale = 1.0
                    obstacle = make_mesh_obstacle(
                        str(item["obstacle_id"]),
                        str(item["name"]),
                        obstacle_geometry,
                        scale_to_mm=scale,
                    )
                except Exception as obstacle_error:
                    missing_project_files.append({
                        "kind": "ошибка импорта или проверки 3D-препятствия",
                        "name": str(item.get("name") or obstacle_path.name),
                        "path": f"{obstacle_path} ({obstacle_error})",
                    })
                    continue
                self.mesh_obstacles.append(obstacle)
                self._mesh_obstacle_sources[obstacle.obstacle_id] = {
                    "path": str(obstacle_path.resolve()), "scale_to_mm": scale
                }
            self.refresh_mesh_obstacle_list()

            self.fixture_boxes = []
            for item in data.get("fixtures", []):
                fixture = FixtureBox(
                    str(item["fixture_id"]),
                    str(item["name"]),
                    tuple(float(value) for value in item["bounds"]),
                )
                fixture.validate()
                self.fixture_boxes.append(fixture)
            self.refresh_fixture_list()
            self.collision_report = None
            self.collision_summary.setText("Проверка не выполнялась для открытого проекта.")
            self.collision_summary.setStyleSheet("")

            saved_histories = data.get("operation_histories")
            if saved_histories is not None:
                self.operation_records_by_mode = {
                    "mill": normalize_operation_records(saved_histories.get("mill", [])),
                    "lathe": normalize_operation_records(saved_histories.get("lathe", [])),
                }
                active_mode = self.machine_type.currentData()
                self.operation_records = list(
                    self.operation_records_by_mode.get(active_mode, [])
                )
            else:
                # Backward compatibility with projects saved before mode-specific histories.
                self.operation_records = normalize_operation_records(
                    data.get("operations", [])
                )
                self.operation_records_by_mode = {"mill": [], "lathe": []}
                active_mode = self.machine_type.currentData()
                if active_mode in self.operation_records_by_mode:
                    self.operation_records_by_mode[active_mode] = list(self.operation_records)
            self._active_operation_mode = self.machine_type.currentData()
            self.operation_toolpaths = {}
            self.operation_count = len(self.operation_records)
            self.refresh_operation_list()

            operation_recalculation_failures = []
            if self.operation_records and self.stock_result is not None:
                operation_recalculation_failures = self.recalculate_active_operation_history(
                    preferred_operation_id=self.operation_records[-1]["id"]
                )

            self.refresh_project_tree()
            if operation_recalculation_failures:
                failure_details = "; ".join(operation_recalculation_failures[:4])
                more_failures = (
                    f"; ещё {len(operation_recalculation_failures) - 4}"
                    if len(operation_recalculation_failures) > 4 else ""
                )
                self.file_label.setText(
                    f"CAM-проект открыт: {Path(filename).name}. "
                    f"Не пересчитано операций: {len(operation_recalculation_failures)}. "
                    f"{failure_details}{more_failures}"
                )
            else:
                self.file_label.setText(f"CAM-проект открыт: {Path(filename).name}")
            if missing_project_files:
                details = "\n".join(
                    f"• {item['kind']}: {item['name']}\n  {item['path']}"
                    for item in missing_project_files
                )
                QMessageBox.warning(
                    self,
                    "CAM-проект открыт не полностью",
                    "Проект загружен, но некоторые связанные файлы недоступны "
                    "или не читаются:\n\n" + details,
                )
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка открытия проекта", str(exc))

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
