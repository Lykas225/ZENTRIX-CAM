from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QLabel, QFormLayout, QGroupBox, QMessageBox, QScrollArea

from zentrix_cam.cam_library import MACHINE_LIBRARY
from zentrix_cam.cam_operations import make_operation_record, TURNING_PREVIEW_TOOL_ID
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.turning_tools import TURNING_TOOL_LIBRARY
from zentrix_cam.turning_tool_dialog import TurningToolDialog
from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_lathe_controls():
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    values = {
        "turning_target_diameter": 30.0,
        "turning_target_diameter_rear": 30.0,
        "turning_radial_step": 0.5,
        "turning_finish_allowance": 0.0,
        "turning_finish_feed": 120.0,
        "turning_initial_bore": 8.0,
        "turning_bore_depth": 20.0,
        "turning_groove_start": 10.0,
        "turning_groove_width": 3.0,
        "turning_groove_count": 1.0,
        "turning_groove_pitch": 8.0,
        "turning_parting_start": 15.0,
        "turning_thread_pitch": 1.5,
        "turning_thread_length": 20.0,
        "turning_thread_min_depth": 0.05,
        "turning_thread_finishing_passes": 2.0,
        "turning_feed": 180.0,
        "turning_rpm": 900.0,
        "turning_clearance": 5.0,
    }
    controls = {}
    for name, value in values.items():
        control = QDoubleSpinBox()
        control.setRange(0.0, 100000.0)
        control.setValue(value)
        controls[name] = control
    strategy = QComboBox()
    strategy.addItem("OD", "turning_od")
    strategy.addItem("Facing", "turning_facing")
    strategy.addItem("Grooving", "turning_grooving")
    strategy.addItem("Threading", "turning_threading")
    strategy.addItem("Parting", "turning_parting")
    face = QComboBox()
    face.addItem("Front", "front")
    face.addItem("Back", "back")
    g76_increment = QComboBox()
    g76_increment.addItem("Unset", None)
    g76_increment.addItem("0.001", 0.001)
    g76_increment.addItem("0.0001", 0.0001)
    g76_increment.setCurrentIndex(1)
    controls["turning_g76_input_increment"] = g76_increment
    controls["turning_strategy_combo"] = strategy
    controls["turning_face_combo"] = face
    return machine, controls


def cylindrical_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    return create_stock(model, kind="cylinder", allowance=2.0)


def test_capture_turning_operation_parameters(qapp):
    machine, controls = make_lathe_controls()
    instance = SimpleNamespace(machine_type=machine, **controls)

    result = MainWindow.capture_operation_parameters(instance)

    assert result == {
        "target_diameter_mm": 30.0,
        "target_diameter_rear_mm": 30.0,
        "radial_depth_per_pass_mm": 0.5,
        "initial_bore_diameter_mm": 8.0,
        "finish_allowance_mm": 0.0,
        "finish_feed_rate_mm_min": 120.0,
        "bore_depth_mm": 20.0,
        "feed_rate_mm_min": 180.0,
        "spindle_rpm": 900,
        "safe_clearance_mm": 5.0,
        "groove_start_from_front_mm": 10.0,
        "groove_width_mm": 3.0,
        "turning_strategy": "turning_od",
        "turning_face": "front",
        "turning_tool_id": "turn_cnmg_right",
    }



def test_calculate_turning_od_preview_persists_a_separate_finish_pass(qapp):
    machine, controls = make_lathe_controls()
    stock = cylindrical_stock()
    target_diameter = stock.dimensions[0] - 2.0 * stock.allowance + 1.01
    controls["turning_target_diameter"].setDecimals(3)
    controls["turning_target_diameter_rear"].setDecimals(3)
    controls["turning_target_diameter"].setValue(target_diameter)
    controls["turning_target_diameter_rear"].setValue(target_diameter)
    controls["turning_finish_allowance"].setValue(0.3)
    controls["turning_finish_feed"].setValue(90.0)
    summary, status = QLabel(), QLabel()
    instance = SimpleNamespace(
        stock_result=stock,
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        machine_type=machine,
        **controls,
    )
    instance.capture_operation_parameters = lambda: MainWindow.capture_operation_parameters(instance)

    MainWindow.calculate_turning_preview(instance)

    record = instance.operation_records[0]
    cuts = [move for move in instance.toolpath_result.moves if move.motion == "cut"]
    assert record["parameters"]["finish_allowance_mm"] == pytest.approx(0.3)
    assert record["parameters"]["finish_feed_rate_mm_min"] == pytest.approx(90.0)
    assert instance.toolpath_result.name.startswith("Наружное продольное точение с чистовым проходом")
    assert cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert cuts[-2].end[0] - cuts[-1].end[0] == pytest.approx(0.3)
    assert instance.turning_simulation_result is not None
    assert "отдельный чистовой проход" in summary.text().lower()
    assert "NC-код не сформирован" in status.text()


def test_apply_turning_operation_parameters(qapp):
    _machine, controls = make_lathe_controls()
    instance = SimpleNamespace(**controls)
    operation = make_operation_record(
        "turning_od",
        {
            "target_diameter_mm": 32.25,
            "radial_depth_per_pass_mm": 0.35,
            "feed_rate_mm_min": 210.0,
            "spindle_rpm": 1200,
            "safe_clearance_mm": 7.0,
        },
        TURNING_PREVIEW_TOOL_ID,
    )

    MainWindow.apply_operation_parameters(instance, operation)

    assert instance.turning_target_diameter.value() == pytest.approx(32.25)
    assert instance.turning_target_diameter_rear.value() == pytest.approx(32.25)
    assert instance.turning_radial_step.value() == pytest.approx(0.35)
    assert instance.turning_finish_allowance.value() == pytest.approx(0.0)
    assert instance.turning_finish_feed.value() == pytest.approx(120.0)
    assert instance.turning_feed.value() == pytest.approx(210.0)
    assert instance.turning_rpm.value() == pytest.approx(1200)
    assert instance.turning_clearance.value() == pytest.approx(7.0)


def test_calculate_turning_preview_saves_operation_and_toolpath(qapp):
    machine, controls = make_lathe_controls()
    summary, status = QLabel(), QLabel()
    parameters = {
        "target_diameter_mm": controls["turning_target_diameter"].value(),
        "radial_depth_per_pass_mm": controls["turning_radial_step"].value(),
        "feed_rate_mm_min": controls["turning_feed"].value(),
        "spindle_rpm": int(controls["turning_rpm"].value()),
        "safe_clearance_mm": controls["turning_clearance"].value(),
    }
    instance = SimpleNamespace(
        stock_result=cylindrical_stock(),
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        capture_operation_parameters=lambda: parameters,
        machine_type=machine,
        **controls,
    )

    MainWindow.calculate_turning_preview(instance)

    assert len(instance.operation_records) == 1
    record = instance.operation_records[0]
    assert record["operation_type"] == "turning_od"
    assert record["tool_id"] == "turn_cnmg_right"
    assert record["parameters"]["turning_tool_id"] == "turn_cnmg_right"
    assert record["id"] in instance.operation_toolpaths
    assert instance.toolpath_result is instance.operation_toolpaths[record["id"]]
    assert instance.turning_simulation_result is not None
    assert instance.turning_simulation_result.mesh.n_cells > 0
    assert "не проверяются столкновения" in summary.text().lower()
    assert "NC-код не сформирован" in status.text()


def test_calculate_turning_preview_restores_existing_operation_without_duplicate(qapp):
    machine, controls = make_lathe_controls()
    record = make_operation_record(
        "turning_od",
        {
            "target_diameter_mm": 30.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
        },
        TURNING_PREVIEW_TOOL_ID,
        operation_id="turn-restore",
    )
    instance = SimpleNamespace(
        stock_result=cylindrical_stock(),
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=QLabel(),
        file_label=QLabel(),
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[record],
        operation_count=1,
        operation_toolpaths={},
        selected_operation_id="turn-restore",
        capture_operation_parameters=lambda: record["parameters"],
        machine_type=machine,
        **controls,
    )

    MainWindow.calculate_turning_preview(instance, record_operation=False)

    assert len(instance.operation_records) == 1
    assert "turn-restore" in instance.operation_toolpaths


