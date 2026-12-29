from dataclasses import replace
import math

import pytest

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.toolpath_engine import generate_facing_toolpath
from zentrix_cam.operations_2d import (
    generate_drilling_pattern_toolpath,
    generate_rectangular_contour_toolpath,
)
from zentrix_cam.fanuc_post import (
    FanucPostConfig,
    generate_fanuc_milling_program,
    write_fanuc_program,
    generate_fanuc_sequence_program,
)


def sample_toolpath():
    from types import SimpleNamespace
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -8.0, 8.0, 0.0, 20.0),
    )
    stock = create_stock(model, kind="block", allowance=2.0)
    path = generate_facing_toolpath(
        stock,
        TOOL_LIBRARY["em10"],
        total_depth_mm=1.0,
        depth_per_pass_mm=0.5,
        feed_rate_mm_min=600.0,
        spindle_rpm=2000,
        safe_clearance_mm=5.0,
    )
    return path, stock


def make_program(config=FanucPostConfig(), *, tool=None, machine=None, wcs=None):
    path, stock = sample_toolpath()
    return generate_fanuc_milling_program(
        path,
        tool or TOOL_LIBRARY["em10"],
        machine or MACHINE_LIBRARY["mill"],
        wcs if wcs is not None else get_wcs_origin(stock, "bottom_center"),
        config,
    )


def test_fanuc_program_contains_safe_modal_header_and_program_end():
    program = make_program()
    assert program.startswith("%\nO1000\n")
    assert "G21\nG17\nG90\nG40 G49 G80\nG94\nG54\n" in program
    assert "T1 M6" in program
    assert "S1000 M3" in program
    assert "(VERIFY G54, TOOL, H OFFSET AND SAFE START POSITION)" in program
    assert "\nM00\n" in program
    assert "G43 H1 Z" in program
    assert "M5\nG49\nM30\n%" in program
    assert not any(line.strip() in {"G2", "G3"} for line in program.splitlines())


def test_fanuc_program_converts_model_coordinates_to_selected_wcs():
    program = make_program(wcs=(10.0, 20.0, -2.0))
    assert "G0 X-17.000 Y-25.000" in program
    assert "Z29.000" in program


def test_fanuc_program_numbers_and_offsets_are_configurable():
    program = make_program(
        FanucPostConfig(
            program_number=4321,
            tool_number=7,
            length_offset_number=7,
            spindle_rpm=1500,
        )
    )
    assert "O4321" in program
    assert "T7 M6" in program
    assert "G43 H7 Z" in program
    assert "S1500 M3" in program


@pytest.mark.parametrize(
    "config",
    [
        FanucPostConfig(program_number=0),
        FanucPostConfig(program_number=10000),
        FanucPostConfig(tool_number=0),
        FanucPostConfig(length_offset_number=0),
        FanucPostConfig(work_offset="G55"),
        FanucPostConfig(post_profile_id="doosan_vmc_fanuc"),
    ],
)
def test_fanuc_post_rejects_unsupported_or_invalid_config(config):
    with pytest.raises(ValueError):
        make_program(config)


def test_fanuc_post_rejects_spindle_above_tool_or_machine_limit():
    with pytest.raises(ValueError, match="обороты"):
        make_program(FanucPostConfig(spindle_rpm=9000))


def test_fanuc_post_rejects_feed_above_tool_or_machine_limit():
    path, stock = sample_toolpath()
    fast_moves = tuple(
        replace(move, feed_rate_mm_min=9000.0)
        if move.motion == "cut" else move
        for move in path.moves
    )
    fast_path = replace(path, moves=fast_moves)
    with pytest.raises(ValueError, match="Подача"):
        generate_fanuc_milling_program(
            fast_path,
            TOOL_LIBRARY["em10"],
            MACHINE_LIBRARY["mill"],
            get_wcs_origin(stock, "bottom_center"),
        )


def test_fanuc_post_rejects_disconnected_trajectory():
    path, stock = sample_toolpath()
    moves = list(path.moves)
    moves[1] = replace(
        moves[1],
        start=(moves[1].start[0] + 1.0, *moves[1].start[1:]),
    )
    broken = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="разорвана"):
        generate_fanuc_milling_program(
            broken, TOOL_LIBRARY["em10"], MACHINE_LIBRARY["mill"],
            get_wcs_origin(stock, "bottom_center")
        )


def test_fanuc_post_rejects_rapid_diagonal_with_z():
    path, stock = sample_toolpath()
    moves = list(path.moves)
    moves[0] = replace(
        moves[0],
        end=(moves[0].end[0] + 1.0, moves[0].end[1], moves[0].end[2] - 1.0),
    )
    changed = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="Быстрое движение"):
        generate_fanuc_milling_program(
            changed, TOOL_LIBRARY["em10"], MACHINE_LIBRARY["mill"],
            get_wcs_origin(stock, "bottom_center")
        )


