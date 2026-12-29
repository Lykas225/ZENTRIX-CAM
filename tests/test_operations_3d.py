from dataclasses import replace

import numpy as np
import pyvista as pv
import pytest

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_3d import generate_3d_roughing_toolpath, sample_top_height_field
from zentrix_cam.toolpath_validation import validate_toolpath_result


def cube_fixture(size=16.0, allowance=2.0):
    model = pv.Cube(bounds=(0.0, size, 0.0, size, 0.0, size)).triangulate().clean()
    return model, create_stock(model, kind="block", allowance=allowance)


def test_top_height_field_samples_upper_cube_surface():
    mesh, stock = cube_fixture()
    field = sample_top_height_field(mesh, stock, resolution_mm=1.0)
    ix = int(np.argmin(np.abs(field.x_values_mm - 8.0)))
    iy = int(np.argmin(np.abs(field.y_values_mm - 8.0)))
    assert field.height_map_mm[iy, ix] == pytest.approx(16.0)
    assert field.covered_node_count > 100
    assert field.height_map_mm.shape == (len(field.y_values_mm), len(field.x_values_mm))
    assert not field.height_map_mm.flags.writeable


def test_top_height_field_rejects_open_surface():
    closed_mesh, stock = cube_fixture()
    open_mesh = (
        closed_mesh.extract_cells(np.arange(closed_mesh.n_cells - 2))
        .extract_surface().triangulate().clean()
    )
    with pytest.raises(ValueError, match="замкнутая manifold"):
        sample_top_height_field(open_mesh, stock, resolution_mm=0.5)


def test_top_height_field_rejects_grid_over_budget():
    mesh, stock = cube_fixture()
    with pytest.raises(ValueError, match="лимит"):
        sample_top_height_field(mesh, stock, resolution_mm=0.01, max_grid_cells=100)


def test_3d_roughing_generates_connected_z_level_feed_passes():
    mesh, stock = cube_fixture()
    tool = TOOL_LIBRARY["em6"]
    path = generate_3d_roughing_toolpath(
        mesh, stock, tool,
        stepover_percent=40.0,
        depth_per_pass_mm=0.75,
        feed_rate_mm_min=400.0,
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=5.0,
        resolution_mm=0.5,
        stock_to_leave_mm=0.25,
    )
    assert path.name.startswith("3D Z-level")
    assert path.moves and path.pass_levels_mm
    assert path.lane_count > 0 and path.estimated_time_seconds > 0
    assert all(
        a.end == pytest.approx(b.start)
        for a, b in zip(path.moves, path.moves[1:])
    )
    assert any(m.motion == "cut" and m.end[2] < m.start[2] for m in path.moves)
    assert any(
        m.motion == "cut" and m.start[2] == pytest.approx(m.end[2])
        and abs(m.end[0] - m.start[0]) > 1e-8 for m in path.moves
    )
    for move in path.moves:
        if move.motion == "rapid":
            changed_z = abs(move.end[2] - move.start[2]) > 1e-8
            changed_xy = (
                abs(move.end[0] - move.start[0]) > 1e-8
                or abs(move.end[1] - move.start[1]) > 1e-8
            )
            assert not (changed_z and changed_xy)
            assert not (changed_z and move.end[2] < move.start[2] - 1e-8)
            if changed_xy:
                assert move.start[2] == pytest.approx(move.end[2])
    validate_toolpath_result(
        path, stock, tool, MACHINE_LIBRARY["mill"],
        safe_clearance_mm=5.0, spindle_rpm=1000,
    )
    assert any("только для просмотра" in warning for warning in path.warnings)


def test_3d_roughing_rejects_move_budget_before_building_toolpath():
    mesh, stock = cube_fixture()
    with pytest.raises(ValueError, match="может потребовать до"):
        generate_3d_roughing_toolpath(
            mesh, stock, TOOL_LIBRARY["em6"],
            stepover_percent=40.0,
            depth_per_pass_mm=0.75,
            feed_rate_mm_min=400.0,
            rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
            safe_clearance_mm=5.0,
            resolution_mm=0.5,
            stock_to_leave_mm=0.25,
            max_moves=4,
        )


def test_3d_roughing_rejects_non_center_cutting_tool():
    mesh, stock = cube_fixture()
    tool = replace(TOOL_LIBRARY["em6"], center_cutting=False)
    with pytest.raises(ValueError, match="осевым врезанием"):
        generate_3d_roughing_toolpath(mesh, stock, tool)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("stepover_percent", 0.0, "Перекрытие"),
        ("depth_per_pass_mm", 0.0, "Глубина"),
        ("feed_rate_mm_min", float("nan"), "конечное"),
        ("stock_to_leave_mm", -0.1, "припуск"),
        ("resolution_mm", 0.0, "Шаг 3D-сетки"),
    ],
)
def test_3d_roughing_rejects_invalid_parameters(field, value, message):
    mesh, stock = cube_fixture()
    params = {
        "stepover_percent": 40.0,
        "depth_per_pass_mm": 1.0,
        "feed_rate_mm_min": 400.0,
        "rapid_rate_mm_min": 6000.0,
        "safe_clearance_mm": 5.0,
        "resolution_mm": 0.5,
        "stock_to_leave_mm": 0.3,
    }
    params[field] = value
    with pytest.raises(ValueError, match=message):
        generate_3d_roughing_toolpath(mesh, stock, TOOL_LIBRARY["em6"], **params)


def test_3d_roughing_rejects_cylindrical_stock():
    mesh, _stock = cube_fixture()
    stock = create_stock(mesh, kind="cylinder", allowance=2.0)
    with pytest.raises(ValueError, match="прямоугольную"):
        generate_3d_roughing_toolpath(mesh, stock, TOOL_LIBRARY["em6"])


def test_3d_roughing_rejects_non_end_mill_tool():
    mesh, stock = cube_fixture()
    with pytest.raises(ValueError, match="концевая фреза"):
        generate_3d_roughing_toolpath(mesh, stock, TOOL_LIBRARY["face32"])



def test_3d_roughing_rejects_oversized_cutter_before_filter_allocation(monkeypatch):
    mesh, stock = cube_fixture()
    tool = replace(TOOL_LIBRARY["em6"], diameter_mm=10_000.0)

    def unexpected_filter_call(*_args, **_kwargs):
        pytest.fail("The footprint filter must not allocate for an oversized cutter.")

    monkeypatch.setattr(
        "zentrix_cam.operations_3d._square_max_filter",
        unexpected_filter_call,
    )
    with pytest.raises(ValueError, match="огибающая фрезы не помещается"):
        generate_3d_roughing_toolpath(mesh, stock, tool)


def test_3d_roughing_accepts_large_cutter_that_fits_stock_envelope():
    mesh, stock = cube_fixture()
    tool = replace(TOOL_LIBRARY["em6"], diameter_mm=18.0)
    path = generate_3d_roughing_toolpath(
        mesh, stock, tool,
        stepover_percent=10.0,
        depth_per_pass_mm=1.0,
        feed_rate_mm_min=400.0,
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=5.0,
        resolution_mm=0.5,
        stock_to_leave_mm=0.25,
    )
    assert path.moves
    assert path.lane_count > 0
