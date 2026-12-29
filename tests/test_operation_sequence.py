import pytest

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_operations import make_operation_record
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_2d import (
    generate_rectangular_contour_toolpath,
    generate_rectangular_pocket_toolpath,
)
from zentrix_cam.toolpath_engine import generate_facing_toolpath
from zentrix_cam.operation_sequence import combine_operation_toolpaths


class SampleModel:
    n_points = 8
    bounds = (-20.0, 20.0, -15.0, 15.0, 0.0, 20.0)


def make_stock():
    return create_stock(SampleModel(), kind="block", allowance=3.0)


def make_facing(stock, *, rpm=1500, clearance=5.0):
    return generate_facing_toolpath(
        stock, TOOL_LIBRARY["em10"], total_depth_mm=1.0,
        depth_per_pass_mm=0.5, feed_rate_mm_min=400.0,
        spindle_rpm=rpm, safe_clearance_mm=clearance,
    )


def test_combines_operations_in_project_order_with_safe_rapid_bridge():
    stock = make_stock()
    first = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em10", "Торцевание"
    )
    second = make_operation_record(
        "pocket", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em10", "Чистовой проход"
    )
    p1 = make_facing(stock)
    p2 = generate_rectangular_pocket_toolpath(
        stock, TOOL_LIBRARY["em10"], center_x_mm=0.0, center_y_mm=0.0,
        width_mm=24.0, height_mm=18.0, total_depth_mm=1.0,
        depth_per_pass_mm=0.5, feed_rate_mm_min=400.0,
        safe_clearance_mm=5.0,
    )
    combined = combine_operation_toolpaths(
        [first, second], {first["id"]: p1, second["id"]: p2},
        TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"],
    )
    assert combined.name == "Общая последовательность (2 операций)"
    assert len(combined.moves) > len(p1.moves) + len(p2.moves)
    assert combined.moves[:len(p1.moves)] == p1.moves
    assert combined.moves[-len(p2.moves):] == p2.moves
    assert combined.moves[len(p1.moves)].motion == "rapid"
    assert combined.moves[len(p1.moves)].start[2] == pytest.approx(stock.bounds[5] + 5.0)
    assert combined.moves[len(p1.moves)].end[2] == pytest.approx(stock.bounds[5] + 5.0)
    assert all(
        left.end == pytest.approx(right.start)
        for left, right in zip(combined.moves, combined.moves[1:])
    )
    assert combined.estimated_time_seconds >= p1.estimated_time_seconds + p2.estimated_time_seconds


def test_drilling_peck_depth_is_validated_in_saved_operation_records():
    operation = make_operation_record(
        "drilling",
        {"drill_peck_depth_mm": 0.5},
        "drill8",
        "Peck drilling",
    )
    assert operation["parameters"]["drill_peck_depth_mm"] == pytest.approx(0.5)

    invalid_values = (True, 0.0, -0.1, float("nan"), float("inf"), "0.5", 100001.0)
    for value in invalid_values:
        with pytest.raises(ValueError, match="drill_peck_depth_mm"):
            make_operation_record(
                "drilling",
                {"drill_peck_depth_mm": value},
                "drill8",
                "Invalid peck drilling",
            )


def test_drilling_peck_enabled_flag_requires_boolean():
    for value in (0, 1, "true", None):
        with pytest.raises(ValueError, match="drill_peck_enabled"):
            make_operation_record(
                "drilling",
                {"drill_peck_enabled": value},
                "drill8",
                "Invalid drilling mode",
            )


def test_rejects_missing_operation_toolpath():
    stock = make_stock()
    operation = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em10", "Торцевание"
    )
    with pytest.raises(ValueError, match="Не рассчитаны траектории"):
        combine_operation_toolpaths(
            [operation], {}, TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"]
        )


def test_rejects_mixed_tools_and_spindle_speeds():
    stock = make_stock()
    first = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em10", "Фреза 10"
    )
    second = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em6", "Фреза 6"
    )
    with pytest.raises(ValueError, match="одним инструментом"):
        combine_operation_toolpaths(
            [first, second], {first["id"]: make_facing(stock), second["id"]: make_facing(stock)},
            TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"],
        )

    second_same_tool = make_operation_record(
        "facing", {"spindle_rpm": 1800, "safe_clearance_mm": 5.0}, "em10", "Другие обороты"
    )
    with pytest.raises(ValueError, match="одинаковые обороты"):
        combine_operation_toolpaths(
            [first, second_same_tool],
            {first["id"]: make_facing(stock), second_same_tool["id"]: make_facing(stock, rpm=1800)},
            TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"],
        )


def test_rejects_fractional_or_non_finite_spindle_rpm():
    stock = make_stock()
    path = make_facing(stock)
    for rpm in (1500.5, float("nan"), float("inf"), 0, True, False):
        operation = make_operation_record(
            "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0},
            "em10", f"Некорректные обороты {rpm}",
        )
        # Simulate corrupted/legacy project data after JSON-safe record creation.
        operation["parameters"]["spindle_rpm"] = rpm
        with pytest.raises(ValueError, match="оборот.*целым числом"):
            combine_operation_toolpaths(
                [operation], {operation["id"]: path},
                TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"],
            )


def test_rejects_different_safe_clearances():
    stock = make_stock()
    first = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 5.0}, "em10", "Первая"
    )
    second = make_operation_record(
        "facing", {"spindle_rpm": 1500, "safe_clearance_mm": 7.0}, "em10", "Вторая"
    )
    with pytest.raises(ValueError, match="одинаковый безопасный зазор"):
        combine_operation_toolpaths(
            [first, second],
            {first["id"]: make_facing(stock), second["id"]: make_facing(stock, clearance=7.0)},
            TOOL_LIBRARY, stock, MACHINE_LIBRARY["mill"],
        )


def test_drilling_point_angle_is_saved_and_validated():
    operation = make_operation_record(
        "drilling",
        {"drill_point_angle_deg": 135.0},
        "drill8",
        "135 degree drill",
    )
    assert operation["parameters"]["drill_point_angle_deg"] == pytest.approx(135.0)

    invalid_values = (True, 59.9, 180.0, float("nan"), float("inf"), "135")
    for value in invalid_values:
        with pytest.raises(ValueError, match="drill_point_angle_deg"):
            make_operation_record(
                "drilling",
                {"drill_point_angle_deg": value},
                "drill8",
                "Invalid drill angle",
            )


def test_legacy_drilling_record_without_point_angle_remains_valid():
    operation = make_operation_record(
        "drilling",
        {"drill_peck_depth_mm": 0.5},
        "drill8",
        "Legacy drilling",
    )
    assert "drill_point_angle_deg" not in operation["parameters"]



def test_multi_groove_turning_operation_record_round_trips_pattern_parameters():
    from zentrix_cam.cam_operations import normalize_operation_records

    record = make_operation_record(
        "turning_grooving",
        {
            "groove_start_from_front_mm": 4.0,
            "groove_width_mm": 3.0,
            "groove_count": 4,
            "groove_pitch_mm": 8.0,
            "g75_input_increment_mm": 0.001,
        },
        "turn_cnmg_right",
        "Four OD grooves",
        "groove-pattern-1",
    )
    restored = normalize_operation_records([record])[0]
    assert restored["parameters"]["groove_count"] == 4
    assert restored["parameters"]["groove_pitch_mm"] == pytest.approx(8.0)

    with pytest.raises(ValueError, match="межцентровый шаг"):
        make_operation_record(
            "turning_grooving",
            {
                "groove_width_mm": 3.0,
                "groove_count": 2,
                "groove_pitch_mm": 3.0,
            },
            "turn_cnmg_right",
        )
