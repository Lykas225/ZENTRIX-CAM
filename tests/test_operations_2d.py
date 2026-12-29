from dataclasses import replace
from types import SimpleNamespace

import math

import pytest

from zentrix_cam.cam_library import TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_2d import (
    generate_circular_pocket_toolpath,
    generate_circular_contour_toolpath,
    generate_drilling_pattern_toolpath,
    generate_linear_slot_toolpath,
    generate_rectangular_contour_toolpath,
    generate_rectangular_pocket_toolpath,
)


def stock(allowance=2.0):
    model = SimpleNamespace(n_points=8, bounds=(-20, 20, -15, 15, 0, 20))
    return create_stock(model, allowance=allowance)


def test_rectangular_pocket_generates_connected_safe_preview():
    result = generate_rectangular_pocket_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        width_mm=24, height_mm=18, total_depth_mm=1.0,
        depth_per_pass_mm=0.5, stepover_percent=40,
    )
    assert result.name.startswith("Прямоугольный карман")
    assert len(result.pass_levels_mm) == 2
    assert result.lane_count >= 2
    assert result.estimated_time_seconds > 0
    for previous, current in zip(result.moves, result.moves[1:]):
        assert previous.end == pytest.approx(current.start)
    for move in result.moves:
        if move.motion == "rapid" and abs(move.start[2] - move.end[2]) > 1e-9:
            assert move.start[0] == pytest.approx(move.end[0])
            assert move.start[1] == pytest.approx(move.end[1])


def test_pocket_rejects_feature_outside_stock():
    with pytest.raises(ValueError, match="выходит за границы"):
        generate_rectangular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], center_x_mm=30,
            width_mm=24, height_mm=18,
        )


def test_pocket_rejects_size_smaller_than_tool():
    with pytest.raises(ValueError, match="больше диаметра"):
        generate_rectangular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em10"], width_mm=10, height_mm=18,
        )


def test_pocket_rejects_depth_through_protective_skin():
    with pytest.raises(ValueError, match="припуск"):
        generate_rectangular_pocket_toolpath(
            stock(allowance=1.0), TOOL_LIBRARY["em6"],
            total_depth_mm=0.75, minimum_skin_mm=0.5,
        )


def test_pocket_rejects_non_center_cutting_tool():
    tool = replace(TOOL_LIBRARY["em6"], center_cutting=False)
    with pytest.raises(ValueError, match="осевой"):
        generate_rectangular_pocket_toolpath(stock(), tool)


def test_slot_generates_depth_passes_and_no_diagonal_rapid():
    result = generate_linear_slot_toolpath(
        stock(), TOOL_LIBRARY["em6"], start_x_mm=-10, start_y_mm=0,
        end_x_mm=10, end_y_mm=0, total_depth_mm=1.0,
        depth_per_pass_mm=0.5,
    )
    assert len(result.pass_levels_mm) == 2
    assert result.lane_count == 1
    assert result.estimated_time_seconds > 0
    for move in result.moves:
        if move.motion == "rapid" and abs(move.start[2] - move.end[2]) > 1e-9:
            assert move.start[0] == pytest.approx(move.end[0])
            assert move.start[1] == pytest.approx(move.end[1])


def test_slot_rejects_endpoints_outside_stock():
    with pytest.raises(ValueError, match="выходит за границы"):
        generate_linear_slot_toolpath(
            stock(), TOOL_LIBRARY["em6"],
            start_x_mm=-100, end_x_mm=10,
        )


def test_slot_rejects_zero_length():
    with pytest.raises(ValueError, match="не должны совпадать"):
        generate_linear_slot_toolpath(
            stock(), TOOL_LIBRARY["em6"],
            start_x_mm=0, start_y_mm=0, end_x_mm=0, end_y_mm=0,
        )



def test_drilling_pattern_generates_one_feed_and_retract_per_hole():
    result = generate_drilling_pattern_toolpath(
        stock(), TOOL_LIBRARY["drill8"], start_x_mm=-5, start_y_mm=-5,
        columns=3, rows=2, spacing_x_mm=10, spacing_y_mm=10,
        total_depth_mm=1.0, feed_rate_mm_min=100,
    )
    assert result.lane_count == 6
    assert len(result.pass_levels_mm) == 1
    assert sum(1 for move in result.moves if move.motion == "cut") == 6
    assert all(move.start[0] == pytest.approx(move.end[0]) and
               move.start[1] == pytest.approx(move.end[1])
               for move in result.moves if move.motion == "cut")
    assert result.estimated_time_seconds > 0