def test_update_selected_turning_operation_keeps_type_and_identity(qapp):
    machine, controls = make_lathe_controls()
    original = make_operation_record(
        "turning_od",
        {
            "target_diameter_mm": 30.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
        },
        TURNING_PREVIEW_TOOL_ID,
        "OD черновая",
        "turn-update",
    )
    new_parameters = {
        "target_diameter_mm": 31.0,
        "radial_depth_per_pass_mm": 0.4,
        "feed_rate_mm_min": 200.0,
        "spindle_rpm": 1000,
        "safe_clearance_mm": 6.0,
    }
    instance = SimpleNamespace(
        selected_operation_index=lambda: 0,
        operation_records=[original],
        operation_toolpaths={"turn-update": object()},
        toolpath_result=object(),
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        collision_report=object(),
        collision_summary=QLabel(),
        capture_operation_parameters=lambda: new_parameters,
        refresh_scene=lambda **_kwargs: None,
        refresh_operation_list=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
        file_label=QLabel(),
        machine_type=machine,
        **controls,
    )

    MainWindow.update_selected_operation(instance)

    updated = instance.operation_records[0]
    assert updated["id"] == "turn-update"
    assert updated["operation_type"] == "turning_od"
    assert updated["tool_id"] == "turn_cnmg_right"
    assert updated["parameters"]["turning_tool_id"] == "turn_cnmg_right"
    assert updated["parameters"] == {
        **new_parameters,
        "turning_tool_id": "turn_cnmg_right",
    }
    assert "turn-update" not in instance.operation_toolpaths
    assert instance.collision_report is None
    assert "Проверку столкновений выполните повторно" in instance.collision_summary.text()


def test_apply_turning_facing_operation_restores_face_selection(qapp):
    machine, controls = make_lathe_controls()
    instance = SimpleNamespace(**controls)
    operation = make_operation_record(
        "turning_facing",
        {"feed_rate_mm_min": 180.0, "spindle_rpm": 900,
         "safe_clearance_mm": 5.0, "turning_face": "back"},
        "turn_cnmg_right",
    )
    MainWindow.apply_operation_parameters(instance, operation)
    assert instance.turning_strategy_combo.currentData() == "turning_facing"
    assert instance.turning_face_combo.currentData() == "back"


class _FakeControl:
    def __init__(self):
        self.enabled = None
        self.visible = None
        self.text_value = None
        self.index = None

    def setEnabled(self, value):
        self.enabled = value

    def setVisible(self, value):
        self.visible = value

    def setCurrentIndex(self, value):
        self.index = value

    def setText(self, value):
        self.text_value = value

    def setTitle(self, value):
        self.title_value = value

    def findData(self, value):
        return 0 if value == "cylinder" else -1

    def currentData(self):
        return getattr(self, "data_value", None)


def _capability_ui_instance(machine_type):
    profile_id = {
        "mill": "fanuc_milling",
        "lathe": "fanuc_turning",
        "mill_turn": "doosan_mill_turn_fanuc",
    }[machine_type]
    return SimpleNamespace(
        machine_type=SimpleNamespace(currentData=lambda: machine_type),
        post_profile_combo=SimpleNamespace(currentData=lambda: profile_id),
        milling_operation_controls=[_FakeControl(), _FakeControl()],
        turning_operation_group=_FakeControl(),
        milling_operation_group=_FakeControl(),
        milling_tool_group=_FakeControl(),
        fixture_group=_FakeControl(),
        post_group=_FakeControl(),
        nc_group=_FakeControl(),
        nc_note=_FakeControl(),
        nc_form=SimpleNamespace(setRowVisible=lambda *_args: None),
        fixture_form=SimpleNamespace(setRowVisible=lambda *_args: None),
        nc_tool_number=_FakeControl(),
        nc_length_offset=_FakeControl(),
        holder_diameter=_FakeControl(),
        holder_length=_FakeControl(),
        mesh_obstacle_label=SimpleNamespace(setVisible=lambda *_args: None, parentWidget=lambda: None),
        mesh_obstacle_list=_FakeControl(),
        add_mesh_obstacle_button=_FakeControl(),
        remove_mesh_obstacle_button=_FakeControl(),
        check_collisions_button=_FakeControl(),
        check_mesh_collisions_button=_FakeControl(),
        stock_type=_FakeControl(),
        path_button=_FakeControl(),
        export_nc_button=_FakeControl(),
        operation_capability_note=_FakeControl(),
        machine_capability_note=_FakeControl(),
    )


def test_lathe_capability_note_matches_available_turning_strategies(qapp):
    instance = _capability_ui_instance("lathe")

    MainWindow.update_machine_capability_ui(instance)

    assert instance.path_button.text_value == "РАССЧИТАТЬ ТОКАРНУЮ ОПЕРАЦИЮ"
    assert "OD-продольное точение" in instance.operation_capability_note.text_value
    assert "торцевание" in instance.operation_capability_note.text_value
    assert "ID-расточка" in instance.operation_capability_note.text_value
    assert "одной операции" in instance.operation_capability_note.text_value
    assert "одним инструментом и корректором" in instance.operation_capability_note.text_value
    assert instance.turning_operation_group.enabled is True
    assert instance.check_collisions_button.enabled is True
    assert instance.fixture_group.visible is True
    assert instance.milling_tool_group.visible is False
    assert instance.milling_operation_group.visible is False
    assert instance.turning_operation_group.visible is True


def test_mill_turn_remains_explicitly_locked_until_kinematics_exist(qapp):
    instance = _capability_ui_instance("mill_turn")

    MainWindow.update_machine_capability_ui(instance)

    assert instance.turning_operation_group.enabled is False
    assert all(not control.enabled for control in instance.milling_operation_controls)
    assert "Mill/Turn пока не поддерживается" in instance.operation_capability_note.text_value
    assert "оси C" in instance.operation_capability_note.text_value
    assert instance.milling_tool_group.visible is True
    assert instance.milling_operation_group.visible is True
    assert instance.turning_operation_group.visible is True
    assert instance.fixture_group.visible is False
    assert instance.path_button.enabled is False


def _turning_preview_instance(machine, controls):
    parameters = {
        "target_diameter_mm": controls["turning_target_diameter"].value(),
        "radial_depth_per_pass_mm": controls["turning_radial_step"].value(),
        "initial_bore_diameter_mm": controls["turning_initial_bore"].value(),
        "bore_depth_mm": controls["turning_bore_depth"].value(),
        "feed_rate_mm_min": controls["turning_feed"].value(),
        "spindle_rpm": int(controls["turning_rpm"].value()),
        "safe_clearance_mm": controls["turning_clearance"].value(),
        "turning_strategy": controls["turning_strategy_combo"].currentData(),
        "turning_face": controls["turning_face_combo"].currentData(),
    }
    return SimpleNamespace(
        stock_result=cylindrical_stock(),
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=QLabel(),
        file_label=QLabel(),
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        capture_operation_parameters=lambda: parameters,
        machine_type=machine,
        **controls,
    )


