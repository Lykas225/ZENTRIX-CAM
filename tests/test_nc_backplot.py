from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_operations import make_operation_record
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.fanuc_post import (
    generate_fanuc_milling_program,
    generate_fanuc_sequence_program,
)
from zentrix_cam.main import MainWindow
from zentrix_cam.nc_backplot import NCBackplotError, parse_zentrix_fanuc_nc
from zentrix_cam.operations_2d import (
    generate_circular_pocket_toolpath,
    generate_drilling_pattern_toolpath,
)
from zentrix_cam.toolpath_engine import generate_facing_toolpath


HEADER = """%
O1200
G21
G17
G90
G40 G49 G80
G94
G54
"""


def make_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -8.0, 8.0, 0.0, 20.0),
    )
    return create_stock(model, kind="block", allowance=2.0)


def make_drilling_program(peck_enabled):
    stock = make_stock()
    tool = TOOL_LIBRARY["drill8"]
    parameters = {
        "drill_start_x_mm": -4.0,
        "drill_start_y_mm": -3.0,
        "drill_columns": 2,
        "drill_rows": 2,
        "drill_spacing_x_mm": 8.0,
        "drill_spacing_y_mm": 6.0,
        "total_depth_mm": 1.2,
        "drill_peck_enabled": peck_enabled,
        "drill_peck_depth_mm": 0.5,
        "feed_rate_mm_min": 120.0,
        "spindle_rpm": 1200,
        "safe_clearance_mm": 5.0,
    }
    path = generate_drilling_pattern_toolpath(
        stock, tool,
        start_x_mm=parameters["drill_start_x_mm"],
        start_y_mm=parameters["drill_start_y_mm"],
        columns=parameters["drill_columns"],
        rows=parameters["drill_rows"],
        spacing_x_mm=parameters["drill_spacing_x_mm"],
        spacing_y_mm=parameters["drill_spacing_y_mm"],
        total_depth_mm=parameters["total_depth_mm"],
        peck_depth_mm=0.5 if peck_enabled else None,
        feed_rate_mm_min=parameters["feed_rate_mm_min"],
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=parameters["safe_clearance_mm"],
    )
    operation = make_operation_record("drilling", parameters, "drill8", "Drilling")
    program = generate_fanuc_sequence_program(
        [operation], {operation["id"]: path}, TOOL_LIBRARY,
        MACHINE_LIBRARY["mill"], stock,
        get_wcs_origin(stock, "bottom_center"),
        {"drill8": (3, 3)}, program_number=1200,
    )
    return program, path


def test_backplot_parses_linear_g0_g1_motion():
    program = HEADER + """\
G0 G43 H1 Z25.000
G0 X-5.000 Y0.000
G0 Z25.000
S1000 M3
N10 G1 Z19.000 F300.000
N20 G1 X5.000 F300.000
G0 Z25.000
M5
G49
M30
%
"""
    result = parse_zentrix_fanuc_nc(program)
    assert result.program_number == 1200
    assert result.drilled_hole_count == 0
    assert not result.drilling_cycles
    cuts = [move for move in result.toolpath.moves if move.motion == "cut"]
    assert len(cuts) == 2
    assert cuts[0].start == pytest.approx((-5.0, 0.0, 25.0))
    assert cuts[0].end == pytest.approx((-5.0, 0.0, 19.0))
    assert result.toolpath.moves[-1].motion == "rapid"


def test_backplot_round_trips_facing_ramp_xyz_g1_moves():
    stock = make_stock()
    tool = TOOL_LIBRARY["em10"]
    path = generate_facing_toolpath(
        stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5,
        feed_rate_mm_min=400, safe_clearance_mm=5, entry_mode="ramp",
    )
    program = generate_fanuc_milling_program(
        path, tool, MACHINE_LIBRARY["mill"],
        get_wcs_origin(stock, "bottom_center"),
    )

    result = parse_zentrix_fanuc_nc(program)
    ramp_moves = [
        move for move in result.toolpath.moves
        if move.motion == "cut"
        and abs(move.end[0] - move.start[0]) > 1e-9
        and abs(move.end[2] - move.start[2]) > 1e-9
    ]
    assert result.program_number == 1000
    assert ramp_moves
    assert all(move.end[2] < move.start[2] for move in ramp_moves)


def test_backplot_round_trips_circular_helix_xyz_g1_moves():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_circular_pocket_toolpath(
        stock, tool, diameter_mm=20,
        total_depth_mm=0.5, depth_per_pass_mm=0.25,
        feed_rate_mm_min=400, safe_clearance_mm=5,
        entry_mode="helix", chord_tolerance_mm=0.05,
    )
    program = generate_fanuc_milling_program(
        path, tool, MACHINE_LIBRARY["mill"],
        get_wcs_origin(stock, "bottom_center"),
    )

    result = parse_zentrix_fanuc_nc(program)
    helical_moves = [
        move for move in result.toolpath.moves
        if move.motion == "cut"
        and abs(move.end[0] - move.start[0]) > 1e-9
        and abs(move.end[2] - move.start[2]) > 1e-9
    ]
    assert helical_moves
    assert all(move.end[2] < move.start[2] for move in helical_moves)


def test_backplot_rejects_diagonal_g0_with_z():
    program = HEADER + chr(10).join([
        "G0 G43 H1 Z25",
        "G0 X0 Y0",
        "G0 X1 Z24",
        "M30",
        "%",
    ]) + chr(10)
    with pytest.raises(NCBackplotError, match="быстрое движение G0"):
        parse_zentrix_fanuc_nc(program)