def test_fanuc_post_rejects_downward_vertical_rapid():
    path, stock = sample_toolpath()
    moves = list(path.moves)
    rapid_index = next(
        (index for index, move in enumerate(moves) if move.motion == "rapid"),
        None,
    )
    assert rapid_index is not None, "Ожидалось хотя бы одно быстрое перемещение"
    move = moves[rapid_index]
    moves[rapid_index] = replace(
        move,
        end=(move.start[0], move.start[1], move.start[2] - 1.0),
    )
    changed = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="направлено вниз по Z"):
        generate_fanuc_milling_program(
            changed, TOOL_LIBRARY["em10"], MACHINE_LIBRARY["mill"],
            get_wcs_origin(stock, "bottom_center")
        )


def test_fanuc_post_rejects_non_finite_coordinates():
    path, stock = sample_toolpath()
    moves = list(path.moves)
    moves[0] = replace(
        moves[0], end=(math.nan, moves[0].end[1], moves[0].end[2])
    )
    changed = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="конечными"):
        generate_fanuc_milling_program(
            changed, TOOL_LIBRARY["em10"], MACHINE_LIBRARY["mill"],
            get_wcs_origin(stock, "bottom_center")
        )


def test_fanuc_file_writer_accepts_nc_and_rejects_wrong_extension(tmp_path):
    program = make_program()
    output = write_fanuc_program(tmp_path / "part.nc", program)
    assert output.is_file()
    assert output.read_text(encoding="ascii") == program
    with pytest.raises(ValueError, match="расширение"):
        write_fanuc_program(tmp_path / "part.cps", program)
    with pytest.raises(ValueError, match="структуры"):
        write_fanuc_program(tmp_path / "bad.nc", "G0 X0\n")


def test_fanuc_writer_creates_parent_directory_atomically(tmp_path):
    program = make_program()
    output = write_fanuc_program(tmp_path / "nested" / "part.nc", program)
    assert output.is_file()
    assert not output.with_suffix(".nc.tmp").exists()


@pytest.mark.parametrize(
    ("contour_mode", "width", "height", "corner_radius"),
    [
        ("external", 12.0, 8.0, 2.0),
        ("internal", 16.0, 12.0, 5.0),
    ],
)
def test_rounded_rectangle_contours_generate_fanuc_nc_preview(
    contour_mode, width, height, corner_radius
):
    _path, stock = sample_toolpath()
    tool = TOOL_LIBRARY["em6"]
    contour = generate_rectangular_contour_toolpath(
        stock,
        tool,
        center_x_mm=0.0,
        center_y_mm=0.0,
        width_mm=width,
        height_mm=height,
        corner_radius_mm=corner_radius,
        contour_mode=contour_mode,
        total_depth_mm=1.0,
        depth_per_pass_mm=0.5,
        feed_rate_mm_min=300.0,
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=5.0,
    )
    program = generate_fanuc_milling_program(
        contour,
        tool,
        MACHINE_LIBRARY["mill"],
        get_wcs_origin(stock, "bottom_center"),
        FanucPostConfig(spindle_rpm=1000),
    )

    cutting_blocks = [
        line for line in program.splitlines()
        if " G1 " in line
    ]
    assert len(cutting_blocks) >= 12
    assert program.startswith("%\nO1000\n")
    assert "G54" in program
    assert "G41" not in program
    assert "G42" not in program
    assert "M30" in program



def test_multi_tool_sequence_emits_explicit_tool_changes_and_per_operation_rpm():
    from zentrix_cam.cam_operations import make_operation_record

    path10, stock = sample_toolpath()
    tool6 = TOOL_LIBRARY["em6"]
    path6 = generate_facing_toolpath(
        stock, tool6, total_depth_mm=0.5, depth_per_pass_mm=0.5,
        feed_rate_mm_min=300.0, spindle_rpm=1800, safe_clearance_mm=7.0,
    )
    first = make_operation_record(
        "facing", {"spindle_rpm": 2000, "safe_clearance_mm": 5.0}, "em10", "Черновая"
    )
    second = make_operation_record(
        "facing", {"spindle_rpm": 1800, "safe_clearance_mm": 7.0}, "em6", "Чистовая"
    )
    third = make_operation_record(
        "facing", {"spindle_rpm": 2000, "safe_clearance_mm": 5.0}, "em10", "Доработка"
    )
    program = generate_fanuc_sequence_program(
        [first, second, third],
        {first["id"]: path10, second["id"]: path6, third["id"]: path10},
        TOOL_LIBRARY, MACHINE_LIBRARY["mill"], stock,
        get_wcs_origin(stock, "bottom_center"),
        {"em10": (1, 1), "em6": (2, 2)},
        program_number=2345,
    )

    assert program.startswith("%\nO2345\n")
    assert "(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)" in program
    assert "(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)" in program
    assert program.count("T1 M6") == 2  # tool 1 is selected again after tool 2
    assert program.count("T2 M6") == 1
    assert "G43 H1 Z" in program
    assert "G43 H2 Z" in program
    assert "S2000 M3" in program
    assert "S1800 M3" in program
    assert program.index("T1 M6") < program.index("T2 M6") < program.rindex("S2000 M3")
    assert "M00" in program
    assert program.rstrip().endswith("%")