def test_drilling_pattern_supports_manual_peck_depth_with_full_retract():
    stock_result = stock()
    total_depth = 1.0
    peck_depth = 0.4
    result = generate_drilling_pattern_toolpath(
        stock_result,
        TOOL_LIBRARY["drill8"],
        start_x_mm=0,
        start_y_mm=0,
        columns=1,
        rows=1,
        total_depth_mm=total_depth,
        peck_depth_mm=peck_depth,
        feed_rate_mm_min=100,
    )

    cuts = [move for move in result.moves if move.motion == "cut"]
    retracts = [
        move for move in result.moves
        if move.motion == "rapid"
        and move.start[2] <= stock_result.bounds[5] + 1e-9
        and move.end[2] > stock_result.bounds[5]
    ]
    safe_z = stock_result.bounds[5] + 5.0
    expected_depths = (0.4, 0.8, 1.0)

    assert len(cuts) == len(expected_depths)
    assert [move.end[2] for move in cuts] == pytest.approx(
        [stock_result.bounds[5] - depth for depth in expected_depths]
    )
    assert all(move.start[2] == pytest.approx(safe_z) for move in cuts)
    assert len(retracts) == len(expected_depths)
    assert all(move.end[2] == pytest.approx(safe_z) for move in retracts)
    assert result.pass_levels_mm == pytest.approx(
        tuple(stock_result.bounds[5] - depth for depth in expected_depths)
    )
    assert any("цикл G83 не формируется" in warning for warning in result.warnings)
    assert result.estimated_time_seconds > 0


@pytest.mark.parametrize("peck_depth", [True, float("nan"), "0.5", 10**400])
def test_drilling_pattern_rejects_non_numeric_peck_depth(peck_depth):
    with pytest.raises(ValueError, match="конечным числом"):
        generate_drilling_pattern_toolpath(
            stock(),
            TOOL_LIBRARY["drill8"],
            start_x_mm=0,
            start_y_mm=0,
            columns=1,
            rows=1,
            total_depth_mm=1.0,
            peck_depth_mm=peck_depth,
        )


@pytest.mark.parametrize("peck_depth", [0, -0.1])
def test_drilling_pattern_rejects_non_positive_peck_depth(peck_depth):
    with pytest.raises(ValueError, match="больше нуля"):
        generate_drilling_pattern_toolpath(
            stock(),
            TOOL_LIBRARY["drill8"],
            start_x_mm=0,
            start_y_mm=0,
            columns=1,
            rows=1,
            total_depth_mm=1.0,
            peck_depth_mm=peck_depth,
        )


def test_drilling_pattern_caps_peck_pass_count():
    with pytest.raises(ValueError, match="peck-проходов"):
        generate_drilling_pattern_toolpath(
            stock(),
            TOOL_LIBRARY["drill8"],
            start_x_mm=0,
            start_y_mm=0,
            columns=1,
            rows=1,
            total_depth_mm=1.0,
            peck_depth_mm=1e-8,
        )


def test_drilling_pattern_rejects_non_drill_tool():
    with pytest.raises(ValueError, match="сверло"):
        generate_drilling_pattern_toolpath(stock(), TOOL_LIBRARY["em6"])


def test_drilling_pattern_rejects_holes_outside_stock():
    with pytest.raises(ValueError, match="выходит за границы"):
        generate_drilling_pattern_toolpath(
            stock(), TOOL_LIBRARY["drill8"], start_x_mm=100,
            total_depth_mm=1.0,
        )


def test_drilling_pattern_rejects_excessive_hole_count():
    with pytest.raises(ValueError, match="не более 500"):
        generate_drilling_pattern_toolpath(
            stock(), TOOL_LIBRARY["drill8"], columns=30, rows=30,
        )


def test_pocket_rejects_cutter_envelope_outside_stock():
    # The centreline remains inside stock, but the cutter envelope crosses its edge.
    with pytest.raises(ValueError, match="полного радиуса"):
        generate_rectangular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"],
            center_x_mm=-10.1, center_y_mm=0,
            width_mm=24, height_mm=18,
            total_depth_mm=1.0,
        )



def test_circular_pocket_generates_connected_concentric_rings():
    result = generate_circular_pocket_toolpath(
        stock(), TOOL_LIBRARY["em6"],
        center_x_mm=0, center_y_mm=0, diameter_mm=20,
        stepover_percent=40, total_depth_mm=1.0,
        depth_per_pass_mm=0.5, chord_tolerance_mm=0.05,
    )
    assert result.name.startswith("Круговой карман")
    assert len(result.pass_levels_mm) == 2
    assert result.lane_count >= 2
    assert result.estimated_time_seconds > 0
    for previous, current in zip(result.moves, result.moves[1:]):
        assert previous.end == pytest.approx(current.start)
    for move in result.moves:
        if move.motion == "cut":
            assert math.hypot(move.end[0], move.end[1]) <= 7.0 + 1e-8


