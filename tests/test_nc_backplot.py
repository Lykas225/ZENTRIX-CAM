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
from zentrix_cam.nc_backplot import (
    NCBackplotError,
    parse_zentrix_fanuc_nc,
    parse_zentrix_fanuc_program,
    parse_zentrix_fanuc_turning_nc,
)
from zentrix_cam.fanuc_turning_post import FanucTurningPostConfig, generate_fanuc_turning_program
from zentrix_cam.turning_operations import (
    generate_od_roughing_preview,
    generate_od_threading_preview,
)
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


def make_turning_program():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_roughing_preview(
        stock,
        target_diameter_mm=30.0,
        radial_depth_per_pass_mm=0.5,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    origin = get_wcs_origin(stock, mode="bottom_center")
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin,
        FanucTurningPostConfig(),
    )
    return program, path, stock, origin



def test_turning_backplot_parses_g00_g01_and_converts_diameter_x_to_radius():
    program, source_path, _stock, _origin = make_turning_program()

    result = parse_zentrix_fanuc_turning_nc(program)

    assert result.dialect == "turning"
    assert result.program_number == 1000
    assert result.drilling_cycles == ()
    assert result.drilled_hole_count == 0
    assert result.toolpath.moves
    assert any(move.motion == "cut" for move in result.toolpath.moves)
    assert all(move.start[1] == pytest.approx(0.0) for move in result.toolpath.moves)
    assert all(move.end[1] == pytest.approx(0.0) for move in result.toolpath.moves)
    assert min(move.end[0] for move in result.toolpath.moves) >= 0.0
    source_max_radius = max(
        max(move.start[0], move.end[0]) for move in source_path.moves
    )
    plotted_max_radius = max(
        max(move.start[0], move.end[0]) for move in result.toolpath.moves
    )
    assert plotted_max_radius == pytest.approx(source_max_radius, abs=0.001)


def test_backplot_dispatches_turning_only_with_explicit_zentrix_header():
    turning_program, *_ = make_turning_program()
    milling_program, _path = make_drilling_program(False)
    turning_marker = "(X OUTPUT IS DIAMETER; Z IS RELATIVE TO G54)\n"
    unmarked_turning_program = turning_program.replace(turning_marker, "", 1)

    assert turning_marker.strip() in turning_program
    assert parse_zentrix_fanuc_program(turning_program).dialect == "turning"
    assert parse_zentrix_fanuc_program(milling_program).dialect == "milling"
    with pytest.raises(NCBackplotError):
        parse_zentrix_fanuc_program(unmarked_turning_program)


def make_g75_program():
    return """%
O1300
(ZENTRIX CAM - GENERIC FANUC TURNING PREVIEW)
G21 G18 G90 G40 G80 G98
G54
G50 S4000
T0202
M00
G97 S900 M03
G00 X40
G00 Z5
G00 X50
G75 R0.5
G75 X30 P500 F180
G00 X60
G00 Z3
G00 X50
G75 R0.5
G75 X28 P250 F160
G00 X60
G00 Z10
M05
M30
%
"""


def test_turning_backplot_displays_two_block_g75_as_radial_envelopes():
    result = parse_zentrix_fanuc_turning_nc(make_g75_program())
    cuts = [
        move for move in result.toolpath.moves
        if move.motion == "cut"
    ]
    assert len(cuts) == 2
    assert cuts[0].start == pytest.approx((25.0, 0.0, 5.0))
    assert cuts[0].end == pytest.approx((15.0, 0.0, 5.0))
    assert cuts[0].feed_rate_mm_min == pytest.approx(180.0)
    assert cuts[1].start == pytest.approx((25.0, 0.0, 3.0))
    assert cuts[1].end == pytest.approx((14.0, 0.0, 3.0))
    assert cuts[1].feed_rate_mm_min == pytest.approx(160.0)
    assert any("G75: 2 цикл" in warning for warning in result.toolpath.warnings)
    assert any("P-peck" in warning and "R-отвод" in warning for warning in result.toolpath.warnings)
    assert result.dialect == "turning"


def test_turning_backplot_rejects_g75_without_preceding_r_block():
    program = make_g75_program().replace("G75 R0.5\n", "", 1)
    with pytest.raises(NCBackplotError, match="не имеет предшествующего G75 R"):
        parse_zentrix_fanuc_turning_nc(program)


def test_turning_backplot_rejects_incomplete_g75_pair():
    program = make_g75_program().replace("G75 X30 P500 F180\n", "", 1)
    with pytest.raises(NCBackplotError, match="ожидается второй блок G75 X/P/F"):
        parse_zentrix_fanuc_turning_nc(program)


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("G75 R0.5", "G75 R0", "R должен находиться"),
        ("G75 X30 P500 F180", "G75 X30 P1.5 F180", "адрес P должен быть целым"),
        ("G75 X30 P500 F180", "G75 X30 P500 F0", "подача F во втором блоке G75"),
        ("G75 X30 P500 F180", "G75 X52 P500 F180", "должен уменьшать диаметр X"),
        ("G75 X30 P500 F180", "G75 X-2 P500 F180", "не может быть отрицательным"),
    ],
)
def test_turning_backplot_rejects_invalid_g75_parameters(old, new, message):
    program = make_g75_program().replace(old, new, 1)
    with pytest.raises(NCBackplotError, match=message):
        parse_zentrix_fanuc_turning_nc(program)


