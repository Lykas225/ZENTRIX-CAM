from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QWidget,
    QGroupBox, QLabel, QPushButton, QVBoxLayout,
)

from zentrix_cam.main import MainWindow

@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app

@pytest.mark.parametrize(
    ("strategy", "visible_fields"),
    [
        ("facing", {"stepover", "depth_per_pass", "facing_entry_mode"}),
        ("pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height"}),
        ("circular_pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "circular_pocket_diameter"}),
        ("circular_contour", {"depth_per_pass", "feature_center_x", "feature_center_y", "circular_contour_diameter", "circular_contour_mode", "circular_contour_chord_tolerance", "circular_contour_entry_mode"}),
        ("contour", {"depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height", "contour_mode", "contour_corner_radius"}),
        ("slot", {"depth_per_pass", "slot_start_x", "slot_start_y", "slot_end_x", "slot_end_y"}),
        ("drilling", {"drill_pattern_mode", "drill_start_x", "drill_start_y", "drill_peck_mode", "drill_columns", "drill_rows", "drill_spacing_x", "drill_spacing_y", "drill_peck_depth", "drill_point_angle"}),
        ("roughing_3d", {"stepover", "depth_per_pass", "roughing_resolution", "roughing_stock_to_leave"}),
    ],
)
def test_strategy_only_shows_relevant_parameters(qapp, strategy, visible_fields):
    widget = QWidget()
    form = QFormLayout(widget)
    controls = {}
    names = (
        "stepover", "depth_per_pass", "facing_entry_mode", "feature_center_x", "feature_center_y",
        "pocket_width", "pocket_height", "circular_pocket_diameter",
        "circular_contour_diameter", "circular_contour_mode", "circular_contour_chord_tolerance", "circular_contour_entry_mode",
        "contour_mode", "contour_corner_radius", "slot_start_x", "slot_start_y",
        "slot_end_x", "slot_end_y", "drill_columns", "drill_rows",
        "roughing_resolution", "roughing_stock_to_leave",
        "drill_start_x", "drill_start_y", "drill_spacing_x", "drill_spacing_y",
        "drill_circle_center_x", "drill_circle_center_y", "drill_circle_diameter",
        "drill_hole_count", "drill_start_angle",
        "drill_peck_depth", "drill_point_angle",
        "roughing_resolution", "roughing_stock_to_leave",
    )
    for name in names:
        control = QDoubleSpinBox()
        controls[name] = control
        form.addRow(name, control)
    combo = QComboBox()
    combo.addItem(strategy, strategy)
    combo.setCurrentIndex(0)
    peck_mode = QComboBox()
    peck_mode.addItem("Прямое сверление", False)
    peck_mode.addItem("Peck", True)
    peck_mode.setCurrentIndex(1)
    pattern_mode = QComboBox()
    pattern_mode.addItem("Прямоугольный", "rectangular")
    pattern_mode.addItem("PCD", "circular")
    controls["drill_peck_mode"] = peck_mode
    controls["drill_pattern_mode"] = pattern_mode
    form.addRow("drill_peck_mode", peck_mode)
    form.addRow("drill_pattern_mode", pattern_mode)
    instance = SimpleNamespace(
        operation_strategy=combo,
        operation_form=form,
        **controls,
    )

    MainWindow.update_operation_parameter_visibility(instance)

    for name, control in controls.items():
        assert form.isRowVisible(control) is (name in visible_fields)

