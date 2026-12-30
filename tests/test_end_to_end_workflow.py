import pyvista as pv
import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from zentrix_cam.collision_validation import FixtureBox, check_fixture_collisions
from zentrix_cam.cam_project import load_cam_project, save_cam_project
from zentrix_cam.fanuc_post import generate_fanuc_sequence_program, write_fanuc_program
from zentrix_cam.fanuc_turning_post import FanucTurningPostConfig, generate_fanuc_turning_program
from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_milling_import_toolpath_collision_nc_and_project_roundtrip(
    qapp, tmp_path, monkeypatch
):
    part_path = tmp_path / "integration_part.stl"
    pv.Cube(bounds=(0, 20, 0, 20, 0, 10)).save(part_path)

    window = MainWindow()
    reopened = None
    try:
        window.import_model_path(str(part_path))
        assert window.mesh is not None
        assert window.part_path == str(part_path.resolve())

        window.calculate_stock()
        assert window.stock_result is not None
        assert window.wcs_origin is not None

        window.calculate_toolpath()
        assert window.toolpath_result is not None
        assert len(window.operation_records) == 1
        assert window.operation_records[0]["id"] in window.operation_toolpaths

        tool = window.current_tool()
        collision_report = check_fixture_collisions(
            window.toolpath_result,
            tool,
            window.stock_result,
            [FixtureBox("far-fixture", "Far fixture", (100, 110, 100, 110, 100, 110))],
            holder_diameter_mm=tool.diameter_mm,
            holder_length_mm=30.0,
        )
        assert collision_report.is_clear

        tool_ids = {
            operation["tool_id"] for operation in window.operation_records
        }
        tool_offsets = {tool_id: (1, 1) for tool_id in tool_ids}
        program = generate_fanuc_sequence_program(
            window.operation_records,
            window.operation_toolpaths,
            window.available_tools(),
            window.current_machine(),
            window.stock_result,
            window.wcs_origin,
            tool_offsets,
            program_number=1200,
        )
        nc_path = write_fanuc_program(tmp_path / "integration.nc", program)
        assert nc_path.is_file()
        assert "G54" in nc_path.read_text(encoding="ascii")
        assert nc_path.read_text(encoding="ascii").rstrip().endswith("%")

        project_path = save_cam_project(
            tmp_path / "integration.zcam",
            window.create_project_snapshot(),
        )
        saved_data = load_cam_project(project_path)
        assert len(saved_data["operations"]) == 1

        monkeypatch.setattr(
            QFileDialog,
            "getOpenFileName",
            lambda *_args, **_kwargs: (str(project_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened = MainWindow()
        reopened.open_project()

        assert reopened.mesh is not None
        assert reopened.stock_result is not None
        assert len(reopened.operation_records) == 1
        assert reopened.toolpath_result is not None
        assert reopened.part_path == str(part_path.resolve())
    finally:
        if reopened is not None:
            reopened.close()
        window.close()
        qapp.processEvents()


def test_3d_roughing_preview_roundtrip_and_blocks_nc_export(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "z_level_roughing_part.stl"
    pv.Cube(bounds=(0, 30, 0, 30, 0, 10)).save(part_path)
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: messages.append(args))
    window = MainWindow()
    reopened = None
    try:
        window.import_model_path(str(part_path))
        window.calculate_stock()
        roughing_index = window.operation_strategy.findData("roughing_3d")
        assert roughing_index >= 0
        window.operation_strategy.setCurrentIndex(roughing_index)
        window.roughing_resolution.setValue(1.0)
        window.roughing_stock_to_leave.setValue(0.3)
        window.calculate_toolpath()

        assert window.toolpath_result is not None
        assert window.operation_records[-1]["operation_type"] == "roughing_3d"
        record = window.operation_records[-1]
        assert record["parameters"]["roughing_resolution_mm"] == pytest.approx(1.0)
        assert record["parameters"]["roughing_stock_to_leave_mm"] == pytest.approx(0.3)
        assert record["id"] in window.operation_toolpaths
        assert window.stock_simulation_result is not None
        assert not window.export_nc_button.isEnabled()

        window.export_fanuc_nc()
        assert messages
        assert "preview-only" in messages[-1][2]

        project_path = save_cam_project(
            tmp_path / "z_level_roughing.zcam", window.create_project_snapshot()
        )
        saved_data = load_cam_project(project_path)
        assert saved_data["operations"][-1]["operation_type"] == "roughing_3d"

        reopened = MainWindow()
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName",
            lambda *_args, **_kwargs: (str(project_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened.open_project()
        restored = reopened.operation_records[-1]
        assert restored["operation_type"] == "roughing_3d"
        assert restored["parameters"]["roughing_resolution_mm"] == pytest.approx(1.0)
        assert reopened.roughing_resolution.value() == pytest.approx(1.0)
        assert reopened.roughing_stock_to_leave.value() == pytest.approx(0.3)
        assert reopened.operation_toolpaths[restored["id"]].moves
        assert reopened.stock_simulation_result is not None
        assert not reopened.export_nc_button.isEnabled()
    finally:
        if reopened is not None:
            reopened.close()
        window.close()
        qapp.processEvents()


def test_turning_import_toolpath_and_fanuc_nc(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "turning_part.stl"
    pv.Cylinder(
        center=(0, 0, 20),
        direction=(0, 0, 1),
        radius=10,
        height=40,
        resolution=64,
    ).save(part_path)

    def unexpected_dialog(*args, **kwargs):
        raise AssertionError(f"Unexpected modal dialog: {args[1:3]!r}")

    monkeypatch.setattr(QMessageBox, "critical", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "warning", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "information", unexpected_dialog)

    window = MainWindow()
    try:
        lathe_index = window.machine_type.findData("lathe")
        assert lathe_index >= 0
        window.machine_type.setCurrentIndex(lathe_index)

        window.import_model_path(str(part_path))
        assert window.mesh is not None

        window.calculate_stock()
        assert window.stock_result is not None
        assert window.stock_result.kind == "cylinder"

        window.calculate_toolpath()
        assert window.toolpath_result is not None
        assert len(window.operation_records) == 1
        operation = window.operation_records[0]
        assert operation["operation_type"] == "turning_od"

        config = FanucTurningPostConfig(
            operation_mode=operation["operation_type"],
            program_number=1300,
            tool_number=1,
            geometry_offset_number=1,
            spindle_rpm=int(window.turning_rpm.value()),
        )
        program = generate_fanuc_turning_program(
            window.toolpath_result,
            window.current_machine(),
            window.stock_result,
            window.wcs_origin,
            config,
        )
        nc_path = write_fanuc_program(tmp_path / "turning.nc", program)
        assert nc_path.is_file()
        assert "G54" in program
        assert "G71" in program or "G01" in program
        assert program.rstrip().endswith("%")
    finally:
        window.close()
        qapp.processEvents()


def test_step_cad_import_converts_ocp_solid_to_mesh(tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    from zentrix_cam.cad_import import load_cad

    step_path = tmp_path / "import_probe.step"
    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(10.0, 20.0, 5.0).Shape(), STEPControl_AsIs)
    assert writer.Write(str(step_path)) == IFSelect_RetDone

    mesh = load_cad(str(step_path))

    assert mesh.n_points > 0
    assert mesh.n_cells > 0
    assert mesh.bounds == pytest.approx((0.0, 10.0, 0.0, 20.0, 0.0, 5.0), abs=0.25)

def test_internal_boring_ui_nc_and_project_roundtrip(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "internal_boring_part.stl"
    pv.Cylinder(
        center=(0, 0, 20),
        direction=(0, 0, 1),
        radius=10,
        height=40,
        resolution=64,
    ).save(part_path)

    def unexpected_dialog(*args, **kwargs):
        raise AssertionError(f"Unexpected modal dialog: {args[1:3]!r}")

    monkeypatch.setattr(QMessageBox, "critical", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "warning", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "information", unexpected_dialog)

    window = MainWindow()
    reopened = None
    try:
        lathe_index = window.machine_type.findData("lathe")
        assert lathe_index >= 0
        window.machine_type.setCurrentIndex(lathe_index)
        window.import_model_path(str(part_path))
        window.calculate_stock()

        id_index = window.turning_strategy_combo.findData("turning_id")
        assert id_index >= 0
        window.turning_strategy_combo.setCurrentIndex(id_index)
        window.turning_bore_depth.setValue(20.0)

        assert window.turning_form_tool_combo.currentData() == "turn_ccmt_boring_right"
        initial_bore = window.turning_initial_bore.value()
        target_bore = window.turning_target_diameter.value()
        assert initial_bore > 12.0
        assert target_bore > initial_bore

        window.calculate_toolpath()
        assert len(window.operation_records) == 1
        operation = window.operation_records[0]
        assert operation["operation_type"] == "turning_id"
        assert operation["strategy"] == "id_boring"
        assert operation["tool_id"] == "turn_ccmt_boring_right"
        assert operation["id"] in window.operation_toolpaths
        assert window.turning_simulation_result is not None
        assert window.turning_simulation_result.removed_volume_mm3 > 0

        path = window.operation_toolpaths[operation["id"]]
        cuts = [move for move in path.moves if move.motion == "cut"]
        assert cuts
        assert any(abs(move.end[0] - move.start[0]) > 1e-8 for move in cuts)
        assert any(abs(move.end[2] - move.start[2]) > 1e-8 for move in cuts)

        program = generate_fanuc_turning_program(
            path,
            window.current_machine(),
            window.stock_result,
            window.wcs_origin,
            FanucTurningPostConfig(
                operation_mode="turning_id",
                program_number=1400,
                spindle_rpm=int(window.turning_rpm.value()),
                initial_bore_diameter_mm=initial_bore,
            ),
        )
        assert "G01 X" in program
        assert "G01 Z" in program
        assert program.rstrip().endswith("%")

        project_path = save_cam_project(
            tmp_path / "internal_boring.zcam",
            window.create_project_snapshot(),
        )
        reopened = MainWindow()
        monkeypatch.setattr(
            QFileDialog,
            "getOpenFileName",
            lambda *_args, **_kwargs: (str(project_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened.open_project()

        restored = reopened.operation_records[0]
        assert restored["operation_type"] == "turning_id"
        assert restored["strategy"] == "id_boring"
        assert restored["tool_id"] == "turn_ccmt_boring_right"
        assert restored["id"] in reopened.operation_toolpaths
        assert reopened.turning_strategy_combo.currentData() == "turning_id"
        assert reopened.turning_form_tool_combo.currentData() == "turn_ccmt_boring_right"
        assert reopened.turning_simulation_result is not None
        assert reopened.turning_simulation_result.removed_volume_mm3 > 0
    finally:
        if reopened is not None:
            reopened.close()
        window.close()
        qapp.processEvents()


def test_turning_same_tool_operations_export_as_one_sequence(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "turning_sequence_part.stl"
    pv.Cylinder(
        center=(0, 0, 20),
        direction=(0, 0, 1),
        radius=10,
        height=40,
        resolution=64,
    ).save(part_path)

    warnings = []

    def unexpected_dialog(*args, **kwargs):
        raise AssertionError(f"Unexpected modal dialog: {args[1:3]!r}")

    monkeypatch.setattr(QMessageBox, "critical", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "information", unexpected_dialog)
    monkeypatch.setattr(
        QMessageBox, "warning",
        lambda *_args, **kwargs: warnings.append(_args[2] if len(_args) > 2 else ""),
    )

    output_path = tmp_path / "turning_sequence.nc"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(output_path), "FANUC NC (*.nc)"),
    )

    window = MainWindow()
    try:
        lathe_index = window.machine_type.findData("lathe")
        assert lathe_index >= 0
        window.machine_type.setCurrentIndex(lathe_index)
        window.import_model_path(str(part_path))
        window.calculate_stock()

        window.calculate_toolpath()
        assert window.operation_records[0]["operation_type"] == "turning_od"

        facing_index = window.turning_strategy_combo.findData("turning_facing")
        assert facing_index >= 0
        window.turning_strategy_combo.setCurrentIndex(facing_index)
        back_index = window.turning_face_combo.findData("back")
        assert back_index >= 0
        window.turning_face_combo.setCurrentIndex(back_index)
        window.calculate_toolpath()

        assert len(window.operation_records) == 2
        assert {item["tool_id"] for item in window.operation_records} == {"turn_cnmg_right"}
        assert window.turning_simulation_result is not None
        assert window.turning_simulation_result.removed_volume_mm3 > 0
        profile_index = window.post_profile_combo.findData("fanuc_turning")
        assert profile_index >= 0
        window.post_profile_combo.setCurrentIndex(profile_index)

        window.export_fanuc_turning_nc()

        assert output_path.is_file()
        program = output_path.read_text(encoding="utf-8")
        assert program.count("T0101") == 2
        assert program.count("M00") == 2
        assert program.count("M30") == 1
        assert "(ORDERED TURNING PREVIEWS - ONE SHARED TOOL AND OFFSET)" in program
        assert len(warnings) == 1
        assert "последовательность из 2 токарных операций" in warnings[0]
    finally:
        window.close()
        qapp.processEvents()


def test_turning_nc_with_different_tools_exports_only_selected_operation(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "turning_mixed_tools_part.stl"
    pv.Cylinder(
        center=(0, 0, 20),
        direction=(0, 0, 1),
        radius=10,
        height=40,
        resolution=64,
    ).save(part_path)

    warnings = []

    def unexpected_dialog(*args, **kwargs):
        raise AssertionError(f"Unexpected modal dialog: {args[1:3]!r}")

    monkeypatch.setattr(QMessageBox, "critical", unexpected_dialog)
    monkeypatch.setattr(QMessageBox, "information", unexpected_dialog)
    monkeypatch.setattr(
        QMessageBox, "warning",
        lambda *_args, **kwargs: warnings.append(_args[2] if len(_args) > 2 else ""),
    )

    output_path = tmp_path / "selected_id_only.nc"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *_args, **_kwargs: (str(output_path), "FANUC NC (*.nc)"),
    )

    window = MainWindow()
    try:
        lathe_index = window.machine_type.findData("lathe")
        assert lathe_index >= 0
        window.machine_type.setCurrentIndex(lathe_index)
        window.import_model_path(str(part_path))
        window.calculate_stock()

        window.calculate_toolpath()
        assert window.operation_records[0]["tool_id"] == "turn_cnmg_right"

        id_index = window.turning_strategy_combo.findData("turning_id")
        assert id_index >= 0
        window.turning_strategy_combo.setCurrentIndex(id_index)
        window.turning_target_diameter.setValue(16.0)
        window.turning_target_diameter_rear.setValue(16.0)
        window.turning_initial_bore.setValue(14.0)
        window.turning_bore_depth.setValue(20.0)
        window.calculate_toolpath()

        assert len(window.operation_records) == 2
        assert window.operation_records[1]["tool_id"] == "turn_ccmt_boring_right"
        assert window.selected_operation_id == window.operation_records[1]["id"]
        profile_index = window.post_profile_combo.findData("fanuc_turning")
        assert profile_index >= 0
        window.post_profile_combo.setCurrentIndex(profile_index)

        window.export_fanuc_turning_nc()

        assert output_path.is_file()
        program = output_path.read_text(encoding="utf-8")
        assert program.count("T0101") == 1
        assert program.count("M00") == 1
        assert program.count("M30") == 1
        assert len(warnings) == 1
        assert "только выбранная операция" in warnings[0]
        assert "остальные операции проекта не включены" in warnings[0]
    finally:
        window.close()
        qapp.processEvents()

def test_machine_mode_switch_recalculates_stock_and_restores_each_history(qapp, tmp_path):
    part_path = tmp_path / "mode_switch_part.stl"
    pv.Cylinder(
        center=(0, 0, 20),
        direction=(0, 0, 1),
        radius=10,
        height=40,
        resolution=64,
    ).save(part_path)

    window = MainWindow()
    try:
        mill_index = window.machine_type.findData("mill")
        lathe_index = window.machine_type.findData("lathe")
        assert mill_index >= 0
        assert lathe_index >= 0
        window.machine_type.setCurrentIndex(mill_index)

        window.import_model_path(str(part_path))
        window.calculate_stock()
        assert window.stock_result.kind == "block"

        window.calculate_toolpath()
        mill_operation = window.operation_records[0]
        mill_operation_id = mill_operation["id"]
        assert mill_operation_id in window.operation_toolpaths

        # Switching modes must recalculate the correct stock automatically.
        window.machine_type.setCurrentIndex(lathe_index)
        assert window.stock_result is not None
        assert window.stock_result.kind == "cylinder"
        assert window.operation_records == []
        assert window.operation_toolpaths == {}

        window.calculate_toolpath()
        lathe_operation = window.operation_records[0]
        lathe_operation_id = lathe_operation["id"]
        assert lathe_operation_id in window.operation_toolpaths

        # Returning to milling restores its independent history and toolpath.
        window.machine_type.setCurrentIndex(mill_index)
        assert window.stock_result is not None
        assert window.stock_result.kind == "block"
        assert [item["id"] for item in window.operation_records] == [mill_operation_id]
        assert set(window.operation_toolpaths) == {mill_operation_id}
        assert window.toolpath_result is window.operation_toolpaths[mill_operation_id]

        # Returning to turning performs the same restoration against cylinder stock.
        window.machine_type.setCurrentIndex(lathe_index)
        assert window.stock_result is not None
        assert window.stock_result.kind == "cylinder"
        assert [item["id"] for item in window.operation_records] == [lathe_operation_id]
        assert set(window.operation_toolpaths) == {lathe_operation_id}
        assert window.toolpath_result is window.operation_toolpaths[lathe_operation_id]
    finally:
        window.close()
        qapp.processEvents()


def test_peck_drilling_ui_and_project_roundtrip(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "peck_drilling_part.stl"
    pv.Cube(bounds=(0, 20, 0, 20, 0, 10)).save(part_path)

    window = MainWindow()
    reopened = None
    try:
        window.import_model_path(str(part_path))
        window.calculate_stock()

        drilling_index = window.operation_strategy.findData("drilling")
        drill_index = window.tool_combo.findData("drill8")
        assert drilling_index >= 0
        assert drill_index >= 0
        window.operation_strategy.setCurrentIndex(drilling_index)
        window.tool_combo.setCurrentIndex(drill_index)
        window.drill_columns.setValue(2)
        window.drill_rows.setValue(2)
        window.drill_start_x.setValue(4.0)
        window.drill_start_y.setValue(4.0)
        peck_index = window.drill_peck_mode.findData(True)
        assert peck_index >= 0
        window.drill_peck_mode.setCurrentIndex(peck_index)
        window.drill_spacing_x.setValue(8.0)
        window.drill_spacing_y.setValue(8.0)
        window.total_depth.setValue(1.0)
        window.drill_peck_depth.setValue(0.4)
        window.drill_point_angle.setValue(135.0)
        window.calculate_toolpath()

        assert len(window.operation_records) == 1
        record = window.operation_records[0]
        assert record["parameters"]["drill_peck_depth_mm"] == pytest.approx(0.4)
        assert record["parameters"]["drill_peck_enabled"] is True
        assert record["parameters"]["drill_point_angle_deg"] == pytest.approx(135.0)
        assert record["parameters"]["drill_start_x_mm"] == pytest.approx(4.0)
        assert record["parameters"]["drill_start_y_mm"] == pytest.approx(4.0)
        path = window.operation_toolpaths[record["id"]]
        assert len([move for move in path.moves if move.motion == "cut"]) == 12

        project_path = save_cam_project(
            tmp_path / "peck_drilling.zcam",
            window.create_project_snapshot(),
        )
        reopened = MainWindow()
        monkeypatch.setattr(
            QFileDialog,
            "getOpenFileName",
            lambda *_args, **_kwargs: (str(project_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened.open_project()

        restored = reopened.operation_records[0]
        assert restored["operation_type"] == "drilling"
        assert restored["parameters"]["drill_peck_depth_mm"] == pytest.approx(0.4)
        assert reopened.drill_peck_depth.value() == pytest.approx(0.4)
        assert reopened.drill_peck_mode.currentData() is True
        assert reopened.drill_point_angle.value() == pytest.approx(135.0)
        assert reopened.stock_simulation_result is not None
        assert any("135°" in warning for warning in reopened.stock_simulation_result.warnings)
        assert reopened.drill_start_x.value() == pytest.approx(4.0)
        assert reopened.drill_start_y.value() == pytest.approx(4.0)
        restored_path = reopened.operation_toolpaths[restored["id"]]
        assert len([move for move in restored_path.moves if move.motion == "cut"]) == 12

        # A legacy .zcam record without this field restores the historical 118° default.
        legacy_snapshot = window.create_project_snapshot()
        legacy_snapshot["operations"][0]["parameters"].pop("drill_point_angle_deg", None)
        legacy_snapshot["operation_histories"]["mill"][0]["parameters"].pop("drill_point_angle_deg", None)
        legacy_path = save_cam_project(tmp_path / "legacy_drilling.zcam", legacy_snapshot)
        monkeypatch.setattr(
            QFileDialog,
            "getOpenFileName",
            lambda *_args, **_kwargs: (str(legacy_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened.open_project()
        assert reopened.drill_point_angle.value() == pytest.approx(118.0)
        assert any("118°" in warning for warning in reopened.stock_simulation_result.warnings)
    finally:
        if reopened is not None:
            reopened.close()
        window.close()
        qapp.processEvents()


def test_direct_drilling_ui_uses_one_feed_per_hole(qapp, tmp_path):
    part_path = tmp_path / "direct_drilling_part.stl"
    pv.Cube(bounds=(0, 20, 0, 20, 0, 10)).save(part_path)

    window = MainWindow()
    try:
        window.import_model_path(str(part_path))
        window.calculate_stock()

        drilling_index = window.operation_strategy.findData("drilling")
        drill_index = window.tool_combo.findData("drill8")
        direct_index = window.drill_peck_mode.findData(False)
        assert drilling_index >= 0
        assert drill_index >= 0
        assert direct_index >= 0

        window.operation_strategy.setCurrentIndex(drilling_index)
        window.tool_combo.setCurrentIndex(drill_index)
        window.drill_peck_mode.setCurrentIndex(direct_index)
        window.drill_columns.setValue(2)
        window.drill_rows.setValue(2)
        window.drill_start_x.setValue(4.0)
        window.drill_start_y.setValue(4.0)
        window.drill_spacing_x.setValue(8.0)
        window.drill_spacing_y.setValue(8.0)
        window.total_depth.setValue(1.0)
        window.calculate_toolpath()

        assert len(window.operation_records) == 1
        record = window.operation_records[0]
        assert record["parameters"]["drill_peck_enabled"] is False
        path = window.operation_toolpaths[record["id"]]
        cuts = [move for move in path.moves if move.motion == "cut"]
        assert len(cuts) == 4
        assert len(path.pass_levels_mm) == 1
    finally:
        window.close()
        qapp.processEvents()


def test_mill_turn_mode_stays_locked_until_kinematics_and_post_support_exist(qapp):
    window = MainWindow()
    try:
        mill_turn_index = window.machine_type.findData("mill_turn")
        assert mill_turn_index >= 0

        window.machine_type.setCurrentIndex(mill_turn_index)

        assert window.milling_operation_group.isEnabled() is False
        assert window.turning_operation_group.isEnabled() is False
        assert window.path_button.isEnabled() is False
        assert window.export_nc_button.isEnabled() is False
        assert window.nc_group.isEnabled() is False
        assert window.path_button.text() == "РАСЧЁТ MILL-TURN ПОКА НЕДОСТУПЕН"
        assert "Mill/Turn пока не поддерживается" in window.machine_capability_note.text()
    finally:
        window.close()
        qapp.processEvents()


def test_circular_contour_ui_toolpath_nc_and_project_roundtrip(qapp, tmp_path, monkeypatch):
    part_path = tmp_path / "circular_contour_part.stl"
    pv.Cube(bounds=(0, 20, 0, 20, 0, 10)).save(part_path)
    window = MainWindow()
    reopened = None
    try:
        window.import_model_path(str(part_path))
        window.calculate_stock()
        tool_index = window.tool_combo.findData("em6")
        strategy_index = window.operation_strategy.findData("circular_contour")
        assert tool_index >= 0
        assert strategy_index >= 0
        window.tool_combo.setCurrentIndex(tool_index)
        window.operation_strategy.setCurrentIndex(strategy_index)
        window.feature_center_x.setValue(10.0)
        window.feature_center_y.setValue(10.0)
        window.circular_contour_diameter.setValue(8.0)
        window.circular_contour_chord_tolerance.setValue(0.05)
        external_index = window.circular_contour_mode.findData("external")
        assert external_index >= 0
        window.circular_contour_mode.setCurrentIndex(external_index)
        helix_index = window.circular_contour_entry_mode.findData("helix")
        assert helix_index >= 0
        window.circular_contour_entry_mode.setCurrentIndex(helix_index)
        window.total_depth.setValue(0.5)
        window.depth_per_pass.setValue(0.5)
        window.calculate_toolpath()

        assert window.toolpath_result is not None
        assert window.operation_records[-1]["operation_type"] == "circular_contour"
        record = window.operation_records[-1]
        assert record["parameters"]["circular_contour_mode"] == "external"
        assert record["parameters"]["circular_contour_entry_mode"] == "helix"
        assert record["parameters"]["circular_contour_diameter_mm"] == pytest.approx(8.0)

        program = generate_fanuc_sequence_program(
            window.operation_records,
            window.operation_toolpaths,
            window.available_tools(),
            window.current_machine(),
            window.stock_result,
            window.wcs_origin,
            {record["tool_id"]: (1, 1)},
            program_number=1300,
        )
        assert "GENERIC FANUC" in program
        assert "G1" in program
        assert not any(line.startswith(("G2 ", "G3 ")) for line in program.splitlines())

        project_path = save_cam_project(
            tmp_path / "circular_contour.zcam",
            window.create_project_snapshot(),
        )
        saved = load_cam_project(project_path)
        assert saved["operations"][0]["operation_type"] == "circular_contour"

        monkeypatch.setattr(
            QFileDialog,
            "getOpenFileName",
            lambda *_args, **_kwargs: (str(project_path), "ZENTRIX CAM Project (*.zcam)"),
        )
        reopened = MainWindow()
        reopened.open_project()
        assert reopened.operation_records[0]["operation_type"] == "circular_contour"
        assert reopened.toolpath_result is not None
        assert reopened.circular_contour_mode.currentData() == "external"
        assert reopened.circular_contour_entry_mode.currentData() == "helix"
    finally:
        if reopened is not None:
            reopened.close()
        window.close()
        qapp.processEvents()