def test_circular_pocket_helical_entry_is_continuous_and_descends_over_one_turn():
    result = generate_circular_pocket_toolpath(
        stock(), TOOL_LIBRARY["em6"], diameter_mm=20,
        total_depth_mm=1.0, depth_per_pass_mm=0.25,
        entry_mode="helix",
    )
    helical = [
        move for move in result.moves
        if move.motion == "cut" and abs(move.start[2] - move.end[2]) > 1e-9
        and math.hypot(move.end[0] - move.start[0], move.end[1] - move.start[1]) > 1e-9
    ]
    assert len(helical) > 24
    assert all(move.end[2] < move.start[2] for move in helical)
    assert all(previous.end == pytest.approx(current.start)
               for previous, current in zip(result.moves, result.moves[1:]))
    assert all(
        move.start[0] == pytest.approx(move.end[0])
        and move.start[1] == pytest.approx(move.end[1])
        for move in result.moves
        if move.motion == "rapid" and abs(move.start[2] - move.end[2]) > 1e-9
    )
    assert any("Спиральный заход" in warning for warning in result.warnings)
    assert not any(
        move.motion == "rapid" and move.end[2] < move.start[2] - 1e-9
        for move in result.moves
    )


def test_circular_pocket_helical_entry_rejects_slope_over_three_degrees():
    with pytest.raises(ValueError, match="превышает лимит 3"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], diameter_mm=20,
            total_depth_mm=0.5, depth_per_pass_mm=0.5,
            entry_mode="helix",
        )


def test_circular_pocket_rejects_unknown_entry_mode():
    with pytest.raises(ValueError, match="vertical или helix"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], entry_mode="ramp",
        )


def test_circular_pocket_checks_full_envelope_inside_stock():
    with pytest.raises(ValueError, match="полного радиуса"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"],
            center_x_mm=13, center_y_mm=0, diameter_mm=20,
        )


def test_circular_pocket_rejects_diameter_not_larger_than_tool():
    with pytest.raises(ValueError, match="больше диаметра фрезы"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], diameter_mm=6,
        )


def test_circular_pocket_rejects_invalid_stepover_and_chord_tolerance():
    with pytest.raises(ValueError, match="Перекрытие"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], stepover_percent=90,
        )
    with pytest.raises(ValueError, match="Допуск"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], chord_tolerance_mm=0,
        )


def test_circular_pocket_rejects_excessive_linearization():
    with pytest.raises(ValueError, match="требуется"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], diameter_mm=30,
            chord_tolerance_mm=0.001, max_segments_per_circle=24,
        )


def test_external_contour_offsets_tool_centre_outward_and_is_closed():
    result = generate_rectangular_contour_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        width_mm=20, height_mm=12, corner_radius_mm=2,
        contour_mode="external", total_depth_mm=1.0,
        depth_per_pass_mm=0.5, chord_tolerance_mm=0.05,
    )
    first = result.moves[1].end
    last = result.moves[-2].end
    assert first[0] == pytest.approx(last[0])
    assert first[1] == pytest.approx(last[1])
    # The pass closes in XY; its final move then retracts to safe Z.
    assert result.name.startswith("Внешний контур")
    assert len(result.pass_levels_mm) == 2


def test_internal_contour_offsets_tool_centre_inward():
    result = generate_rectangular_contour_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        width_mm=20, height_mm=16, corner_radius_mm=4,
        contour_mode="internal", total_depth_mm=0.5,
    )
    cut_points = [move.end for move in result.moves if move.motion == "cut"]
    assert max(abs(p[0]) for p in cut_points) <= 7.0 + 1e-8
    assert max(abs(p[1]) for p in cut_points) <= 5.0 + 1e-8
    assert result.name.startswith("Внутренний контур")


def test_internal_contour_rejects_corner_radius_smaller_than_tool_radius():
    with pytest.raises(ValueError, match="радиуса фрезы"):
        generate_rectangular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], width_mm=20, height_mm=16,
            corner_radius_mm=2, contour_mode="internal",
        )


def test_external_contour_checks_full_tool_envelope():
    with pytest.raises(ValueError, match="полным радиусом"):
        generate_rectangular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], center_x_mm=12,
            width_mm=20, height_mm=12, contour_mode="external",
        )