def test_calculate_turning_preview_routes_internal_boring_through_ui(qapp):
    machine, controls = make_lathe_controls()
    controls["turning_strategy_combo"].addItem("ID", "turning_id")
    controls["turning_strategy_combo"].setCurrentIndex(
        controls["turning_strategy_combo"].findData("turning_id")
    )
    controls["turning_target_diameter"].setValue(16.0)
    controls["turning_target_diameter_rear"].setValue(16.0)
    controls["turning_initial_bore"].setValue(14.0)
    controls["turning_bore_depth"].setValue(20.0)
    boring_tool = QComboBox()
    boring_tool.addItem("Расточная оправка CCMT", "turn_ccmt_boring_right")
    controls["turning_form_tool_combo"] = boring_tool
    instance = _turning_preview_instance(machine, controls)

    MainWindow.calculate_turning_preview(instance)

    assert len(instance.operation_records) == 1
    record = instance.operation_records[0]
    assert record["operation_type"] == "turning_id"
    path = instance.operation_toolpaths[record["id"]]
    cutting_moves = [move for move in path.moves if move.motion == "cut"]
    assert cutting_moves
    assert any(abs(move.end[0] - move.start[0]) > 1e-8 for move in cutting_moves)
    assert any(abs(move.end[2] - move.start[2]) > 1e-8 for move in cutting_moves)
    assert "ID-расточка" in instance.stock_summary.text() or "расточ" in instance.stock_summary.text().lower()


def test_calculate_turning_preview_restores_back_facing_strategy(qapp):
    machine, controls = make_lathe_controls()
    controls["turning_strategy_combo"].setCurrentIndex(
        controls["turning_strategy_combo"].findData("turning_facing")
    )
    controls["turning_face_combo"].setCurrentIndex(
        controls["turning_face_combo"].findData("back")
    )
    instance = _turning_preview_instance(machine, controls)

    MainWindow.calculate_turning_preview(instance)

    assert len(instance.operation_records) == 1
    record = instance.operation_records[0]
    assert record["operation_type"] == "turning_facing"
    assert record["parameters"]["turning_face"] == "back"
    assert instance.operation_toolpaths[record["id"]].moves


def test_switching_to_id_selects_boring_tool_and_safe_bore_dimensions(qapp):
    machine, controls = make_lathe_controls()
    strategy = controls["turning_strategy_combo"]
    strategy.addItem("ID", "turning_id")
    controls["turning_target_diameter"].setValue(8.0)
    controls["turning_target_diameter_rear"].setValue(8.0)

    tool_combo = QComboBox()
    tool_combo.addItem("OD CNMG", "turn_cnmg_right")
    tool_combo.addItem("ID CCMT", "turn_ccmt_boring_right")

    group = QGroupBox()
    layout = QFormLayout(group)
    layout.addRow("Диаметр", controls["turning_target_diameter"])
    layout.addRow("Шаг", controls["turning_radial_step"])
    layout.addRow("Исходное отверстие", controls["turning_initial_bore"])
    layout.addRow("Глубина", controls["turning_bore_depth"])
    layout.addRow("Сторона", controls["turning_face_combo"])

    instance = SimpleNamespace(
        turning_strategy_combo=strategy,
        turning_form_tool_combo=tool_combo,
        turning_initial_bore=controls["turning_initial_bore"],
        turning_target_diameter=controls["turning_target_diameter"],
        turning_target_diameter_rear=controls["turning_target_diameter_rear"],
        stock_result=cylindrical_stock(),
        turning_radial_step=controls["turning_radial_step"],
        turning_bore_depth=controls["turning_bore_depth"],
        turning_face_combo=controls["turning_face_combo"],
        turning_operation_group=group,
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        update_turning_tool_details=lambda: None,
    )

    strategy.setCurrentIndex(strategy.findData("turning_id"))
    MainWindow.update_turning_strategy_visibility(instance)

    assert tool_combo.currentData() == "turn_ccmt_boring_right"
    assert controls["turning_initial_bore"].value() == pytest.approx(14.0)
    assert controls["turning_target_diameter"].value() == pytest.approx(16.0)
    assert not controls["turning_initial_bore"].isHidden()
    assert not controls["turning_bore_depth"].isHidden()
    assert controls["turning_face_combo"].isHidden()


def test_calculate_turning_id_preview_persists_separate_finish_pass(qapp):
    machine, controls = make_lathe_controls()
    controls["turning_strategy_combo"].addItem("ID", "turning_id")
    controls["turning_strategy_combo"].setCurrentIndex(
        controls["turning_strategy_combo"].findData("turning_id")
    )
    controls["turning_initial_bore"].setValue(14.0)
    controls["turning_target_diameter"].setValue(16.0)
    controls["turning_target_diameter_rear"].setValue(17.0)
    controls["turning_finish_allowance"].setValue(0.25)
    controls["turning_finish_feed"].setValue(90.0)
    summary, status = QLabel(), QLabel()
    boring_tool = QComboBox()
    boring_tool.addItem("Расточная оправка CCMT", "turn_ccmt_boring_right")
    instance = SimpleNamespace(
        stock_result=cylindrical_stock(),
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        machine_type=machine,
        turning_form_tool_combo=boring_tool,
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        **controls,
    )
    instance.capture_operation_parameters = lambda: MainWindow.capture_operation_parameters(instance)

    MainWindow.calculate_turning_preview(instance)

    record = instance.operation_records[0]
    cuts = [move for move in instance.toolpath_result.moves if move.motion == "cut"]
    assert record["operation_type"] == "turning_id"
    assert record["parameters"]["finish_allowance_mm"] == pytest.approx(0.25)
    assert record["parameters"]["finish_feed_rate_mm_min"] == pytest.approx(90.0)
    assert record["parameters"]["target_diameter_rear_mm"] == pytest.approx(17.0)
    assert instance.toolpath_result.name.startswith("Внутреннее коническое растачивание ID с чистовым проходом")
    bore_cuts = [move for move in cuts if abs(move.end[2] - move.start[2]) > 1e-9]
    assert all(move.end[0] > move.start[0] for move in bore_cuts)
    assert "Конус ID (вход → конец глубины)" in summary.text()
    assert cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert instance.turning_simulation_result is not None
    assert "отдельный чистовой проход" in summary.text().lower()
    assert "NC-код не сформирован" in status.text()


def test_apply_turning_id_operation_restores_boring_tool_and_dimensions(qapp):
    machine, controls = make_lathe_controls()
    strategy = controls["turning_strategy_combo"]
    strategy.addItem("ID", "turning_id")
    tool_combo = QComboBox()
    tool_combo.addItem("OD CNMG", "turn_cnmg_right")
    tool_combo.addItem("ID CCMT", "turn_ccmt_boring_right")

    def refresh_turning_tools(selected_id=None):
        index = tool_combo.findData(selected_id)
        if index >= 0:
            tool_combo.setCurrentIndex(index)

    instance = SimpleNamespace(
        turning_strategy_combo=strategy,
        turning_face_combo=controls["turning_face_combo"],
        turning_form_tool_combo=tool_combo,
        refresh_turning_tool_combo=refresh_turning_tools,
        turning_target_diameter=controls["turning_target_diameter"],
        turning_target_diameter_rear=controls["turning_target_diameter_rear"],
        turning_radial_step=controls["turning_radial_step"],
        turning_initial_bore=controls["turning_initial_bore"],
        turning_bore_depth=controls["turning_bore_depth"],
        turning_feed=controls["turning_feed"],
        turning_rpm=controls["turning_rpm"],
        turning_clearance=controls["turning_clearance"],
    )
    operation = make_operation_record(
        "turning_id",
        {
            "target_diameter_mm": 16.0,
            "target_diameter_rear_mm": 16.5,
            "initial_bore_diameter_mm": 14.0,
            "bore_depth_mm": 20.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
        },
        "turn_ccmt_boring_right",
    )

    MainWindow.apply_operation_parameters(instance, operation)

    assert strategy.currentData() == "turning_id"
    assert tool_combo.currentData() == "turn_ccmt_boring_right"
    assert controls["turning_initial_bore"].value() == pytest.approx(14.0)
    assert controls["turning_target_diameter"].value() == pytest.approx(16.0)
    assert controls["turning_target_diameter_rear"].value() == pytest.approx(16.5)
    assert controls["turning_bore_depth"].value() == pytest.approx(20.0)


