from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QWidget

from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.mark.parametrize(
    ("strategy", "visible_fields"),
    [
        ("facing", {"stepover", "depth_per_pass"}),
        ("pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height"}),
        ("circular_pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "circular_pocket_diameter"}),
        ("contour", {"depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height", "contour_mode", "contour_corner_radius"}),
        ("slot", {"depth_per_pass", "slot_start_x", "slot_start_y", "slot_end_x", "slot_end_y"}),
        ("drilling", {"slot_start_x", "slot_start_y", "drill_columns", "drill_rows", "drill_spacing_x", "drill_spacing_y"}),
    ],
)
def test_strategy_only_shows_relevant_parameters(qapp, strategy, visible_fields):
    widget = QWidget()
    form = QFormLayout(widget)
    controls = {}
    names = (
        "stepover", "depth_per_pass", "feature_center_x", "feature_center_y",
        "pocket_width", "pocket_height", "circular_pocket_diameter",
        "contour_mode", "contour_corner_radius", "slot_start_x", "slot_start_y",
        "slot_end_x", "slot_end_y", "drill_columns", "drill_rows",
        "drill_spacing_x", "drill_spacing_y",
    )
    for name in names:
        control = QDoubleSpinBox()
        controls[name] = control
        form.addRow(name, control)
    combo = QComboBox()
    combo.addItem(strategy, strategy)
    combo.setCurrentIndex(0)
    instance = SimpleNamespace(
        operation_strategy=combo,
        operation_form=form,
        **controls,
    )

    MainWindow.update_operation_parameter_visibility(instance)

    for name, control in controls.items():
        assert form.isRowVisible(control) is (name in visible_fields)


@pytest.mark.parametrize("machine_type", ["lathe", "mill_turn"])
def test_non_milling_machine_locks_2p5d_controls(qapp, machine_type):
    from PySide6.QtWidgets import QLabel, QPushButton, QGroupBox

    machine = QComboBox()
    machine.addItem(machine_type, machine_type)
    profile = QComboBox()
    profile.addItem("FANUC Milling", "fanuc_milling")
    controls = [QDoubleSpinBox(), QDoubleSpinBox()]
    path_button = QPushButton()
    export_button = QPushButton()
    note = QLabel()
    stock_type = QComboBox()
    stock_type.addItem("Прямоугольная", "block")
    stock_type.addItem("Цилиндрическая", "cylinder")
    instance = SimpleNamespace(
        machine_type=machine,
        milling_operation_controls=controls,
        path_button=path_button,
        export_nc_button=export_button,
        operation_capability_note=note,
        turning_operation_group=QGroupBox(),
        stock_type=stock_type,
        check_collisions_button=QPushButton(),
        check_mesh_collisions_button=QPushButton(),
    )

    MainWindow.update_machine_capability_ui(instance)

    assert all(not control.isEnabled() for control in controls)
    assert path_button.isEnabled() is (machine_type == "lathe")
    assert export_button.isEnabled() is (machine_type == "lathe")
    assert instance.turning_operation_group.isEnabled() is (machine_type == "lathe")
    assert not instance.check_collisions_button.isEnabled()
    assert not instance.check_mesh_collisions_button.isEnabled()
    assert stock_type.isEnabled() is (machine_type != "lathe")
    assert stock_type.currentData() == ("cylinder" if machine_type == "lathe" else "block")
    assert note.text()


def test_milling_machine_enables_2p5d_controls(qapp):
    from PySide6.QtWidgets import QLabel, QPushButton, QGroupBox

    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    controls = [QDoubleSpinBox(), QDoubleSpinBox()]
    path_button = QPushButton()
    export_button = QPushButton()
    note = QLabel()
    stock_type = QComboBox()
    stock_type.addItem("Прямоугольная", "block")
    stock_type.addItem("Цилиндрическая", "cylinder")
    instance = SimpleNamespace(
        machine_type=machine,
        milling_operation_controls=controls,
        path_button=path_button,
        export_nc_button=export_button,
        operation_capability_note=note,
        turning_operation_group=QGroupBox(),
        stock_type=stock_type,
        check_collisions_button=QPushButton(),
        check_mesh_collisions_button=QPushButton(),
    )

    MainWindow.update_machine_capability_ui(instance)

    assert all(control.isEnabled() for control in controls)
    assert path_button.isEnabled()
    assert export_button.isEnabled()
    assert instance.check_collisions_button.isEnabled()
    assert instance.check_mesh_collisions_button.isEnabled()
    assert "2.5D" in note.text()


def test_calculate_toolpath_rejects_unsupported_mill_turn_machine(
    qapp, monkeypatch
):
    from PySide6.QtWidgets import QMessageBox

    machine = QComboBox()
    machine.addItem("Токарно-фрезерный", "mill_turn")
    messages = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *args: messages.append(args)
    )
    instance = SimpleNamespace(
        stock_result=object(),
        toolpath_result=object(),
        stock_simulation_result=object(),
        refresh_scene=lambda **_kwargs: None,
        machine_type=machine,
    )

    MainWindow.calculate_toolpath(instance)

    assert instance.toolpath_result is None
    assert instance.stock_simulation_result is None
    assert messages
    assert "2.5D" in messages[0][2]


def test_calculate_toolpath_routes_lathe_to_od_preview(qapp):
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    calls = []
    instance = SimpleNamespace(
        machine_type=machine,
        calculate_turning_preview=lambda **_kwargs: calls.append("turning"),
    )

    MainWindow.calculate_toolpath(instance)

    assert calls == ["turning"]


def test_fanuc_export_routes_lathe_to_turning_post(qapp):
    machine = QComboBox()
    machine.addItem("Токарный", "lathe")
    calls = []
    instance = SimpleNamespace(
        machine_type=machine,
        export_fanuc_turning_nc=lambda: calls.append("turning-post"),
    )

    MainWindow.export_fanuc_nc(instance)

    assert calls == ["turning-post"]