def test_contour_rejects_invalid_dimensions_and_mode():
    with pytest.raises(ValueError, match="external или internal"):
        generate_rectangular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], contour_mode="sideways",
        )
    with pytest.raises(ValueError, match="половины"):
        generate_rectangular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], corner_radius_mm=20,
        )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"center_x_mm": True}, "конечными числами"),
        ({"diameter_mm": "24"}, "конечными числами"),
        ({"safe_clearance_mm": 10**400}, "конечными числами"),
        ({"max_segments_per_circle": True}, "целым числом"),
    ],
)
def test_2d_operations_reject_boolean_string_overflow_and_boolean_limits(kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_circular_pocket_toolpath(stock(), TOOL_LIBRARY["em6"], **kwargs)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"start_x_mm": False}, "конечными числами"),
        ({"spacing_x_mm": "10"}, "конечными числами"),
        ({"total_depth_mm": 10**400}, "конечными числами"),
        ({"columns": True}, "Количество отверстий"),
    ],
)
def test_drilling_rejects_boolean_string_overflow_and_boolean_counts(kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_drilling_pattern_toolpath(stock(), TOOL_LIBRARY["drill8"], **kwargs)


@pytest.mark.parametrize(
    "generator,kwargs",
    [
        (generate_rectangular_pocket_toolpath, {"depth_per_pass_mm": 1e-8}),
        (generate_linear_slot_toolpath, {"depth_per_pass_mm": 1e-8}),
        (generate_circular_pocket_toolpath, {"depth_per_pass_mm": 1e-8}),
        (generate_rectangular_contour_toolpath, {"depth_per_pass_mm": 1e-8}),
    ],
)
def test_2d_operations_reject_excessive_depth_pass_count(generator, kwargs):
    with pytest.raises(ValueError, match="проходов по глубине"):
        generator(stock(), TOOL_LIBRARY["em6"], **kwargs)


def test_circular_pocket_rejects_excessive_curve_segment_limit():
    with pytest.raises(ValueError, match="от 24 до"):
        generate_circular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], max_segments_per_circle=10**9,
        )


def test_contour_rejects_excessive_curve_segment_limit():
    with pytest.raises(ValueError, match="от 2 до"):
        generate_rectangular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], max_segments_per_corner=10**9,
        )


def test_rectangular_pocket_ramp_entry_uses_shallow_continuous_entry():
    result = generate_rectangular_pocket_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        width_mm=30, height_mm=18, total_depth_mm=1.0,
        depth_per_pass_mm=0.5, entry_mode="ramp",
    )
    ramp_moves = [move for move in result.moves if move.motion == "cut"
                  and abs(move.start[2] - move.end[2]) > 1e-9
                  and math.hypot(move.end[0] - move.start[0],
                                 move.end[1] - move.start[1]) > 1e-9]
    assert len(ramp_moves) == 2
    assert all(move.end[2] < move.start[2] for move in ramp_moves)
    assert all(move.start[1] == pytest.approx(move.end[1]) for move in ramp_moves)
    assert all(move.feed_rate_mm_min < 500 for move in ramp_moves)
    assert all(previous.end == pytest.approx(current.start)
               for previous, current in zip(result.moves, result.moves[1:]))
    assert any("Рамповый заход" in warning for warning in result.warnings)
    assert not any(
        move.motion == "rapid" and move.end[2] < move.start[2] - 1e-9
        for move in result.moves
    )


def test_rectangular_pocket_ramp_entry_rejects_insufficient_lane_length():
    with pytest.raises(ValueError, match="недостаточна длина кармана"):
        generate_rectangular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], width_mm=12, height_mm=18,
            total_depth_mm=1.0, depth_per_pass_mm=1.0, entry_mode="ramp",
        )


def test_rectangular_pocket_rejects_unknown_entry_mode():
    with pytest.raises(ValueError, match="vertical или ramp"):
        generate_rectangular_pocket_toolpath(
            stock(), TOOL_LIBRARY["em6"], entry_mode="helix",
        )


def test_external_circular_contour_offsets_cutter_outward_and_closes():
    result = generate_circular_contour_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        diameter_mm=10.0, contour_mode="external",
        total_depth_mm=1.0, depth_per_pass_mm=0.5,
        chord_tolerance_mm=0.05,
    )
    cut_moves = [move for move in result.moves if move.motion == "cut"]
    xy_moves = [move for move in cut_moves if math.dist(move.start[:2], move.end[:2]) > 1e-9]
    assert result.name.startswith("Внешний круговой контур")
    assert len(result.pass_levels_mm) == 2
    assert len(xy_moves) >= 48
    assert xy_moves[0].start[0] == pytest.approx(8.0)
    assert xy_moves[-1].end[:2] == pytest.approx((8.0, 0.0))
    assert all(
        math.hypot(move.end[0], move.end[1]) == pytest.approx(8.0, abs=1e-6)
        for move in xy_moves
    )
    assert all(a.end == pytest.approx(b.start) for a, b in zip(result.moves, result.moves[1:]))
    assert any("линейными сегментами" in warning for warning in result.warnings)