def test_failed_turning_recalculation_clears_stale_simulation(qapp, monkeypatch):
    machine, controls = make_lathe_controls()
    controls["turning_strategy_combo"].addItem("Unsupported", "turning_thread")
    controls["turning_strategy_combo"].setCurrentIndex(
        controls["turning_strategy_combo"].findData("turning_thread")
    )
    tool_combo = QComboBox()
    tool_combo.addItem("OD CNMG", "turn_cnmg_right")
    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=cylindrical_stock(),
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        turning_form_tool_combo=tool_combo,
        turning_strategy_combo=controls["turning_strategy_combo"],
        turning_target_diameter=controls["turning_target_diameter"],
        turning_radial_step=controls["turning_radial_step"],
        turning_initial_bore=controls["turning_initial_bore"],
        turning_bore_depth=controls["turning_bore_depth"],
        turning_feed=controls["turning_feed"],
        turning_rpm=controls["turning_rpm"],
        turning_clearance=controls["turning_clearance"],
        turning_face_combo=controls["turning_face_combo"],
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        toolpath_result=object(),
        refresh_scene=lambda **_kwargs: None,
    )
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args, **_kwargs: None)

    MainWindow.calculate_turning_preview(instance)

    assert instance.stock_simulation_result is None
    assert instance.turning_simulation_result is None
    assert instance.toolpath_result is None


class _EnabledControl:
    def __init__(self):
        self.enabled = None

    def setEnabled(self, value):
        self.enabled = value


def test_calculate_stock_preserves_selected_operation_for_rebuild(qapp, monkeypatch):
    import zentrix_cam.main as main_module

    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    stock_type = QComboBox()
    stock_type.addItem("Прямоугольная", "block")
    wcs_mode = QComboBox()
    wcs_mode.addItem("Центр снизу", "bottom_center")
    allowance = QDoubleSpinBox()
    allowance.setRange(0.0, 100.0)
    allowance.setValue(2.0)
    stock = SimpleNamespace(
        dimensions=(24.0, 20.0, 16.0),
        allowance=2.0,
        kind="block",
    )
    monkeypatch.setattr(
        main_module, "create_stock",
        lambda _mesh, kind, allowance: stock if kind == "block" and allowance == 2.0 else None,
    )
    monkeypatch.setattr(
        main_module, "get_wcs_origin",
        lambda _stock, mode: (0.0, 0.0, 0.0) if mode == "bottom_center" else None,
    )

    refreshed_rows = []
    recalculated_ids = []
    instance = SimpleNamespace(
        mesh=object(),
        machine_type=machine,
        stock_type=stock_type,
        wcs_mode=wcs_mode,
        allowance=allowance,
        stock_result=None,
        wcs_origin=None,
        toolpath_result=object(),
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        operation_toolpaths={"old-path": object()},
        selected_operation_id="selected-operation",
        operation_records=[{"id": "selected-operation"}],
        collision_report=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=QLabel(),
        refresh_operation_list=lambda selected_id=None: refreshed_rows.append(selected_id),
        refresh_project_tree=lambda: None,
        recalculate_active_operation_history=lambda preferred_operation_id=None: recalculated_ids.append(
            preferred_operation_id
        ),
        file_label=QLabel(),
    )

    MainWindow.calculate_stock(instance)

    assert instance.stock_result is stock
    assert instance.wcs_origin == (0.0, 0.0, 0.0)
    assert refreshed_rows == ["selected-operation"]
    assert recalculated_ids == ["selected-operation"]
    assert instance.operation_toolpaths == {}


def test_recalculate_active_history_rebuilds_paths_and_restores_selection(qapp):
    from zentrix_cam.cam_operations import make_operation_record

    first = make_operation_record(
        "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
        "em10", "Первая операция", "history-1",
    )
    second = make_operation_record(
        "pocket", {
            "total_depth_mm": 2.0, "depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 350.0, "width_mm": 20.0, "height_mm": 15.0,
        },
        "em6", "Вторая операция", "history-2",
    )
    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    applied = []
    calculated = []

    def apply_record(record):
        applied.append(record["id"])

    def calculate(record_operation=True):
        assert record_operation is False
        operation_id = instance.selected_operation_id
        calculated.append(operation_id)
        if operation_id == "history-1":
            instance.operation_toolpaths[operation_id] = "rebuilt-first"
            instance.toolpath_result = "rebuilt-first"

    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=object(),
        operation_records=[first, second],
        operation_toolpaths={"history-1": "stale-first", "history-2": "stale-second"},
        selected_operation_id="history-1",
        toolpath_result="stale-selected",
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        apply_operation_parameters=apply_record,
        calculate_toolpath=calculate,
        refresh_stock_simulation_sequence=lambda: None,
        refresh_operation_list=lambda selected_id=None: None,
        refresh_scene=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
        file_label=QLabel(),
    )

    failures = MainWindow.recalculate_active_operation_history(instance)

    assert calculated == ["history-1", "history-2"]
    assert applied == ["history-1", "history-2", "history-1"]
    assert failures == ["Вторая операция: траектория не была создана"]
    assert instance.operation_toolpaths == {"history-1": "rebuilt-first"}
    assert instance.selected_operation_id == "history-1"
    assert instance.toolpath_result == "rebuilt-first"
    assert instance.stock_simulation_result is None
    assert "1 из 2" in instance.file_label.text()
    assert "Вторая операция" in instance.file_label.text()


def test_recalculate_active_history_uses_last_success_when_selected_path_fails(qapp):
    from zentrix_cam.cam_operations import make_operation_record

    first = make_operation_record(
        "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
        "em10", "Первая", "history-a",
    )
    second = make_operation_record(
        "pocket", {
            "total_depth_mm": 2.0, "depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 350.0, "width_mm": 20.0, "height_mm": 15.0,
        },
        "em6", "Вторая", "history-b",
    )
    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")

    def calculate(record_operation=True):
        operation_id = instance.selected_operation_id
        if operation_id == "history-a":
            instance.operation_toolpaths[operation_id] = "valid-path"

    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=object(),
        operation_records=[first, second],
        operation_toolpaths={},
        selected_operation_id="history-b",
        toolpath_result=None,
        stock_simulation_result=None,
        turning_simulation_result=None,
        apply_operation_parameters=lambda _record: None,
        calculate_toolpath=calculate,
        refresh_stock_simulation_sequence=lambda: None,
        refresh_operation_list=lambda selected_id=None: None,
        refresh_scene=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
        file_label=QLabel(),
    )

    failures = MainWindow.recalculate_active_operation_history(instance)

    assert failures == ["Вторая: траектория не была создана"]
    assert instance.selected_operation_id == "history-a"
    assert instance.toolpath_result == "valid-path"


def test_toolpath_recalculation_invalidates_collision_report(qapp):
    summary = QLabel("Предыдущая проверка")
    summary.setStyleSheet("color: green")
    summary.setToolTip("old report")
    instance = SimpleNamespace(
        collision_report=object(),
        collision_summary=summary,
    )

    MainWindow.invalidate_collision_report(
        instance, "Траектория пересчитывается. Проверку столкновений выполните повторно."
    )

    assert instance.collision_report is None
    assert "пересчитывается" in summary.text()
    assert summary.styleSheet() == ""
    assert summary.toolTip() == ""

def test_changing_selected_operation_invalidates_collision_report(qapp):
    summary = QLabel()
    instance = SimpleNamespace(
        selected_operation_id="operation-a",
        operation_records=[{"id": "operation-a"}, {"id": "operation-b"}],
        collision_report=object(),
        collision_summary=summary,
        load_operation_button=_EnabledControl(),
        update_operation_button=_EnabledControl(),
        delete_operation_button=_EnabledControl(),
        move_operation_up_button=_EnabledControl(),
        move_operation_down_button=_EnabledControl(),
        duplicate_operation_button=_EnabledControl(),
    )

    MainWindow.on_operation_selection_changed(instance, 3)

    assert instance.selected_operation_id == "operation-b"
    assert instance.collision_report is None
    assert "Проверку столкновений выполните повторно" in summary.text()
    assert summary.styleSheet() == ""