def test_turning_backplot_parses_linear_g01_xz_taper_moves():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_roughing_preview(
        stock,
        target_diameter_mm=30.0,
        target_diameter_rear_mm=31.0,
        radial_depth_per_pass_mm=0.4,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    origin = get_wcs_origin(stock, mode="bottom_center")
    program = generate_fanuc_turning_program(
        path, MACHINE_LIBRARY["lathe"], stock, origin, FanucTurningPostConfig(),
    )

    result = parse_zentrix_fanuc_turning_nc(program)
    cuts = [move for move in result.toolpath.moves if move.motion == "cut"]
    assert result.dialect == "turning"
    assert len(cuts) == path.lane_count
    assert all(abs(move.end[0] - move.start[0]) > 1e-6 for move in cuts)
    assert all(abs(move.end[2] - move.start[2]) > 1e-6 for move in cuts)
    assert cuts[0].start[2] == pytest.approx(0.0)
    assert cuts[0].end[2] == pytest.approx(stock.bounds[5] - origin[2])


def make_g76_program(input_increment=0.001):
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    path = generate_od_threading_preview(
        stock, major_diameter_mm=20.0, thread_pitch_mm=1.5, thread_length_mm=20.0,
        radial_depth_per_pass_mm=0.5, thread_min_cut_depth_mm=0.05, finishing_passes=2,
        feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    origin = get_wcs_origin(stock, mode="bottom_center")
    config = FanucTurningPostConfig(
        operation_mode="turning_threading", spindle_rpm=900,
        thread_major_diameter_mm=20.0, thread_pitch_mm=1.5, thread_length_mm=20.0,
        thread_min_cut_depth_mm=0.05, g76_input_increment_mm=input_increment,
        thread_finishing_passes=2,
    )
    program = generate_fanuc_turning_program(path, MACHINE_LIBRARY["lathe"], stock, origin, config)
    return program, path, stock, origin


def test_turning_backplot_parses_limited_g76_as_root_diameter_envelope():
    program, *_ = make_g76_program()
    result = parse_zentrix_fanuc_turning_nc(program)
    cuts = [move for move in result.toolpath.moves if move.motion == "cut"]
    root_radius = (20.0 - 1.22687 * 1.5) / 2.0
    radial_entry = next(
        move for move in cuts
        if abs(move.start[0] - 10.0) < 1e-6
        and abs(move.end[0] - root_radius) < 0.001
        and abs(move.end[2] - move.start[2]) < 1e-6
    )
    axial_root = next(
        move for move in cuts
        if abs(move.start[0] - root_radius) < 0.001
        and abs(move.end[0] - root_radius) < 0.001
        and move.end[2] > move.start[2]
    )
    assert result.dialect == "turning"
    assert radial_entry.feed_rate_mm_min == 0.0
    assert axial_root.start[2] == pytest.approx(radial_entry.start[2])
    assert axial_root.end[2] > axial_root.start[2]
    assert any("G76: 1 цикл" in warning for warning in result.toolpath.warnings)
    assert any("винтовая линия" in warning for warning in result.toolpath.warnings)
    assert result.toolpath.estimated_time_seconds == 0.0


def test_g76_backplot_round_trips_fine_0001_input_increment():
    program, *_ = make_g76_program(0.0001)
    assert "(G76 INPUT UNIT 0.0001 MM;" in program
    assert "G76 X18.1597 " in program
    result = parse_zentrix_fanuc_turning_nc(program)
    assert any("G76: 1 цикл" in warning for warning in result.toolpath.warnings)


def test_turning_backplot_rejects_g76_without_zentrix_input_unit_marker():
    program, *_ = make_g76_program()
    marker = "(G76 INPUT UNIT 0.001 MM; RADIAL P/Q ASSUMPTION)\n"
    with pytest.raises(NCBackplotError, match="требуется комментарий ZENTRIX"):
        parse_zentrix_fanuc_turning_nc(program.replace(marker, "", 1))


def test_turning_backplot_rejects_incomplete_g76_pair():
    program, *_ = make_g76_program()
    second = next(line for line in program.splitlines() if line.startswith("G76 X"))
    with pytest.raises(NCBackplotError, match="после первого блока G76 ожидается второй блок"):
        parse_zentrix_fanuc_turning_nc(program.replace(second + "\n", "", 1))


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("G76 P020060 Q50 R0", "G76 P020090 Q50 R0", "резьбы 60°"),
        ("G76 P020060 Q50 R0", "G76 P020060 Q0 R0", "минимальная глубина Q"),
        ("G76 X18.16 Z22 R0 P920 Q500 F1.5", "G76 X18.16 Z22 R0 P1.5 Q500 F1.5", "адрес P должен быть целым"),
        ("G76 X18.16 Z22 R0 P920 Q500 F1.5", "G76 X21 Z22 R0 P920 Q500 F1.5", "должен быть положительным и меньше"),
        ("G76 X18.16 Z22 R0 P920 Q500 F1.5", "G76 X18.16 Z-6 R0 P920 Q500 F1.5", "дальше начального Z"),
        ("G76 X18.16 Z22 R0 P920 Q500 F1.5", "G76 X18.16 Z22 R0 P920 Q500 F0", "шаг резьбы F"),
        ("G76 X18.16 Z22 R0 P920 Q500 F1.5", "G76 X18.16 Z22 R0 P1 Q500 F1.5", "глубины P/Q второго блока G76"),
    ],
)
def test_turning_backplot_rejects_invalid_g76_words(old, new, message):
    program, *_ = make_g76_program()
    with pytest.raises(NCBackplotError, match=message):
        parse_zentrix_fanuc_turning_nc(program.replace(old, new, 1))