def test_multi_tool_sequence_requires_explicit_unique_offsets():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    first = make_operation_record(
        "facing", {"spindle_rpm": 2000, "safe_clearance_mm": 5.0}, "em10", "T1"
    )
    second = make_operation_record(
        "facing", {"spindle_rpm": 1800, "safe_clearance_mm": 5.0}, "em6", "T1 duplicate"
    )
    with pytest.raises(ValueError, match="уникальными"):
        generate_fanuc_sequence_program(
            [first, second],
            {first["id"]: path, second["id"]: path},
            TOOL_LIBRARY, MACHINE_LIBRARY["mill"], stock,
            get_wcs_origin(stock, "bottom_center"),
            {"em10": (1, 1), "em6": (1, 2)},
        )


def test_fanuc_milling_sequence_rejects_3d_roughing_preview():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    operation = make_operation_record(
        "roughing_3d",
        {"roughing_resolution_mm": 1.0, "roughing_stock_to_leave_mm": 0.3, "spindle_rpm": 1000},
        "em10",
        "3D roughing preview",
    )
    with pytest.raises(ValueError, match="только фрезерные"):
        generate_fanuc_sequence_program(
            [operation], {operation["id"]: path}, TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"], stock,
            get_wcs_origin(stock, "bottom_center"), {"em10": (1, 1)},
        )


def test_multi_tool_sequence_rejects_missing_tool_offset():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    operation = make_operation_record(
        "facing", {"spindle_rpm": 2000, "safe_clearance_mm": 5.0}, "em10", "No offset"
    )
    with pytest.raises(ValueError, match="не назначены"):
        generate_fanuc_sequence_program(
            [operation], {operation["id"]: path}, TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"], stock, get_wcs_origin(stock, "bottom_center"), {},
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("program_number", 1234.5),
        ("tool_number", 1.5),
        ("length_offset_number", 1.5),
        ("spindle_rpm", 1200.5),
        ("program_number", True),
        ("spindle_rpm", False),
    ],
)
def test_fanuc_post_rejects_non_integer_numeric_settings(field, value):
    config = FanucPostConfig(**{field: value})
    with pytest.raises(ValueError, match="целое число"):
        make_program(config)


def test_multi_tool_sequence_rejects_fractional_program_tool_and_rpm_numbers():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    operation = make_operation_record(
        "facing", {"spindle_rpm": 2000, "safe_clearance_mm": 5.0}, "em10", "Strict integer"
    )
    common = (
        [operation], {operation["id"]: path}, TOOL_LIBRARY, MACHINE_LIBRARY["mill"],
        stock, get_wcs_origin(stock, "bottom_center")
    )
    with pytest.raises(ValueError, match="целое число"):
        generate_fanuc_sequence_program(*common, {"em10": (1.5, 1)})
    with pytest.raises(ValueError, match="целое число"):
        generate_fanuc_sequence_program(*common, {"em10": (1, 1)}, program_number=1000.5)

    # Inject a malformed persisted record directly so this test reaches
    # the NC generator's own validation rather than the stricter record factory.
    fractional = {
        **operation,
        "id": "fractional-rpm",
        "name": "Fractional RPM",
        "parameters": {"spindle_rpm": 2000.5, "safe_clearance_mm": 5.0},
    }
    with pytest.raises(ValueError, match="целое число"):
        generate_fanuc_sequence_program(
            [fractional], {fractional["id"]: path}, TOOL_LIBRARY, MACHINE_LIBRARY["mill"],
            stock, get_wcs_origin(stock, "bottom_center"), {"em10": (1, 1)}
        )