def test_turning_tool_dialog_uses_scrollable_content(qapp):
    dialog = TurningToolDialog()

    scroll = dialog.findChild(QScrollArea)

    assert scroll is not None
    assert scroll.widgetResizable()
    assert scroll.verticalScrollBarPolicy().name == "ScrollBarAsNeeded"


def test_turning_tool_dialog_persists_thread_insert_pitch(qapp):
    dialog = TurningToolDialog()
    assert dialog.thread_pitch.isHidden()

    dialog.shape.setCurrentIndex(dialog.shape.findData("THREADING"))
    assert not dialog.thread_pitch.isHidden()
    dialog.thread_pitch.setValue(2.0)
    dialog.accept()

    assert dialog.result_tool is not None
    assert dialog.result_tool.insert_shape == "THREADING"
    assert dialog.result_tool.thread_pitch_mm == pytest.approx(2.0)


def test_switching_machine_mode_keeps_separate_operation_histories(qapp):
    from PySide6.QtWidgets import QComboBox
    from zentrix_cam.cam_operations import make_operation_record

    milling = make_operation_record(
        "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
        "em10", "Face", "mill-1",
    )
    turning = make_operation_record(
        "turning_od", {"target_diameter_mm": 28.0, "feed_rate_mm_min": 180.0},
        "turn_cnmg_right", "OD", "lathe-1",
    )
    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    machine.addItem("Токарный", "lathe")

    instance = SimpleNamespace(
        machine_type=machine,
        mesh=None,
        _active_operation_mode="mill",
        operation_records=[milling],
        operation_records_by_mode={"mill": [], "lathe": [turning]},
        operation_count=1,
        selected_operation_id="mill-1",
        operation_toolpaths={"mill-1": object()},
        toolpath_result=object(),
        stock_result=object(),
        wcs_origin=object(),
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        collision_report=object(),
        refresh_operation_list=lambda: None,
        refresh_project_tree=lambda: None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=QLabel(),
        file_label=QLabel(),
    )

    machine.setCurrentIndex(1)
    MainWindow.switch_operation_mode(instance)

    assert instance._active_operation_mode == "lathe"
    assert [record["id"] for record in instance.operation_records] == ["lathe-1"]
    assert instance.operation_records_by_mode["mill"] == [milling]
    assert instance.operation_count == 1
    assert instance.selected_operation_id is None
    assert instance.operation_toolpaths == {}
    assert instance.toolpath_result is None
    assert instance.stock_result is None
    assert instance.wcs_origin is None
    assert instance.collision_report is None

    machine.setCurrentIndex(0)
    MainWindow.switch_operation_mode(instance)

    assert instance._active_operation_mode == "mill"
    assert [record["id"] for record in instance.operation_records] == ["mill-1"]
    assert instance.operation_records_by_mode["lathe"] == [turning]


def test_milling_mode_shows_only_milling_workbench(qapp):
    instance = _capability_ui_instance("mill")

    MainWindow.update_machine_capability_ui(instance)

    assert instance.milling_tool_group.visible is True
    assert instance.milling_operation_group.visible is True
    assert instance.turning_operation_group.visible is False
    assert instance.fixture_group.visible is True
    assert instance.nc_group.visible is True
    assert instance.path_button.enabled is True
    assert instance.export_nc_button.enabled is True
    assert instance.stock_type.enabled is True

@pytest.mark.parametrize(
    ("selected_index", "expected_selected_id"),
    [(1, "last"), (2, "middle")],
)
def test_delete_operation_recalculates_remaining_history_and_keeps_nearest_selection(
    qapp, monkeypatch, selected_index, expected_selected_id
):
    records = [
        make_operation_record(
            "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
            "em10", "Первая", "first",
        ),
        make_operation_record(
            "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
            "em10", "Средняя", "middle",
        ),
        make_operation_record(
            "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
            "em10", "Последняя", "last",
        ),
    ]
    removed_id = records[selected_index]["id"]
    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    recalculated = []
    instance = SimpleNamespace(
        selected_operation_index=lambda: selected_index,
        operation_records=records.copy(),
        operation_toolpaths={record["id"]: object() for record in records},
        operation_count=len(records),
        selected_operation_id=removed_id,
        toolpath_result=object(),
        stock_result=object(),
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        collision_report=object(),
        collision_summary=QLabel("Старая проверка"),
        machine_type=machine,
        recalculate_active_operation_history=lambda preferred_operation_id=None: recalculated.append(
            preferred_operation_id
        ),
        refresh_scene=lambda **_kwargs: None,
        refresh_operation_list=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
        file_label=QLabel(),
    )
    monkeypatch.setattr(
        QMessageBox, "question",
        lambda *_args, **_kwargs: QMessageBox.StandardButton.Yes,
    )

    MainWindow.delete_selected_operation(instance)

    expected_remaining_ids = ["first", expected_selected_id]
    assert [record["id"] for record in instance.operation_records] == expected_remaining_ids
    assert instance.operation_count == 2
    assert removed_id not in instance.operation_toolpaths
    assert recalculated == [expected_selected_id]
    assert instance.selected_operation_id == expected_selected_id
    assert instance.toolpath_result is None
    assert instance.stock_simulation_result is None
    assert instance.turning_simulation_result is None
    assert instance.collision_report is None

def test_refresh_turning_stock_simulation_uses_reordered_operation_history(qapp, monkeypatch):
    import zentrix_cam.main as main_module

    first = make_operation_record(
        "turning_od", {"target_diameter_mm": 27.0},
        "turn_cnmg_right", "OD", "lathe-first",
    )
    second = make_operation_record(
        "turning_facing", {"turning_face": "front"},
        "turn_cnmg_right", "Face", "lathe-second",
    )
    first_path, second_path = object(), object()
    expected = SimpleNamespace(
        removed_volume_mm3=125.0, remaining_volume_mm3=875.0,
        warnings=("Осесимметричный профиль для проверки.",),
    )
    calls = []

    def simulate(stock, steps, resolution_mm):
        calls.append((stock, steps, resolution_mm))
        return expected

    monkeypatch.setattr(main_module, "simulate_turning_stock_sequence", simulate)
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    stock = object()
    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=stock,
        operation_records=[second, first],
        operation_toolpaths={"lathe-first": first_path, "lathe-second": second_path},
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        turning_simulation_error="старое сообщение",
        stock_summary=QLabel(),
        file_label=QLabel(),
    )

    result = MainWindow.refresh_stock_simulation_sequence(instance)

    assert result is expected
    assert instance.turning_simulation_result is expected
    assert instance.stock_simulation_result is None
    assert instance.turning_simulation_error is None
    assert calls[0][0] is stock
    assert calls[0][2] == pytest.approx(0.5)
    assert [step[0] for step in calls[0][1]] == [second_path, first_path]
    assert [step[1] for step in calls[0][1]] == ["turning_facing", "turning_od"]
    assert "125.0 мм³" in instance.stock_summary.text()
    assert "875.0 мм³" in instance.stock_summary.text()


def test_refresh_turning_stock_simulation_reports_missing_or_invalid_paths(qapp, monkeypatch):
    import zentrix_cam.main as main_module

    record = make_operation_record(
        "turning_od", {"target_diameter_mm": 27.0},
        "turn_cnmg_right", "OD", "lathe-missing",
    )
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=object(),
        operation_records=[record],
        operation_toolpaths={},
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        turning_simulation_error=None,
        stock_summary=QLabel(),
        file_label=QLabel(),
    )

    missing_result = MainWindow.refresh_stock_simulation_sequence(instance)
    assert missing_result is None
    assert instance.turning_simulation_result is None
    assert "OD" in instance.turning_simulation_error
    assert "не рассчитаны траектории" in instance.stock_summary.text()

    instance.operation_toolpaths[record["id"]] = object()
    monkeypatch.setattr(
        main_module, "simulate_turning_stock_sequence",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("недопустимая траектория")),
    )
    failed_result = MainWindow.refresh_stock_simulation_sequence(instance)
    assert failed_result is None
    assert instance.turning_simulation_result is None
    assert instance.turning_simulation_error == "недопустимая траектория"
    assert "недопустимая траектория" in instance.stock_summary.text()
    assert "недоступен" in instance.file_label.text()