def test_peck_depth_is_hidden_when_direct_drilling_is_selected(qapp):
    widget = QWidget()
    form = QFormLayout(widget)
    controls = {}
    names = (
        "stepover", "depth_per_pass", "facing_entry_mode", "feature_center_x", "feature_center_y",
        "pocket_width", "pocket_height", "circular_pocket_diameter",
        "circular_contour_diameter", "circular_contour_mode", "circular_contour_chord_tolerance", "circular_contour_entry_mode",
        "contour_mode", "contour_corner_radius", "slot_start_x", "slot_start_y",
        "slot_end_x", "slot_end_y", "drill_start_x", "drill_start_y",
        "drill_columns", "drill_rows", "drill_spacing_x", "drill_spacing_y",
        "drill_circle_center_x", "drill_circle_center_y", "drill_circle_diameter",
        "drill_hole_count", "drill_start_angle",
        "drill_peck_depth", "drill_point_angle",
    )
    for name in names:
        control = QDoubleSpinBox()
        controls[name] = control
        form.addRow(name, control)
    strategy = QComboBox()
    strategy.addItem("Сверление", "drilling")
    mode = QComboBox()
    mode.addItem("Прямое сверление", False)
    mode.addItem("Peck", True)
    mode.setCurrentIndex(0)
    controls["drill_peck_mode"] = mode
    pattern_mode = QComboBox()
    pattern_mode.addItem("Прямоугольный", "rectangular")
    pattern_mode.addItem("PCD", "circular")
    controls["drill_pattern_mode"] = pattern_mode
    form.addRow("Режим", mode)
    form.addRow("Шаблон", pattern_mode)
    instance = SimpleNamespace(
        operation_strategy=strategy,
        operation_form=form,
        **controls,
    )

    MainWindow.update_operation_parameter_visibility(instance)

    assert form.isRowVisible(mode)
    assert not form.isRowVisible(controls["facing_entry_mode"])
    assert not form.isRowVisible(controls["drill_peck_depth"])
    assert form.isRowVisible(controls["drill_start_x"])
    assert form.isRowVisible(controls["drill_start_y"])
    assert form.isRowVisible(controls["drill_point_angle"])

def _machine_capability_instance(machine_type):
    machine = QComboBox()
    machine.addItem(machine_type, machine_type)
    stock = QComboBox()
    stock.addItem("Прямоугольная", "block")
    stock.addItem("Цилиндрическая", "cylinder")
    post_profile = QComboBox()
    profile_id = {
        "mill": "fanuc_milling",
        "lathe": "fanuc_turning",
        "mill_turn": "doosan_mill_turn_fanuc",
    }[machine_type]
    post_profile.addItem(profile_id, profile_id)

    fixture_group = QGroupBox()
    fixture_layout = QVBoxLayout(fixture_group)
    mesh_label = QLabel("3D-препятствия")
    mesh_note = QLabel("Импортированные замкнутые сетки")
    fixture_layout.addWidget(mesh_label)
    fixture_layout.addWidget(mesh_note)

    fixture_form = QFormLayout()
    holder_diameter = QDoubleSpinBox()
    holder_length = QDoubleSpinBox()
    fixture_form.addRow("Диаметр державки", holder_diameter)
    fixture_form.addRow("Длина державки", holder_length)

    nc_form = QFormLayout()
    nc_tool_number = QDoubleSpinBox()
    nc_length_offset = QDoubleSpinBox()
    nc_form.addRow("T", nc_tool_number)
    nc_form.addRow("H", nc_length_offset)

    return SimpleNamespace(
        machine_type=machine,
        post_profile_combo=post_profile,
        milling_operation_controls=[QDoubleSpinBox(), QDoubleSpinBox()],
        milling_tool_group=QGroupBox(),
        milling_operation_group=QGroupBox(),
        turning_operation_group=QGroupBox(),
        fixture_group=fixture_group,
        fixture_form=fixture_form,
        post_group=QGroupBox(),
        nc_group=QGroupBox(),
        nc_note=QLabel(),
        nc_form=nc_form,
        nc_tool_number=nc_tool_number,
        nc_length_offset=nc_length_offset,
        holder_diameter=holder_diameter,
        holder_length=holder_length,
        mesh_obstacle_label=mesh_label,
        mesh_obstacle_list=QComboBox(),
        add_mesh_obstacle_button=QPushButton(),
        remove_mesh_obstacle_button=QPushButton(),
        check_collisions_button=QPushButton(),
        check_mesh_collisions_button=QPushButton(),
        stock_type=stock,
        path_button=QPushButton(),
        export_nc_button=QPushButton(),
        operation_capability_note=QLabel(),
        machine_capability_note=QLabel(),
    )

@pytest.mark.parametrize("machine_type", ["lathe", "mill_turn"])
def test_non_milling_machine_locks_2p5d_controls(qapp, machine_type):
    instance = _machine_capability_instance(machine_type)

    MainWindow.update_machine_capability_ui(instance)

    assert all(not control.isEnabled() for control in instance.milling_operation_controls)
    assert instance.path_button.isEnabled() is (machine_type == "lathe")
    assert instance.export_nc_button.isEnabled() is (machine_type == "lathe")
    assert instance.turning_operation_group.isEnabled() is (machine_type == "lathe")
    assert instance.milling_tool_group.isHidden() is (machine_type != "mill_turn")
    assert instance.milling_operation_group.isHidden() is (machine_type != "mill_turn")
    assert not instance.turning_operation_group.isHidden()
    assert instance.check_collisions_button.isEnabled() is (machine_type == "lathe")
    assert not instance.check_mesh_collisions_button.isEnabled()
    assert not instance.stock_type.isEnabled()
    assert instance.stock_type.currentData() == "cylinder"
    assert instance.machine_capability_note.text()