@pytest.mark.parametrize("coordinate", [True, 10**400])
def test_fanuc_post_rejects_boolean_and_overflow_coordinates(coordinate):
    path, stock = sample_toolpath()
    moves = list(path.moves)
    moves[0] = replace(moves[0], start=(coordinate, *moves[0].start[1:]))
    with pytest.raises(ValueError, match="координаты"):
        generate_fanuc_milling_program(
            replace(path, moves=tuple(moves)), TOOL_LIBRARY["em10"],
            MACHINE_LIBRARY["mill"], get_wcs_origin(stock, "bottom_center"),
        )


def test_fanuc_post_rejects_boolean_and_overflow_cut_feed():
    path, stock = sample_toolpath()
    cut_index = next(i for i, move in enumerate(path.moves) if move.motion == "cut")
    for feed in (True, 10**400):
        moves = list(path.moves)
        moves[cut_index] = replace(moves[cut_index], feed_rate_mm_min=feed)
        with pytest.raises(ValueError, match="подача"):
            generate_fanuc_milling_program(
                replace(path, moves=tuple(moves)), TOOL_LIBRARY["em10"],
                MACHINE_LIBRARY["mill"], get_wcs_origin(stock, "bottom_center"),
            )


def test_fanuc_post_rejects_non_string_profile_id():
    with pytest.raises(ValueError):
        make_program(FanucPostConfig(post_profile_id=[]))


@pytest.mark.parametrize(
    "operation",
    [
        [],
        {"id": [], "tool_id": "em10", "parameters": {
            "spindle_rpm": 2000, "safe_clearance_mm": 5.0,
        }},
        {"id": "operation-1", "tool_id": [], "parameters": {
            "spindle_rpm": 2000, "safe_clearance_mm": 5.0,
        }},
    ],
)
def test_multi_tool_sequence_rejects_malformed_operation_records(operation):
    path, stock = sample_toolpath()
    with pytest.raises(ValueError):
        generate_fanuc_sequence_program(
            [operation], {}, TOOL_LIBRARY, MACHINE_LIBRARY["mill"], stock,
            get_wcs_origin(stock, "bottom_center"), {"em10": (1, 1)},
        )


@pytest.mark.parametrize(
    "invalid_profile_id",
    [[], {}],
)
def test_fanuc_post_rejects_unhashable_profile_identifier(invalid_profile_id):
    with pytest.raises(ValueError):
        make_program(FanucPostConfig(post_profile_id=invalid_profile_id))


@pytest.mark.parametrize(
    "invalid_clearance",
    [True, False, "1.0", float("nan"), 0.0, 100001.0],
)
def test_multi_tool_sequence_rejects_invalid_clearance_values(invalid_clearance):
    path, stock = sample_toolpath()
    # Make the path match the numeric value of the malformed values when
    # coercion would otherwise accept them.
    path = generate_facing_toolpath(
        stock,
        TOOL_LIBRARY["em10"],
        total_depth_mm=1.0,
        depth_per_pass_mm=0.5,
        feed_rate_mm_min=600.0,
        spindle_rpm=2000,
        safe_clearance_mm=1.0,
    )
    operation = {
        "id": "invalid-clearance",
        "name": "Invalid clearance",
        "operation_type": "facing",
        "tool_id": "em10",
        "parameters": {
            "spindle_rpm": 2000,
            "safe_clearance_mm": invalid_clearance,
        },
    }

    with pytest.raises(ValueError, match="безопасного зазора"):
        generate_fanuc_sequence_program(
            [operation],
            {operation["id"]: path},
            TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"],
            stock,
            get_wcs_origin(stock, "bottom_center"),
            {"em10": (1, 1)},
        )


def test_fanuc_milling_post_rejects_turning_machine_profile():
    path, stock = sample_toolpath()
    with pytest.raises(ValueError, match="фрезерный"):
        generate_fanuc_milling_program(
            path,
            TOOL_LIBRARY["em10"],
            MACHINE_LIBRARY["lathe"],
            get_wcs_origin(stock, "bottom_center"),
        )


def test_fanuc_milling_sequence_rejects_turning_machine_profile():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    operation = make_operation_record(
        "facing",
        {"spindle_rpm": 2000, "safe_clearance_mm": 5.0},
        "em10",
        "Wrong machine",
    )
    with pytest.raises(ValueError, match="фрезерный"):
        generate_fanuc_sequence_program(
            [operation],
            {operation["id"]: path},
            TOOL_LIBRARY,
            MACHINE_LIBRARY["lathe"],
            stock,
            get_wcs_origin(stock, "bottom_center"),
            {"em10": (1, 1)},
        )