def test_move_selected_turning_operation_rebuilds_profile_in_new_history_order(qapp, monkeypatch):
    import zentrix_cam.main as main_module

    first = make_operation_record(
        "turning_od", {"target_diameter_mm": 27.0},
        "turn_cnmg_right", "OD", "move-first",
    )
    second = make_operation_record(
        "turning_facing", {"turning_face": "front"},
        "turn_cnmg_right", "Face", "move-second",
    )
    first_path, second_path = object(), object()
    expected = SimpleNamespace(
        removed_volume_mm3=100.0, remaining_volume_mm3=900.0, warnings=(),
    )
    simulated_orders = []

    def simulate(_stock, steps, resolution_mm):
        simulated_orders.append([step[0] for step in steps])
        assert resolution_mm == pytest.approx(0.5)
        return expected

    monkeypatch.setattr(main_module, "simulate_turning_stock_sequence", simulate)
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    instance = SimpleNamespace(
        machine_type=machine,
        stock_result=object(),
        operation_records=[first, second],
        operation_toolpaths={"move-first": first_path, "move-second": second_path},
        selected_operation_id="move-first",
        selected_operation_index=lambda: 0,
        collision_report=object(),
        collision_summary=QLabel(),
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        stock_summary=QLabel(),
        file_label=QLabel(),
        refresh_operation_list=lambda selected_id=None: None,
        refresh_stock_simulation_sequence=lambda: MainWindow.refresh_stock_simulation_sequence(instance),
        refresh_scene=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
    )

    MainWindow.move_selected_operation(instance, 1)

    assert [record["id"] for record in instance.operation_records] == [
        "move-second", "move-first",
    ]
    assert simulated_orders == [[second_path, first_path]]
    assert instance.turning_simulation_result is expected
    assert "Порядок операций изменён" in instance.file_label.text()

def test_update_selected_turning_operation_recalculates_saved_history(qapp):
    machine, controls = make_lathe_controls()
    original = make_operation_record(
        "turning_od", {
            "target_diameter_mm": 30.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
        },
        "turn_cnmg_right", "Черновая", "edit-recalc",
    )
    other = make_operation_record(
        "turning_facing", {"turning_face": "front"},
        "turn_cnmg_right", "Торцевание", "edit-other",
    )
    recalculated = []
    instance = SimpleNamespace(
        selected_operation_index=lambda: 0,
        operation_records=[original, other],
        operation_toolpaths={"edit-recalc": object(), "edit-other": object()},
        selected_operation_id="edit-recalc",
        toolpath_result=object(),
        stock_result=cylindrical_stock(),
        stock_simulation_result=object(),
        turning_simulation_result=object(),
        turning_simulation_error="старое сообщение",
        collision_report=object(),
        collision_summary=QLabel(),
        capture_operation_parameters=lambda: {
            "target_diameter_mm": 31.0,
            "radial_depth_per_pass_mm": 0.4,
            "feed_rate_mm_min": 200.0,
            "spindle_rpm": 1000,
            "safe_clearance_mm": 6.0,
        },
        recalculate_active_operation_history=lambda preferred_operation_id=None: recalculated.append(
            preferred_operation_id
        ),
        refresh_scene=lambda **_kwargs: None,
        refresh_operation_list=lambda **_kwargs: None,
        refresh_project_tree=lambda: None,
        file_label=QLabel(),
        machine_type=machine,
        **controls,
    )

    MainWindow.update_selected_operation(instance)

    updated = instance.operation_records[0]
    assert updated["id"] == "edit-recalc"
    assert updated["parameters"]["target_diameter_mm"] == pytest.approx(31.0)
    assert instance.selected_operation_id == "edit-recalc"
    assert "edit-recalc" not in instance.operation_toolpaths
    assert "edit-other" in instance.operation_toolpaths
    assert recalculated == ["edit-recalc"]
    assert instance.stock_simulation_result is None
    assert instance.turning_simulation_result is None
    assert instance.turning_simulation_error is None
    assert instance.collision_report is None


def test_calculate_turning_grooving_preview_saves_operation_and_builds_remaining_profile(qapp):
    machine, controls = make_lathe_controls()
    controls["turning_strategy_combo"].setCurrentIndex(
        controls["turning_strategy_combo"].findData("turning_grooving")
    )
    stock = cylindrical_stock()
    controls["turning_target_diameter"].setDecimals(3)
    controls["turning_target_diameter"].setValue(
        stock.dimensions[0] - 2.0 * stock.allowance + 1.0
    )
    controls["turning_groove_start"].setValue(5.0)
    controls["turning_groove_width"].setValue(3.0)
    controls["turning_groove_count"].setValue(3.0)
    controls["turning_groove_pitch"].setValue(10.0)
    increment_combo = QComboBox()
    increment_combo.addItem("Не задан", None)
    increment_combo.addItem("0.001 мм", 0.001)
    increment_combo.setCurrentIndex(1)
    controls["turning_g75_input_increment"] = increment_combo
    controls["turning_g75_return"] = QDoubleSpinBox()
    controls["turning_g75_return"].setValue(0.75)
    summary, status = QLabel(), QLabel()
    grooving_tool = replace(
        TURNING_TOOL_LIBRARY["turn_cnmg_right"],
        tool_id="test_grooving_tool",
        insert_shape="GROOVING",
        cutting_width_mm=3.0,
    )
    tool_combo = QComboBox()
    tool_combo.addItem("Канавочный резец 3 мм", "test_grooving_tool")
    instance = SimpleNamespace(
        stock_result=stock,
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        capture_operation_parameters=lambda: MainWindow.capture_operation_parameters(instance),
        machine_type=machine,
        turning_form_tool_combo=tool_combo,
        available_turning_tools=lambda: {**TURNING_TOOL_LIBRARY, "test_grooving_tool": grooving_tool},
        **controls,
    )

    MainWindow.calculate_turning_preview(instance)

    assert len(instance.operation_records) == 1
    operation = instance.operation_records[0]
    assert operation["operation_type"] == "turning_grooving"
    assert operation["parameters"]["groove_width_mm"] == pytest.approx(3.0)
    assert operation["parameters"]["groove_count"] == 3
    assert operation["parameters"]["groove_pitch_mm"] == pytest.approx(10.0)
    assert operation["parameters"]["g75_input_increment_mm"] == pytest.approx(0.001)
    assert operation["parameters"]["g75_return_mm"] == pytest.approx(0.75)
    assert operation["id"] in instance.operation_toolpaths
    assert instance.turning_simulation_result is not None
    assert instance.turning_simulation_result.removed_volume_mm3 > 0
    assert "канавки" in summary.text().lower()
    assert "NC-код не сформирован" in status.text()


def test_apply_turning_grooving_parameters_restores_strategy_and_axial_band(qapp):
    machine, controls = make_lathe_controls()
    increment_combo = QComboBox()
    increment_combo.addItem("Не задан", None)
    increment_combo.addItem("0.0001 мм", 0.0001)
    controls["turning_g75_input_increment"] = increment_combo
    controls["turning_g75_return"] = QDoubleSpinBox()
    instance = SimpleNamespace(**controls)
    operation = make_operation_record(
        "turning_grooving",
        {
            "target_diameter_mm": 22.0,
            "radial_depth_per_pass_mm": 0.5,
            "groove_start_from_front_mm": 7.0,
            "groove_width_mm": 4.0,
            "groove_count": 3,
            "groove_pitch_mm": 9.0,
            "g75_input_increment_mm": 0.0001,
            "g75_return_mm": 0.75,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_grooving",
            "turning_tool_id": "turn_cnmg_right",
        },
        "turn_cnmg_right",
        "OD канавка",
        "groove-restore",
    )

    MainWindow.apply_operation_parameters(instance, operation)

    assert instance.turning_strategy_combo.currentData() == "turning_grooving"
    assert instance.turning_groove_start.value() == pytest.approx(7.0)
    assert instance.turning_groove_width.value() == pytest.approx(4.0)
    assert instance.turning_groove_count.value() == pytest.approx(3.0)
    assert instance.turning_groove_pitch.value() == pytest.approx(9.0)
    assert instance.turning_g75_input_increment.currentData() == pytest.approx(0.0001)
    assert instance.turning_g75_return.value() == pytest.approx(0.75)