def test_turning_backplot_keeps_g71_unsupported():
    program = make_g75_program().replace("G75 R0.5", "G71 P1 Q2", 1)
    with pytest.raises(NCBackplotError, match="G71/G72/G73/G74"):
        parse_zentrix_fanuc_turning_nc(program)


def test_turning_backplot_rejects_diagonal_rapid_and_unknown_feed_mode():
    program = """%\nO1000\nG21 G18 G90 G40 G80 G98\nG54\nG50 S4000\nT0101\nM00\nG97 S1000 M03\nG00 X40\nG00 Z5\nG00 X38 Z4\nG01 Z0 F180\nM05\nM30\n%\n"""
    with pytest.raises(NCBackplotError, match="диагональный быстрый ход"):
        parse_zentrix_fanuc_turning_nc(program)

    wrong_feed_mode = program.replace("G98", "G99", 1)
    with pytest.raises(NCBackplotError, match="команды G99"):
        parse_zentrix_fanuc_turning_nc(wrong_feed_mode)


def test_main_window_labels_g75_envelope_not_cycle_simulation(qapp, tmp_path, monkeypatch):
    source = tmp_path / "turning-g75.nc"
    source.write_text(make_g75_program(), encoding="ascii")
    fake = SimpleNamespace(
        nc_backplot_result=None,
        nc_backplot_file=None,
        wcs_origin=(0.0, 0.0, 0.0),
        file_label=QLabel(),
        refresh_scene=lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(source), "NC files (*.nc)"),
    )

    MainWindow.load_nc_backplot(fake)

    assert "G75 показан радиальной огибающей" in fake.file_label.text()
    assert "P-peck и R-отвод не моделируются" in fake.file_label.text()


def test_main_window_labels_limited_g76_envelope_and_helix_omission(qapp, tmp_path, monkeypatch):
    program, *_ = make_g76_program()
    source = tmp_path / "turning-g76.nc"
    source.write_text(program, encoding="ascii")
    fake = SimpleNamespace(
        nc_backplot_result=None,
        nc_backplot_file=None,
        wcs_origin=(0.0, 0.0, 0.0),
        file_label=QLabel(),
        refresh_scene=lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (str(source), "NC files (*.nc)"),
    )

    MainWindow.load_nc_backplot(fake)

    assert "G76 показан радиальным входом" in fake.file_label.text()
    assert "винтовая линия" in fake.file_label.text()
    assert "не моделируются" in fake.file_label.text()


def test_main_window_loads_turning_nc_backplot_and_applies_wcs(qapp, tmp_path, monkeypatch):
    program, *_ = make_turning_program()
    raw_result = parse_zentrix_fanuc_turning_nc(program)
    raw_cut = next(
        move for move in raw_result.toolpath.moves if move.motion == "cut"
    )
    source = tmp_path / "turning-backplot.nc"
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
    assert fake.nc_backplot_result.dialect == "turning"
    assert "Токарный FANUC backplot" in fake.file_label.text()
    assert refreshed == [{"reset_camera": False}]
    cut = next(
        move for move in fake.nc_backplot_result.toolpath.moves
        if move.motion == "cut"
    )
    offset = (10.0, 20.0, 30.0)
    assert cut.start == pytest.approx(tuple(
        raw_cut.start[axis] + offset[axis] for axis in range(3)
    ))
    assert cut.end == pytest.approx(tuple(
        raw_cut.end[axis] + offset[axis] for axis in range(3)
    ))


def test_main_window_nc_backplot_note_describes_limited_g75_g76_support(qapp):
    window = MainWindow()
    try:
        note = window.nc_backplot_note.text()
        assert "двухблочные G75/G76" in note
        assert "радиальной огибающей" in note
        assert "диаметра впадин" in note
        assert "винтовая линия" in note
        assert "G71–G74" in note
        assert "не моделируются" in note
    finally:
        window.close()
        qapp.processEvents()