def test_milling_machine_enables_2p5d_controls(qapp):
    instance = _machine_capability_instance("mill")

    MainWindow.update_machine_capability_ui(instance)

    assert all(control.isEnabled() for control in instance.milling_operation_controls)
    assert instance.path_button.isEnabled()
    assert instance.export_nc_button.isEnabled()
    assert not instance.milling_tool_group.isHidden()
    assert not instance.milling_operation_group.isHidden()
    assert instance.turning_operation_group.isHidden()
    assert not instance.fixture_group.isHidden()
    assert instance.check_collisions_button.isEnabled()
    assert instance.check_mesh_collisions_button.isEnabled()
    assert instance.stock_type.isEnabled()
    assert instance.stock_type.currentData() == "block"
    assert "2.5D" in instance.machine_capability_note.text()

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

def test_restoring_partial_milling_record_resets_missing_controls_to_defaults(qapp):
    from zentrix_cam.main import MainWindow

    strategy = QComboBox()
    strategy.addItem("Торцевание", "facing")
    tool = QComboBox()
    tool.addItem("EM10", "em10")
    contour = QComboBox()
    contour.addItem("Внешний контур", "external")
    circular_contour = QComboBox()
    circular_contour.addItem("Внешний круговой профиль", "external")
    circular_contour.addItem("Внутренний круговой профиль", "internal")
    circular_contour.setCurrentIndex(1)
    circular_contour_entry = QComboBox()
    circular_contour_entry.addItem("Вертикальный", "vertical")
    circular_contour_entry.addItem("Спиральный", "helix")
    circular_contour_entry.setCurrentIndex(1)

    values = {
        "stepover": (QDoubleSpinBox(), 40.0, 70.0),
        "total_depth": (QDoubleSpinBox(), 0.5, 6.0),
        "depth_per_pass": (QDoubleSpinBox(), 0.5, 4.0),
        "feed_rate": (QDoubleSpinBox(), 500.0, 9000.0),
        "spindle_rpm": (QDoubleSpinBox(), 1000.0, 3000.0),
        "safe_clearance": (QDoubleSpinBox(), 5.0, 18.0),
        "feature_center_x": (QDoubleSpinBox(), 0.0, 40.0),
        "feature_center_y": (QDoubleSpinBox(), 0.0, 41.0),
        "pocket_width": (QDoubleSpinBox(), 30.0, 80.0),
        "pocket_height": (QDoubleSpinBox(), 20.0, 70.0),
        "circular_pocket_diameter": (QDoubleSpinBox(), 20.0, 60.0),
        "circular_contour_diameter": (QDoubleSpinBox(), 30.0, 82.0),
        "circular_contour_chord_tolerance": (QDoubleSpinBox(), 0.05, 0.6),
        "contour_corner_radius": (QDoubleSpinBox(), 3.0, 12.0),
        "slot_start_x": (QDoubleSpinBox(), -5.0, -30.0),
        "slot_start_y": (QDoubleSpinBox(), 0.0, 13.0),
        "slot_end_x": (QDoubleSpinBox(), 5.0, 30.0),
        "slot_end_y": (QDoubleSpinBox(), 0.0, 14.0),
        "drill_columns": (QDoubleSpinBox(), 2.0, 7.0),
        "drill_rows": (QDoubleSpinBox(), 2.0, 8.0),
        "drill_spacing_x": (QDoubleSpinBox(), 20.0, 45.0),
        "drill_spacing_y": (QDoubleSpinBox(), 20.0, 46.0),
        "drill_start_x": (QDoubleSpinBox(), -5.0, 30.0),
        "drill_start_y": (QDoubleSpinBox(), 0.0, 31.0),
        "drill_circle_center_x": (QDoubleSpinBox(), 0.0, 101.0),
        "drill_circle_center_y": (QDoubleSpinBox(), 0.0, 102.0),
        "drill_circle_diameter": (QDoubleSpinBox(), 18.0, 103.0),
        "drill_hole_count": (QDoubleSpinBox(), 4.0, 104.0),
        "drill_start_angle": (QDoubleSpinBox(), 0.0, 105.0),
        "drill_peck_depth": (QDoubleSpinBox(), 2.0, 9.0),
        "drill_point_angle": (QDoubleSpinBox(), 118.0, 95.0),
    }
    for control, _default, stale in values.values():
        control.setRange(-100000, 100000)
        control.setValue(stale)

    peck_mode = QComboBox()
    peck_mode.addItem("Прямое сверление", False)
    peck_mode.addItem("Peck", True)
    peck_mode.setCurrentIndex(1)
    pattern_mode = QComboBox()
    pattern_mode.addItem("Прямоугольный", "rectangular")
    pattern_mode.addItem("PCD", "circular")
    pattern_mode.setCurrentIndex(1)
    instance = SimpleNamespace(
        operation_strategy=strategy,
        tool_combo=tool,
        contour_mode=contour,
        circular_contour_mode=circular_contour,
        circular_contour_entry_mode=circular_contour_entry,
        drill_peck_mode=peck_mode,
        drill_pattern_mode=pattern_mode,
        **{
            "stepover": values["stepover"][0],
            "total_depth": values["total_depth"][0],
            "depth_per_pass": values["depth_per_pass"][0],
            "feed_rate": values["feed_rate"][0],
            "spindle_rpm": values["spindle_rpm"][0],
            "safe_clearance": values["safe_clearance"][0],
            "feature_center_x": values["feature_center_x"][0],
            "feature_center_y": values["feature_center_y"][0],
            "pocket_width": values["pocket_width"][0],
            "pocket_height": values["pocket_height"][0],
            "circular_pocket_diameter": values["circular_pocket_diameter"][0],
            "circular_contour_diameter": values["circular_contour_diameter"][0],
            "circular_contour_chord_tolerance": values["circular_contour_chord_tolerance"][0],
            "contour_corner_radius": values["contour_corner_radius"][0],
            "slot_start_x": values["slot_start_x"][0],
            "slot_start_y": values["slot_start_y"][0],
            "slot_end_x": values["slot_end_x"][0],
            "slot_end_y": values["slot_end_y"][0],
            "drill_columns": values["drill_columns"][0],
            "drill_rows": values["drill_rows"][0],
            "drill_spacing_x": values["drill_spacing_x"][0],
            "drill_spacing_y": values["drill_spacing_y"][0],
            "drill_start_x": values["drill_start_x"][0],
            "drill_start_y": values["drill_start_y"][0],
            "drill_circle_center_x": values["drill_circle_center_x"][0],
            "drill_circle_center_y": values["drill_circle_center_y"][0],
            "drill_circle_diameter": values["drill_circle_diameter"][0],
            "drill_hole_count": values["drill_hole_count"][0],
            "drill_start_angle": values["drill_start_angle"][0],
            "drill_peck_depth": values["drill_peck_depth"][0],
            "drill_point_angle": values["drill_point_angle"][0],
        },
    )

    MainWindow.apply_operation_parameters(
        instance,
        {
            "operation_type": "facing",
            "tool_id": "em10",
            "parameters": {"total_depth_mm": 2.0},
        },
    )

    for name, (control, default, _stale) in values.items():
        expected = 2.0 if name == "total_depth" else default
        assert control.value() == pytest.approx(expected)
    assert contour.currentData() == "external"
    assert circular_contour.currentData() == "external"
    assert circular_contour_entry.currentData() == "vertical"
    assert peck_mode.currentData() is False
    assert pattern_mode.currentData() == "rectangular"