def test_fanuc_milling_sequence_rejects_turning_operation_type():
    from zentrix_cam.cam_operations import make_operation_record

    path, stock = sample_toolpath()
    operation = make_operation_record(
        "turning_od",
        {"spindle_rpm": 2000, "safe_clearance_mm": 5.0},
        "em10",
        "Wrong operation type",
    )
    with pytest.raises(ValueError, match="только фрезерные"):
        generate_fanuc_sequence_program(
            [operation],
            {operation["id"]: path},
            TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"],
            stock,
            get_wcs_origin(stock, "bottom_center"),
            {"em10": (1, 1)},
        )


def _drilling_fixture(peck_enabled: bool):
    from zentrix_cam.cam_operations import make_operation_record

    _path, stock = sample_toolpath()
    drill = TOOL_LIBRARY["drill8"]
    peck_depth = 0.5
    parameters = {
        "drill_start_x_mm": -4.0,
        "drill_start_y_mm": -3.0,
        "drill_columns": 2,
        "drill_rows": 2,
        "drill_spacing_x_mm": 8.0,
        "drill_spacing_y_mm": 6.0,
        "total_depth_mm": 1.2,
        "drill_peck_enabled": peck_enabled,
        "drill_peck_depth_mm": peck_depth,
        "feed_rate_mm_min": 120.0,
        "spindle_rpm": 1200,
        "safe_clearance_mm": 5.0,
    }
    path = generate_drilling_pattern_toolpath(
        stock, drill,
        start_x_mm=parameters["drill_start_x_mm"],
        start_y_mm=parameters["drill_start_y_mm"],
        columns=parameters["drill_columns"],
        rows=parameters["drill_rows"],
        spacing_x_mm=parameters["drill_spacing_x_mm"],
        spacing_y_mm=parameters["drill_spacing_y_mm"],
        total_depth_mm=parameters["total_depth_mm"],
        peck_depth_mm=peck_depth if peck_enabled else None,
        feed_rate_mm_min=parameters["feed_rate_mm_min"],
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=parameters["safe_clearance_mm"],
    )
    operation = make_operation_record("drilling", parameters, "drill8", "Сверление")
    program = generate_fanuc_sequence_program(
        [operation], {operation["id"]: path}, TOOL_LIBRARY,
        MACHINE_LIBRARY["mill"], stock,
        get_wcs_origin(stock, "bottom_center"),
        {"drill8": (3, 3)}, program_number=3210,
    )
    return program, path, operation, stock


def test_fanuc_sequence_exports_direct_drilling_as_g81():
    program, path, _operation, _stock = _drilling_fixture(False)
    cycle_lines = [
        line for line in program.splitlines()
        if line.startswith("N") and (" G81 " in line or " G83 " in line)
    ]
    assert len(cycle_lines) == 1
    assert "G98 G81" in cycle_lines[0]
    assert "Q" not in cycle_lines[0]
    assert "X-4.000 Y-3.000" in cycle_lines[0]
    hole_blocks = [
        line for line in program.splitlines()
        if line.startswith("N") and "X" in line and "Y" in line
    ]
    assert len(hole_blocks) == 4
    assert program.splitlines().count("G80") == 1
    assert not any(" G1 " in line for line in program.splitlines())
    assert len([move for move in path.moves if move.motion == "cut"]) == 4


def test_fanuc_sequence_exports_full_retract_peck_drilling_as_g83():
    program, path, _operation, _stock = _drilling_fixture(True)
    cycle_lines = [
        line for line in program.splitlines()
        if line.startswith("N") and (" G81 " in line or " G83 " in line)
    ]
    assert len(cycle_lines) == 1
    assert "G98 G83" in cycle_lines[0]
    assert "Q0.500" in cycle_lines[0]
    assert "R" in cycle_lines[0] and " Z" in cycle_lines[0]
    hole_blocks = [
        line for line in program.splitlines()
        if line.startswith("N") and "X" in line and "Y" in line
    ]
    assert len(hole_blocks) == 4
    assert program.splitlines().count("G80") == 1
    assert not any(" G1 " in line for line in program.splitlines())
    assert len([move for move in path.moves if move.motion == "cut"]) == 12


def test_fanuc_sequence_rejects_drilling_pattern_mismatch_before_cycle_export():
    _program, path, operation, stock = _drilling_fixture(False)
    malformed_operation = {
        **operation,
        "parameters": {**operation["parameters"], "drill_rows": 1},
    }
    with pytest.raises(ValueError, match="числом отверстий"):
        generate_fanuc_sequence_program(
            [malformed_operation], {operation["id"]: path}, TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"], stock,
            get_wcs_origin(stock, "bottom_center"),
            {"drill8": (3, 3)}, program_number=3211,
        )