def test_threading_operation_parameters_are_captured_and_restored(qapp):
    machine, controls = make_lathe_controls()
    strategy = controls["turning_strategy_combo"]
    strategy.setCurrentIndex(strategy.findData("turning_threading"))
    instance = SimpleNamespace(machine_type=machine, **controls)

    captured = MainWindow.capture_operation_parameters(instance)
    assert captured["turning_strategy"] == "turning_threading"
    assert captured["thread_pitch_mm"] == pytest.approx(1.5)
    assert captured["thread_length_mm"] == pytest.approx(20.0)
    assert captured["thread_min_cut_depth_mm"] == pytest.approx(0.05)
    assert captured["thread_finishing_passes"] == 2
    assert captured["g76_input_increment_mm"] == pytest.approx(0.001)

    operation = make_operation_record(
        "turning_threading", captured, "custom_metric_thread",
        "ISO M20x1.5", "thread-ui-restore",
    )
    MainWindow.apply_operation_parameters(instance, operation)
    assert strategy.currentData() == "turning_threading"
    assert instance.turning_thread_pitch.value() == pytest.approx(1.5)
    assert instance.turning_thread_length.value() == pytest.approx(20.0)
    assert instance.turning_g76_input_increment.currentData() == pytest.approx(0.001)


def test_parting_parameters_are_captured_and_restored(qapp):
    machine, controls = make_lathe_controls()
    strategy = controls["turning_strategy_combo"]
    strategy.setCurrentIndex(strategy.findData("turning_parting"))
    tool_combo = QComboBox()
    tool_combo.addItem("Generic PARTING 2 mm", "turn_parting_2mm")
    instance = SimpleNamespace(
        machine_type=machine,
        turning_form_tool_combo=tool_combo,
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        **controls,
    )

    captured = MainWindow.capture_operation_parameters(instance)
    assert captured["turning_strategy"] == "turning_parting"
    assert captured["parting_start_from_front_mm"] == pytest.approx(15.0)
    assert captured["parting_width_mm"] == pytest.approx(2.0)
    operation = make_operation_record(
        "turning_parting", captured, "turn_parting_2mm",
        "Отрезка 2 мм", "parting-ui-1",
    )

    MainWindow.apply_operation_parameters(instance, operation)
    assert strategy.currentData() == "turning_parting"
    assert instance.turning_parting_start.value() == pytest.approx(15.0)


def test_calculate_turning_parting_preview_shows_mesh_component_count(qapp):
    machine, controls = make_lathe_controls()
    strategy = controls["turning_strategy_combo"]
    strategy.setCurrentIndex(strategy.findData("turning_parting"))
    tool_combo = QComboBox()
    tool_combo.addItem("Generic PARTING 2 mm", "turn_parting_2mm")
    stock = cylindrical_stock()
    summary, status = QLabel(), QLabel()
    instance = SimpleNamespace(
        stock_result=stock,
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        capture_operation_parameters=lambda: MainWindow.capture_operation_parameters(instance),
        machine_type=machine,
        turning_form_tool_combo=tool_combo,
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        **controls,
    )

    MainWindow.calculate_turning_preview(instance)

    assert len(instance.operation_records) == 1
    assert instance.operation_records[0]["operation_type"] == "turning_parting"
    assert instance.turning_simulation_result is not None
    assert instance.turning_simulation_result.mesh_component_count == 2
    assert "Отрезные зазоры: 1" in summary.text()
    assert "2 отдельных связных оболочек mesh" in summary.text()
    assert "не B-rep сборка" in summary.text()
    assert "NC-код не сформирован" in status.text()


def _run_turning_fixture_check(qapp, fixture):
    from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult

    machine, controls = make_lathe_controls()
    toolpath = ToolpathResult(
        name="turning-collision-ui",
        moves=(
            ToolpathMove((10.0, 0.0, 10.0), (20.0, 0.0, 10.0), "rapid", 0.0),
        ),
        pass_levels_mm=(),
        lane_count=1,
        stepover_mm=0.0,
        estimated_time_seconds=1.0,
        warnings=(),
    )
    clearance = QDoubleSpinBox()
    clearance.setRange(0.0, 100.0)
    clearance.setValue(0.0)
    summary = QLabel()
    instance = SimpleNamespace(
        stock_result=object(),
        toolpath_result=toolpath,
        operation_records=[{
            "id": "turning-collision",
            "operation_type": "turning_parting",
            "tool_id": "turn_parting_2mm",
        }],
        selected_operation_id="turning-collision",
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        fixture_boxes=[fixture],
        collision_clearance=clearance,
        collision_report=None,
        collision_summary=summary,
        file_label=QLabel(),
    )
    MainWindow.run_collision_check(instance)
    return instance


def test_turning_collision_result_shows_limits_when_no_fixture_intersection_is_found(qapp):
    from zentrix_cam.collision_validation import FixtureBox

    instance = _run_turning_fixture_check(
        qapp,
        FixtureBox("far-fixture", "Удалённый зажим", (1000, 1010, 1000, 1010, 1000, 1010)),
    )

    assert instance.collision_report is not None
    assert instance.collision_report.is_clear
    assert "На проверенных положениях пересечений не найдено" in instance.collision_summary.text()
    assert "ОГРАНИЧЕНИЯ УПРОЩЁННОЙ ПРОВЕРКИ" in instance.collision_summary.text()
    assert "Ориентация резца" in instance.collision_summary.text()
    assert "патрон, кулачки" in instance.collision_summary.text()
    assert instance.collision_summary.styleSheet() == ""
    assert "Ориентация резца" in instance.collision_summary.toolTip()


def test_turning_collision_result_shows_limits_when_possible_collision_is_found(qapp):
    from zentrix_cam.collision_validation import FixtureBox

    instance = _run_turning_fixture_check(
        qapp,
        FixtureBox("near-fixture", "Зажим рядом с траекторией", (0, 1, -1, 1, 9, 11)),
    )

    assert instance.collision_report is not None
    assert not instance.collision_report.is_clear
    assert "3D-ПРОВЕРКА: ВОЗМОЖНЫЕ СТОЛКНОВЕНИЯ" in instance.collision_summary.text()
    assert "ОГРАНИЧЕНИЯ УПРОЩЁННОЙ ПРОВЕРКИ" in instance.collision_summary.text()
    assert "не моделируются" in instance.collision_summary.text()


def _portable_tool_library_samples():
    from dataclasses import replace
    from zentrix_cam.cam_library import ToolDefinition

    milling = ToolDefinition(
        "custom_portable_test",
        "Portable UI end mill",
        "end_mill",
        8.0,
        4,
        12000,
        2400.0,
        30.0,
        "BT40 ER25",
        "Portable UI test tool",
        True,
    )
    turning = replace(
        TURNING_TOOL_LIBRARY["turn_parting_2mm"],
        tool_id="turn_custom_portable_test",
        name="Portable UI PARTING",
    )
    return milling, turning