def test_restoring_partial_turning_record_resets_missing_controls_to_defaults(qapp):
    from zentrix_cam.main import MainWindow

    strategy = QComboBox()
    strategy.addItem("OD", "turning_od")
    strategy.addItem("Торцевание", "turning_facing")
    strategy.addItem("ID", "turning_id")
    face = QComboBox()
    face.addItem("Передний торец", "front")
    face.addItem("Задний торец", "back")

    values = {
        "target_diameter": (QDoubleSpinBox(), 30.0, 85.0),
        "radial_step": (QDoubleSpinBox(), 0.5, 6.0),
        "initial_bore": (QDoubleSpinBox(), 14.0, 65.0),
        "bore_depth": (QDoubleSpinBox(), 20.0, 75.0),
        "feed": (QDoubleSpinBox(), 200.0, 1500.0),
        "rpm": (QDoubleSpinBox(), 1000.0, 5000.0),
        "clearance": (QDoubleSpinBox(), 5.0, 22.0),
    }
    for control, _default, stale in values.values():
        control.setRange(0, 100000)
        control.setValue(stale)

    refreshed = []
    instance = SimpleNamespace(
        turning_strategy_combo=strategy,
        turning_face_combo=face,
        turning_target_diameter=values["target_diameter"][0],
        turning_radial_step=values["radial_step"][0],
        turning_initial_bore=values["initial_bore"][0],
        turning_bore_depth=values["bore_depth"][0],
        turning_feed=values["feed"][0],
        turning_rpm=values["rpm"][0],
        turning_clearance=values["clearance"][0],
        refresh_turning_tool_combo=lambda tool_id: refreshed.append(tool_id),
    )

    MainWindow.apply_operation_parameters(
        instance,
        {
            "operation_type": "turning_od",
            "tool_id": "turn_cnmg_right",
            "parameters": {"target_diameter_mm": 24.0},
        },
    )

    for name, (control, default, _stale) in values.items():
        expected = 24.0 if name == "target_diameter" else default
        assert control.value() == pytest.approx(expected)
    assert face.currentData() == "front"
    assert refreshed == ["turn_cnmg_right"]

