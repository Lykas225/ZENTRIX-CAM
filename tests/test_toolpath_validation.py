from dataclasses import replace
from types import SimpleNamespace
import math

import pytest

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_2d import (
    generate_circular_pocket_toolpath,
    generate_drilling_pattern_toolpath,
    generate_linear_slot_toolpath,
    generate_rectangular_contour_toolpath,
    generate_rectangular_pocket_toolpath,
)
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult, generate_facing_toolpath
from zentrix_cam.toolpath_validation import validate_toolpath_result


def make_stock():
    model = SimpleNamespace(n_points=8, bounds=(-20, 20, -15, 15, 0, 20))
    return create_stock(model, kind="block", allowance=2.0)


def validate(path, stock, tool, clearance=5.0, spindle_rpm=1000):
    validate_toolpath_result(
        path, stock, tool, MACHINE_LIBRARY["mill"],
        safe_clearance_mm=clearance,
        spindle_rpm=spindle_rpm,
    )


def test_validator_accepts_all_existing_3_axis_preview_strategies():
    stock = make_stock()
    paths = [
        (generate_facing_toolpath(
            stock, TOOL_LIBRARY["em10"], total_depth_mm=0.5,
            depth_per_pass_mm=0.5, feed_rate_mm_min=500,
            safe_clearance_mm=5,
        ), TOOL_LIBRARY["em10"]),
        (generate_rectangular_pocket_toolpath(
            stock, TOOL_LIBRARY["em6"], width_mm=24, height_mm=18,
            total_depth_mm=1, depth_per_pass_mm=0.5,
            safe_clearance_mm=5,
        ), TOOL_LIBRARY["em6"]),
        (generate_linear_slot_toolpath(
            stock, TOOL_LIBRARY["em6"], total_depth_mm=1,
            depth_per_pass_mm=0.5, safe_clearance_mm=5,
        ), TOOL_LIBRARY["em6"]),
        (generate_drilling_pattern_toolpath(
            stock, TOOL_LIBRARY["drill8"], total_depth_mm=1,
            start_x_mm=-5, start_y_mm=-5, columns=2, rows=2,
            spacing_x_mm=10, spacing_y_mm=10, safe_clearance_mm=5,
        ), TOOL_LIBRARY["drill8"]),
    ]
    for path, tool in paths:
        validate(path, stock, tool)