def test_main_window_exports_user_tool_library_to_ztlib(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from zentrix_cam.cam_library import TOOL_LIBRARY
    from zentrix_cam.tool_library_io import read_tool_library

    milling, turning = _portable_tool_library_samples()
    destination = tmp_path / "portable-tools.ztlib"
    instance = SimpleNamespace(
        custom_tools={milling.tool_id: milling},
        custom_turning_tools={turning.tool_id: turning},
        file_label=QLabel(),
    )
    messages = []
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(destination), ""),
    )
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *args, **kwargs: messages.append((args, kwargs)),
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: pytest.fail(str(args)),
    )

    MainWindow.export_tool_library(instance)

    imported_milling, imported_turning = read_tool_library(destination)
    assert imported_milling == {milling.tool_id: milling}
    assert imported_turning == {turning.tool_id: turning}
    assert set(imported_milling).isdisjoint(TOOL_LIBRARY)
    assert "экспортирована" in instance.file_label.text().lower()
    assert messages


def test_main_window_imports_both_tool_families_after_full_validation(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from zentrix_cam.cam_library import TOOL_LIBRARY
    from zentrix_cam.tool_library_io import write_tool_library

    milling, turning = _portable_tool_library_samples()
    source = tmp_path / "portable-tools.ztlib"
    write_tool_library(source, [milling], [turning])

    class _SelectedTool:
        def __init__(self, value):
            self.value = value

        def currentData(self):
            return self.value

    instance = SimpleNamespace(
        custom_tools={},
        custom_turning_tools={},
        file_label=QLabel(),
        tool_combo=_SelectedTool("em10"),
        turning_form_tool_combo=_SelectedTool("turn_cnmg_right"),
    )
    instance.available_tools = lambda: {**TOOL_LIBRARY, **instance.custom_tools}
    instance.available_turning_tools = lambda: {
        **TURNING_TOOL_LIBRARY, **instance.custom_turning_tools
    }
    refreshed = []
    instance.refresh_tool_combo = lambda selected=None: refreshed.append(("mill", selected))
    instance.refresh_turning_tool_combo = lambda selected=None: refreshed.append(("lathe", selected))
    instance.refresh_project_tree = lambda: refreshed.append(("tree", None))

    messages = []
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(source), ""),
    )
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda *args, **kwargs: messages.append((args, kwargs)),
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: pytest.fail(str(args)),
    )

    MainWindow.import_tool_library(instance)

    assert instance.custom_tools == {milling.tool_id: milling}
    assert instance.custom_turning_tools == {turning.tool_id: turning}
    assert ("mill", "em10") in refreshed
    assert ("lathe", "turn_cnmg_right") in refreshed
    assert ("tree", None) in refreshed
    assert "импортирована библиотека" in instance.file_label.text().lower()
    assert messages


def test_main_window_rejects_mixed_library_without_partial_import(qapp, tmp_path, monkeypatch):
    import json
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from zentrix_cam.cam_library import TOOL_LIBRARY, tool_to_record
    from zentrix_cam.turning_tools import turning_tool_to_record

    milling, turning = _portable_tool_library_samples()
    duplicate_name_turning = replace(
        turning,
        tool_id="turn_custom_conflicting_name",
        name=TURNING_TOOL_LIBRARY["turn_parting_2mm"].name.upper(),
    )
    source = tmp_path / "mixed-conflict.ztlib"
    source.write_text(json.dumps({
        "format": "zentrix-cam-tool-library",
        "schema_version": 1,
        "milling_tools": [tool_to_record(milling)],
        "turning_tools": [turning_tool_to_record(duplicate_name_turning)],
    }, ensure_ascii=False), encoding="utf-8")

    class _SelectedTool:
        def currentData(self):
            return None

    instance = SimpleNamespace(
        custom_tools={},
        custom_turning_tools={},
        file_label=QLabel(),
        tool_combo=_SelectedTool(),
        turning_form_tool_combo=_SelectedTool(),
        available_tools=lambda: TOOL_LIBRARY,
        available_turning_tools=lambda: TURNING_TOOL_LIBRARY,
        refresh_tool_combo=lambda *_args: pytest.fail("No partial import allowed"),
        refresh_turning_tool_combo=lambda *_args: pytest.fail("No partial import allowed"),
        refresh_project_tree=lambda: pytest.fail("No partial import allowed"),
    )
    warnings = []
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(source), ""),
    )
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: warnings.append((args, kwargs)),
    )

    MainWindow.import_tool_library(instance)

    assert instance.custom_tools == {}
    assert instance.custom_turning_tools == {}
    assert warnings
    assert "уже используется" in str(warnings[0][0][-1]).lower()


def test_tapered_od_preview_persists_rear_diameter_and_builds_axisymmetric_profile(qapp):
    machine, controls = make_lathe_controls()
    controls["turning_target_diameter"].setValue(30.0)
    controls["turning_target_diameter_rear"].setValue(31.0)
    summary, status = QLabel(), QLabel()
    stock = cylindrical_stock()
    instance = SimpleNamespace(
        stock_result=stock,
        current_machine=lambda: MACHINE_LIBRARY["lathe"],
        stock_simulation_result=None,
        turning_simulation_result=None,
        turning_simulation_error=None,
        refresh_scene=lambda **_kwargs: None,
        stock_summary=summary,
        file_label=status,
        refresh_project_tree=lambda: None,
        refresh_operation_list=lambda **_kwargs: None,
        operation_records=[],
        operation_count=0,
        operation_toolpaths={},
        selected_operation_id=None,
        machine_type=machine,
        **controls,
    )
    instance.capture_operation_parameters = lambda: MainWindow.capture_operation_parameters(instance)
    MainWindow.calculate_turning_preview(instance)
    record = instance.operation_records[0]
    cuts = [move for move in instance.toolpath_result.moves if move.motion == "cut"]
    assert record["operation_type"] == "turning_od"
    assert record["parameters"]["target_diameter_rear_mm"] == pytest.approx(31.0)
    assert "Конус OD (Z− → Z+)" in summary.text()
    assert all(move.end[0] > move.start[0] for move in cuts)
    assert instance.turning_simulation_result is not None
    sim = instance.turning_simulation_result
    front = int(abs(sim.z_values_mm - stock.bounds[4]).argmin())
    rear = int(abs(sim.z_values_mm - stock.bounds[5]).argmin())
    assert sim.outer_radius_mm[front] == pytest.approx(15.0)
    assert sim.outer_radius_mm[rear] == pytest.approx(15.5)
    assert "NC-код не сформирован" in status.text()


def test_rear_diameter_field_is_visible_for_longitudinal_od_and_id_strategies(qapp):
    window = MainWindow()
    try:
        assert window.turning_operation_group.layout().isRowVisible(window.turning_target_diameter_rear)
        index = window.turning_strategy_combo.findData("turning_id")
        assert index >= 0
        window.turning_strategy_combo.setCurrentIndex(index)
        assert window.turning_operation_group.layout().isRowVisible(window.turning_target_diameter_rear)
        index = window.turning_strategy_combo.findData("turning_facing")
        assert index >= 0
        window.turning_strategy_combo.setCurrentIndex(index)
        assert not window.turning_operation_group.layout().isRowVisible(window.turning_target_diameter_rear)
        index = window.turning_strategy_combo.findData("turning_od")
        window.turning_strategy_combo.setCurrentIndex(index)
        assert window.turning_operation_group.layout().isRowVisible(window.turning_target_diameter_rear)
    finally:
        window.close()
        qapp.processEvents()


def test_large_id_diameters_are_preserved_when_selecting_id_strategy(qapp):
    window = MainWindow()
    try:
        window.turning_initial_bore.setValue(40.0)
        window.turning_target_diameter.setValue(50.0)
        window.turning_target_diameter_rear.setValue(52.0)
        index = window.turning_strategy_combo.findData("turning_id")
        assert index >= 0

        window.turning_strategy_combo.setCurrentIndex(index)

        assert window.turning_initial_bore.value() == pytest.approx(40.0)
        assert window.turning_target_diameter.value() == pytest.approx(50.0)
        assert window.turning_target_diameter_rear.value() == pytest.approx(52.0)
    finally:
        window.close()
        qapp.processEvents()