def test_open_project_keeps_current_model_when_candidate_cad_preparation_fails(
    monkeypatch, tmp_path
):
    import zentrix_cam.main as main_module

    candidate_model = tmp_path / "candidate.step"
    candidate_model.write_text("invalid CAD payload", encoding="utf-8")
    project_data = {
        "part": {
            "path": str(candidate_model),
            "source_units": "mm",
        }
    }

    monkeypatch.setattr(
        main_module.QFileDialog,
        "getOpenFileName",
        lambda *args: (str(tmp_path / "candidate.zcam"), ""),
    )
    monkeypatch.setattr(
        main_module,
        "load_cam_project",
        lambda _filename: project_data,
    )
    monkeypatch.setattr(
        main_module,
        "find_missing_project_files",
        lambda _data: [],
    )

    def fail_preparation(_filename, _source_units):
        raise RuntimeError("CAD preparation failed")

    monkeypatch.setattr(
        MainWindow,
        "prepare_cad_import",
        staticmethod(fail_preparation),
        raising=False,
    )
    errors = []
    monkeypatch.setattr(
        main_module.QMessageBox,
        "critical",
        staticmethod(lambda *_args: errors.append(_args[-1])),
    )

    existing_mesh = object()
    window = SimpleNamespace(
        mesh=existing_mesh,
        part_path="current-part.step",
    )

    MainWindow.open_project(window)

    assert window.mesh is existing_mesh
    assert window.part_path == "current-part.step"
    assert errors == ["CAD preparation failed"]

@pytest.mark.parametrize(
    ("machine_type", "profile_id", "expected_enabled"),
    [
        ("mill", "fanuc_milling", True),
        ("mill", "doosan_vmc_fanuc", False),
        ("mill", "fanuc_incremental", False),
        ("lathe", "fanuc_turning", True),
        ("lathe", "doosan_turning", False),
        ("mill_turn", "doosan_mill_turn_fanuc", False),
        ("mill", None, False),
    ],
)
def test_nc_export_is_enabled_only_for_implemented_machine_profiles(
    qapp, machine_type, profile_id, expected_enabled
):
    machine = QComboBox()
    machine.addItem(machine_type, machine_type)
    profile = QComboBox()
    profile.addItem("profile", profile_id)
    button = QPushButton()
    instance = SimpleNamespace(
        machine_type=machine,
        post_profile_combo=profile,
        export_nc_button=button,
    )

    MainWindow.update_nc_export_availability(instance)

    assert button.isEnabled() is expected_enabled
    if expected_enabled:
        assert "PREVIEW" in button.text() or "ПРЕДПРОСМОТР" in button.text()
        assert "не проверено" in button.toolTip()
    else:
        assert "НЕДОСТУПЕН" in button.text()
        assert "каталожными метаданными" in button.toolTip()


def test_nc_export_fails_closed_when_profile_selector_is_missing(qapp):
    machine = QComboBox()
    machine.addItem("Фрезерный", "mill")
    button = QPushButton()
    instance = SimpleNamespace(
        machine_type=machine,
        export_nc_button=button,
    )

    MainWindow.update_nc_export_availability(instance)

    assert not button.isEnabled()
    assert "НЕДОСТУПЕН" in button.text()