def test_internal_circular_contour_offsets_cutter_inward():
    result = generate_circular_contour_toolpath(
        stock(), TOOL_LIBRARY["em6"], center_x_mm=0, center_y_mm=0,
        diameter_mm=16.0, contour_mode="internal",
        total_depth_mm=0.5,
    )
    xy_moves = [
        move for move in result.moves
        if move.motion == "cut" and math.dist(move.start[:2], move.end[:2]) > 1e-9
    ]
    assert result.name.startswith("Внутренний круговой контур")
    assert xy_moves
    assert all(
        math.hypot(move.end[0], move.end[1]) == pytest.approx(5.0, abs=1e-6)
        for move in xy_moves
    )
    assert any("заранее созданную полость" in warning for warning in result.warnings)


def test_circular_contour_rejects_profile_outside_stock_and_internal_profile_smaller_than_tool():
    with pytest.raises(ValueError, match="полным радиусом фрезы"):
        generate_circular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], center_x_mm=12.0,
            diameter_mm=10.0, contour_mode="external",
        )
    with pytest.raises(ValueError, match="больше диаметра фрезы"):
        generate_circular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], diameter_mm=6.0,
            contour_mode="internal",
        )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"contour_mode": "sideways"}, "external или internal"),
        ({"diameter_mm": True}, "конечными числами"),
        ({"chord_tolerance_mm": 0.0}, "Допуск"),
        ({"max_segments_per_circle": True}, "целым числом"),
        ({"chord_tolerance_mm": 0.001, "max_segments_per_circle": 24, "diameter_mm": 10.0}, "требуется"),
    ],
)
def test_circular_contour_rejects_invalid_parameters_and_excessive_linearization(kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_circular_contour_toolpath(stock(), TOOL_LIBRARY["em6"], **kwargs)


def test_circular_contour_rejects_tool_without_confirmed_axial_cutting():
    tool = replace(TOOL_LIBRARY["em6"], center_cutting=False)
    with pytest.raises(ValueError, match="осевой режущей способностью"):
        generate_circular_contour_toolpath(stock(), tool)


def test_circular_contour_helical_entry_uses_one_turn_and_allows_non_center_cutting_tool():
    tool = replace(TOOL_LIBRARY["em6"], center_cutting=False)
    result = generate_circular_contour_toolpath(
        stock(), tool, center_x_mm=0.0, center_y_mm=0.0,
        diameter_mm=10.0, contour_mode="external",
        total_depth_mm=1.0, depth_per_pass_mm=0.5,
        chord_tolerance_mm=0.05, entry_mode="helix",
    )
    cut_moves = [move for move in result.moves if move.motion == "cut"]
    ramp_moves = [
        move for move in cut_moves
        if abs(move.end[2] - move.start[2]) > 1e-9
        and math.dist(move.start[:2], move.end[:2]) > 1e-9
    ]
    full_depth_moves = [
        move for move in cut_moves
        if abs(move.end[2] - move.start[2]) <= 1e-9
        and math.dist(move.start[:2], move.end[:2]) > 1e-9
    ]
    assert len(result.pass_levels_mm) == 2
    assert len(ramp_moves) == len(full_depth_moves)
    assert len(ramp_moves) >= 48
    assert max(
        math.degrees(math.atan2(
            abs(move.end[2] - move.start[2]),
            math.dist(move.start[:2], move.end[:2]),
        ))
        for move in ramp_moves
    ) <= 3.0 + 1e-8
    assert not any(
        math.dist(move.start[:2], move.end[:2]) <= 1e-9
        and move.end[2] < stock().bounds[5] - 1e-9
        for move in cut_moves
    )
    assert any("Спиральный заход" in warning for warning in result.warnings)


def test_circular_contour_helical_entry_rejects_stepdown_over_three_degrees():
    with pytest.raises(ValueError, match="углом до 3"):
        generate_circular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], center_x_mm=0.0, center_y_mm=0.0,
            diameter_mm=8.0, contour_mode="internal",
            total_depth_mm=1.0, depth_per_pass_mm=1.0,
            entry_mode="helix",
        )


def test_circular_contour_rejects_unknown_entry_mode():
    with pytest.raises(ValueError, match="vertical или helix"):
        generate_circular_contour_toolpath(
            stock(), TOOL_LIBRARY["em6"], entry_mode="ramp",
        )
