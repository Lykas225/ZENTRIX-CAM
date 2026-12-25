import pyvista as pv
import pytest
from PySide6.QtWidgets import QApplication, QFileDialog

from zentrix_cam.collision_validation import FixtureBox, check_fixture_collisions
from zentrix_cam.cam_project import load_cam_project, save_cam_project
from zentrix_cam.fanuc_post import generate_fanuc_sequence_program, write_fanuc_program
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