def test_validator_rejects_xy_rapid_below_safe_clearance():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    x0 = stock.bounds[0] + tool.diameter_mm / 2
    y0 = stock.bounds[2] + tool.diameter_mm / 2
    top = stock.bounds[5]
    path = ToolpathResult(
        name="synthetic",
        moves=(
            ToolpathMove((x0, y0, top), (x0, y0, top), "rapid"),
            ToolpathMove((x0, y0, top), (x0 + 1, y0, top), "rapid"),
            ToolpathMove((x0 + 1, y0, top), (x0 + 1, y0, top - 0.5), "cut", 100),
        ),
        pass_levels_mm=(top - 0.5,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="безопасной высоте"):
        validate(path, stock, tool)


def test_validator_accepts_downward_linear_xyz_ramp_cut_move():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="linear-ramp",
        moves=(ToolpathMove((0, 0, top), (12, 0, top - 0.5), "cut", 100),),
        pass_levels_mm=(top - 0.5,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    validate(path, stock, tool)


def test_validator_rejects_linear_xyz_ramp_over_three_degrees():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="steep-ramp",
        moves=(ToolpathMove((0, 0, top), (5, 0, top - 0.5), "cut", 100),),
        pass_levels_mm=(top - 0.5,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="превышает лимит 3"):
        validate(path, stock, tool)


def test_validator_rejects_upward_linear_xyz_cut_move():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="rising-ramp",
        moves=(ToolpathMove((0, 0, top - 0.5), (1, 0, top), "cut", 100),),
        pass_levels_mm=(top,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="идти вниз по Z"):
        validate(path, stock, tool)


def test_validator_accepts_rectangular_pocket_ramp_entry():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_rectangular_pocket_toolpath(
        stock, tool, width_mm=30, height_mm=18,
        total_depth_mm=0.5, depth_per_pass_mm=0.5,
        safe_clearance_mm=5, entry_mode="ramp",
    )
    validate(path, stock, tool)
    assert not any(
        move.motion == "rapid" and move.end[2] < move.start[2] - 1e-9
        for move in path.moves
    )


def test_validator_accepts_circular_helical_entry():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_circular_pocket_toolpath(
        stock, tool, diameter_mm=20,
        total_depth_mm=0.5, depth_per_pass_mm=0.25,
        entry_mode="helix", chord_tolerance_mm=0.05,
    )
    validate(path, stock, tool)
    assert any(
        move.motion == "cut"
        and abs(move.end[0] - move.start[0]) > 1e-9
        and abs(move.end[2] - move.start[2]) > 1e-9
        for move in path.moves
    )


def test_validator_accepts_generated_facing_ramp_path():
    stock = make_stock()
    tool = TOOL_LIBRARY["em10"]
    path = generate_facing_toolpath(
        stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5,
        feed_rate_mm_min=500, safe_clearance_mm=5, entry_mode="ramp",
    )
    validate(path, stock, tool)
    assert any(
        move.motion == "cut"
        and abs(move.end[0] - move.start[0]) > 1e-9
        and abs(move.end[2] - move.start[2]) > 1e-9
        for move in path.moves
    )


def test_validator_rejects_downward_rapid_move():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="synthetic",
        moves=(
            ToolpathMove((0, 0, top + 5), (0, 0, top), "rapid"),
            ToolpathMove((0, 0, top), (0, 0, top - 0.5), "cut", 100),
        ),
        pass_levels_mm=(top - 0.5,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="направлено вниз"):
        validate(path, stock, tool)


def test_validator_rejects_feed_above_tool_limit():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(
        stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5,
        feed_rate_mm_min=tool.max_feed_mm_min + 1,
    )
    with pytest.raises(ValueError, match="превышает предел"):
        validate(path, stock, tool)


def test_validator_rejects_toolpath_disconnected_segments():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(stock, tool)
    moves = list(path.moves)
    moves[1] = replace(
        moves[1],
        start=(moves[1].start[0] + 1, moves[1].start[1], moves[1].start[2]),
    )
    broken = replace(path, moves=tuple(moves))
    with pytest.raises(ValueError, match="разорвана"):
        validate(broken, stock, tool)


def test_validator_rejects_non_finite_tool_dimensions():
    invalid_tool = replace(TOOL_LIBRARY["em6"], diameter_mm=math.nan)
    with pytest.raises(ValueError, match="конечными"):
        invalid_tool.validate()



def test_validator_rejects_spindle_above_tool_or_machine_limit():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(
        stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5,
    )
    with pytest.raises(ValueError, match="Обороты шпинделя превышают предел"):
        validate(path, stock, tool, spindle_rpm=tool.max_rpm + 1)



def test_validator_accepts_external_and_internal_rounded_rectangle_contours():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    paths = [
        generate_rectangular_contour_toolpath(
            stock, tool, width_mm=20, height_mm=12,
            corner_radius_mm=2, contour_mode="external",
            total_depth_mm=0.5, depth_per_pass_mm=0.5,
            safe_clearance_mm=5,
        ),
        generate_rectangular_contour_toolpath(
            stock, tool, width_mm=20, height_mm=16,
            corner_radius_mm=4, contour_mode="internal",
            total_depth_mm=0.5, depth_per_pass_mm=0.5,
            safe_clearance_mm=5,
        ),
    ]
    for path in paths:
        validate(path, stock, tool)



def test_validator_uses_circular_envelope_for_cylindrical_stock():
    stock = make_stock()
    cylinder_model = SimpleNamespace(n_points=8, bounds=(-20, 20, -15, 15, 0, 20))
    from zentrix_cam.cam_setup import create_stock

    cylinder = create_stock(cylinder_model, kind="cylinder", allowance=2.0)
    tool = TOOL_LIBRARY["em6"]
    cx, cy, _ = cylinder.center
    top = cylinder.bounds[5]
    valid_path = ToolpathResult(
        name="cylinder-center",
        moves=(
            ToolpathMove((cx, cy, top + 5), (cx, cy, top - 0.5), "cut", 100),
        ),
        pass_levels_mm=(top - 0.5,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    validate(valid_path, cylinder, tool)

    radius = cylinder.dimensions[0] / 2
    corner_x = cylinder.bounds[1] - tool.diameter_mm / 2
    corner_y = cylinder.bounds[3] - tool.diameter_mm / 2
    corner_path = replace(
        valid_path,
        name="cylinder-corner",
        moves=(
            ToolpathMove(
                (corner_x, corner_y, top + 5),
                (corner_x, corner_y, top - 0.5),
                "cut",
                100,
            ),
        ),
    )
    with pytest.raises(ValueError, match="формы и радиуса инструмента"):
        validate(corner_path, cylinder, tool)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("safe_clearance_mm", True, "числовое значение"),
        ("safe_clearance_mm", 10**400, "конечное число"),
        ("spindle_rpm", False, "числовое значение"),
    ],
)
def test_validator_rejects_boolean_and_overflow_setup_values(field, value, message):
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5)
    kwargs = {"safe_clearance_mm": 5.0, "spindle_rpm": 1000}
    kwargs[field] = value
    with pytest.raises(ValueError, match=message):
        validate_toolpath_result(path, stock, tool, MACHINE_LIBRARY["mill"], **kwargs)


def test_validator_rejects_overflow_and_boolean_move_coordinates_and_feed():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5)
    move = path.moves[0]
    bad_coordinate = replace(path, moves=(replace(move, start=(10**400, *move.start[1:])), *path.moves[1:]))
    with pytest.raises(ValueError, match="координаты"):
        validate(bad_coordinate, stock, tool)
    bad_boolean = replace(path, moves=(replace(move, start=(True, *move.start[1:])), *path.moves[1:]))
    with pytest.raises(ValueError, match="координаты"):
        validate(bad_boolean, stock, tool)
    cut_index = next(i for i, item in enumerate(path.moves) if item.motion == "cut")
    moves = list(path.moves)
    moves[cut_index] = replace(moves[cut_index], feed_rate_mm_min=10**400)
    with pytest.raises(ValueError, match="конечное число"):
        validate(replace(path, moves=tuple(moves)), stock, tool)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"feed_rate_mm_min": True}, "конечными числами"),
        ({"stepover_percent": "40"}, "конечными числами"),
        ({"total_depth_mm": 10**400}, "конечными числами"),
        ({"spindle_rpm": True}, "целым числом"),
    ],
)
def test_facing_toolpath_rejects_boolean_string_overflow_and_boolean_rpm(kwargs, message):
    stock = make_stock()
    with pytest.raises(ValueError, match=message):
        generate_facing_toolpath(stock, TOOL_LIBRARY["em10"], **kwargs)