def test_backplot_rejects_downward_vertical_g0():
    program = HEADER + chr(10).join([
        "G0 G43 H1 Z25",
        "G0 X0 Y0",
        "G0 Z24",
        "M30",
        "%",
    ]) + chr(10)
    with pytest.raises(NCBackplotError, match="направлено вниз"):
        parse_zentrix_fanuc_nc(program)


def test_backplot_expands_g81_for_each_modal_hole():
    program, _path = make_drilling_program(False)
    result = parse_zentrix_fanuc_nc(program)
    cuts = [move for move in result.toolpath.moves if move.motion == "cut"]
    assert result.drilling_cycles == ("G81",)
    assert result.drilled_hole_count == 4
    assert len(cuts) == 4
    assert all(move.end[2] == pytest.approx(cuts[0].end[2]) for move in cuts)
    assert all(move.end[0] != move.start[0] or move.end[1] != move.start[1] or move.end[2] < move.start[2] for move in cuts)


def test_backplot_expands_g83_pecks_to_r_plane():
    program, _path = make_drilling_program(True)
    result = parse_zentrix_fanuc_nc(program)
    cuts = [move for move in result.toolpath.moves if move.motion == "cut"]
    assert result.drilling_cycles == ("G83",)
    assert result.drilled_hole_count == 4
    # R=25, Z=18.8, Q=0.5 gives 13 full-retract pecks per hole.
    assert len(cuts) == 52
    assert all(move.start[2] > move.end[2] for move in cuts)
    assert any("R-плоскости" in warning for warning in result.toolpath.warnings)


@pytest.mark.parametrize(
    "unsupported",
    [
        "G20",
        "G91",
        "G2 X1.0 Y1.0",
        "G99 G81 X0 Y0 Z-1 R2 F100",
        "G84 X0 Y0 Z-1 R2 F100",
    ],
)
def test_backplot_rejects_unsupported_modes_and_cycles(unsupported):
    program = HEADER + f"""\
{unsupported}
M30
%
"""
    with pytest.raises(NCBackplotError):
        parse_zentrix_fanuc_nc(program)


def test_backplot_rejects_g83_without_q_and_unclosed_cycle():
    missing_q = HEADER + """\
G0 G43 H1 Z25
G0 X0 Y0
N10 G98 G83 X0 Y0 Z18 R20 F100
G80
M30
%
"""
    with pytest.raises(NCBackplotError, match="Q больше нуля"):
        parse_zentrix_fanuc_nc(missing_q)

    missing_cancel = HEADER + """\
G0 G43 H1 Z25
G0 X0 Y0
N10 G98 G81 X0 Y0 Z18 R20 F100
M30
%
"""
    with pytest.raises(NCBackplotError, match="G80"):
        parse_zentrix_fanuc_nc(missing_cancel)


def test_backplot_rejects_retract_plane_above_initial_g98_plane():
    program = HEADER + """\
G0 G43 H1 Z25
G0 X0 Y0
G98 G81 X0 Y0 Z18 R26 F100
G80
M30
%
"""
    with pytest.raises(NCBackplotError, match="не должна находиться выше"):
        parse_zentrix_fanuc_nc(program)


def test_backplot_rejects_missing_metric_header_and_missing_m30():
    missing_header = """\
%
O1200
G17
G90
G94
G54
G0 X0 Y0 Z5
G1 Z0 F100
M30
%
"""
    with pytest.raises(NCBackplotError, match="G21"):
        parse_zentrix_fanuc_nc(missing_header)

    missing_end = HEADER + """\
G0 X0 Y0 Z5
G1 Z0 F100
%
"""
    with pytest.raises(NCBackplotError, match="M30"):
        parse_zentrix_fanuc_nc(missing_end)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_main_window_loads_nc_backplot_file(qapp, tmp_path, monkeypatch):
    program = HEADER + """\
G0 G43 H1 Z25
G0 X0 Y0
G1 Z18 F100
G0 Z25
M30
%
"""
    source = tmp_path / "backplot.nc"
    source.write_text(program, encoding="ascii")
    refreshed = []
    fake = SimpleNamespace(
        nc_backplot_result=None,
        nc_backplot_file=None,
        wcs_origin=(10.0, 20.0, 30.0),
        file_label=QLabel(),
        refresh_scene=lambda **kwargs: refreshed.append(kwargs),
    )
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(source), "NC files (*.nc)"),
    )

    MainWindow.load_nc_backplot(fake)

    assert fake.nc_backplot_result is not None
    assert fake.nc_backplot_file == source
    cuts = [
        move for move in fake.nc_backplot_result.toolpath.moves
        if move.motion == "cut"
    ]
    assert cuts[0].start == pytest.approx((10.0, 20.0, 55.0))
    assert cuts[0].end == pytest.approx((10.0, 20.0, 48.0))
    assert "O1200" in fake.file_label.text()
    assert refreshed == [{"reset_camera": False}]


def test_main_window_clear_nc_backplot(qapp):
    refreshed = []
    fake = SimpleNamespace(
        nc_backplot_result=object(),
        nc_backplot_file="part.nc",
        file_label=QLabel(),
        refresh_scene=lambda **kwargs: refreshed.append(kwargs),
    )

    MainWindow.clear_nc_backplot(fake)

    assert fake.nc_backplot_result is None
    assert fake.nc_backplot_file is None
    assert refreshed == [{"reset_camera": False}]
