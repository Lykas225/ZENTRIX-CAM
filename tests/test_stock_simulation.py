from dataclasses import replace
from types import SimpleNamespace
import math

import numpy as np
import pytest

from zentrix_cam.cam_library import TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_2d import (
    generate_circular_pocket_toolpath,
    generate_linear_slot_toolpath,
    generate_rectangular_contour_toolpath,
    generate_rectangular_pocket_toolpath,
)
from zentrix_cam.toolpath_engine import generate_facing_toolpath, ToolpathMove, ToolpathResult
from zentrix_cam.stock_simulation import simulate_2p5d_stock_removal, simulate_2p5d_stock_sequence


def make_stock(kind="block"):
    model = SimpleNamespace(n_points=8, bounds=(-10, 10, -8, 8, 0, 20))
    return create_stock(model, kind=kind, allowance=2.0)


def test_facing_builds_remaining_stock_heightfield_and_volume():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_facing_toolpath(
        stock, tool, total_depth_mm=1.0, depth_per_pass_mm=0.5,
        feed_rate_mm_min=500, safe_clearance_mm=5,
    )
    result = simulate_2p5d_stock_removal(stock, tool, path, resolution_mm=0.5)
    assert result.surface.n_points == len(result.x_values_mm) * len(result.y_values_mm)
    assert result.removed_volume_mm3 > 0
    assert result.removed_node_count > 0
    assert float(result.height_map_mm.min()) < stock.bounds[5]
    assert float(result.height_map_mm[0, 0]) == pytest.approx(stock.bounds[5])
    assert result.grid_spacing_mm[0] > 0
    assert result.grid_spacing_mm[1] > 0
    assert len(result.warnings) >= 3


def test_pocket_and_slot_produce_discrete_remaining_stock_surfaces():
    stock = make_stock()
    pocket_tool = TOOL_LIBRARY["em6"]
    pocket = generate_rectangular_pocket_toolpath(
        stock, pocket_tool, width_mm=14, height_mm=12,
        total_depth_mm=0.75, depth_per_pass_mm=0.5,
        safe_clearance_mm=5,
    )
    pocket_result = simulate_2p5d_stock_removal(
        stock, pocket_tool, pocket, resolution_mm=0.4,
    )
    assert pocket_result.removed_volume_mm3 > 0

    slot = generate_linear_slot_toolpath(
        stock, pocket_tool, start_x_mm=-5, end_x_mm=5,
        total_depth_mm=0.75, depth_per_pass_mm=0.5,
        safe_clearance_mm=5,
    )
    slot_result = simulate_2p5d_stock_removal(
        stock, pocket_tool, slot, resolution_mm=0.4,
    )
    assert slot_result.removed_volume_mm3 > 0


def test_drill_simulation_builds_conical_hole_with_default_118_degree_tip():
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="drill",
        moves=(
            ToolpathMove((0, 0, top + 5), (0, 0, top), "rapid"),
            ToolpathMove((0, 0, top), (0, 0, top - 2.0), "cut", 100),
        ),
        pass_levels_mm=(top - 2.0,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    result = simulate_2p5d_stock_removal(stock, drill, path, resolution_mm=0.25)
    center_x = int(np.argmin(np.abs(result.x_values_mm)))
    center_y = int(np.argmin(np.abs(result.y_values_mm)))
    radius_x = int(np.argmin(np.abs(result.x_values_mm - 2.0)))
    outside_x = int(np.argmin(np.abs(result.x_values_mm - 5.0)))
    assert result.height_map_mm[center_y, center_x] == pytest.approx(top - 2.0)
    expected_cone_height = top - 2.0 + 2.0 / math.tan(math.radians(118.0 / 2.0))
    assert result.height_map_mm[center_y, radius_x] == pytest.approx(expected_cone_height)
    assert result.height_map_mm[center_y, outside_x] == pytest.approx(top)
    assert result.removed_volume_mm3 > 0
    assert any("118°" in warning for warning in result.warnings)


def test_drill_simulation_rejects_invalid_point_angle():
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="drill",
        moves=(ToolpathMove((0, 0, top), (0, 0, top - 1), "cut", 100),),
        pass_levels_mm=(top - 1,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="Угол вершины сверла"):
        simulate_2p5d_stock_removal(stock, drill, path, drill_point_angle_deg=180)


def test_simulation_rejects_cylindrical_stock():
    stock = make_stock(kind="cylinder")
    path = ToolpathResult(
        name="slot",
        moves=(ToolpathMove((0, 0, stock.bounds[5]), (1, 0, stock.bounds[5]), "cut", 100),),
        pass_levels_mm=(stock.bounds[5],),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="прямоугольную"):
        simulate_2p5d_stock_removal(stock, TOOL_LIBRARY["em6"], path)


def test_simulation_interpolates_ramp_height_along_xy_segment():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="linear-ramp",
        moves=(ToolpathMove((-5, 0, top), (5, 0, top - 1.0), "cut", 100),),
        pass_levels_mm=(top - 1.0,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )

    result = simulate_2p5d_stock_removal(
        stock, tool, path, resolution_mm=0.5,
    )
    row = int(np.argmin(np.abs(result.y_values_mm)))
    start_x = int(np.argmin(np.abs(result.x_values_mm - (-5.0))))
    middle_x = int(np.argmin(np.abs(result.x_values_mm)))
    end_x = int(np.argmin(np.abs(result.x_values_mm - 5.0)))

    conservative_radius = (
        tool.diameter_mm / 2.0
        - math.hypot(*result.grid_spacing_mm) / 2.0
    )
    ramp_length = 10.0
    start_drop = conservative_radius / ramp_length
    middle_drop = 0.5 + conservative_radius / ramp_length
    assert result.height_map_mm[row, start_x] == pytest.approx(top - start_drop)
    assert result.height_map_mm[row, middle_x] == pytest.approx(top - middle_drop)
    assert result.height_map_mm[row, end_x] == pytest.approx(top - 1.0)
    assert result.removed_volume_mm3 > 0
    assert any("Наклонных линейных проходов обработано: 1" in warning
               for warning in result.warnings)


def test_generated_facing_ramp_path_runs_through_heightfield_simulation():
    stock = make_stock()
    tool = TOOL_LIBRARY["em10"]
    top = stock.bounds[5]
    path = generate_facing_toolpath(
        stock, tool, total_depth_mm=0.5, depth_per_pass_mm=0.5,
        feed_rate_mm_min=500, safe_clearance_mm=5, entry_mode="ramp",
    )
    result = simulate_2p5d_stock_removal(
        stock, tool, path, resolution_mm=0.5,
    )

    assert result.removed_volume_mm3 > 0
    assert float(result.height_map_mm.min()) == pytest.approx(top - 0.5)
    assert any("Наклонных линейных проходов обработано:" in warning
               for warning in result.warnings)


def test_circular_helical_entry_runs_through_heightfield_simulation():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_circular_pocket_toolpath(
        stock, tool, diameter_mm=12,
        total_depth_mm=0.5, depth_per_pass_mm=0.25,
        entry_mode="helix", chord_tolerance_mm=0.05,
    )

    result = simulate_2p5d_stock_removal(
        stock, tool, path, resolution_mm=0.5,
    )

    assert result.removed_volume_mm3 > 0
    assert result.removed_node_count > 0
    assert any("Наклонных линейных проходов обработано:" in warning
               for warning in result.warnings)


def test_drilling_simulation_rejects_xy_ramp_move():
    stock = make_stock()
    top = stock.bounds[5]
    path = ToolpathResult(
        name="invalid-diagonal-drill",
        moves=(ToolpathMove((-5, 0, top), (5, 0, top - 1.0), "cut", 100),),
        pass_levels_mm=(top - 1.0,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="строго по Z"):
        simulate_2p5d_stock_removal(stock, TOOL_LIBRARY["drill8"], path)


def test_simulation_caps_grid_size_and_rejects_invalid_resolution():
    stock = make_stock()
    path = generate_linear_slot_toolpath(stock, TOOL_LIBRARY["em6"], total_depth_mm=0.5)
    result = simulate_2p5d_stock_removal(
        stock, TOOL_LIBRARY["em6"], path,
        resolution_mm=0.01, max_grid_cells=100,
    )
    assert (len(result.x_values_mm) - 1) * (len(result.y_values_mm) - 1) <= 100
    with pytest.raises(ValueError, match="больше нуля"):
        simulate_2p5d_stock_removal(
            stock, TOOL_LIBRARY["em6"], path, resolution_mm=0,
        )


def test_simulation_does_not_modify_source_toolpath_or_stock():
    stock = make_stock()
    original_bounds = stock.bounds
    path = generate_linear_slot_toolpath(stock, TOOL_LIBRARY["em6"], total_depth_mm=0.5)
    original_moves = path.moves
    simulate_2p5d_stock_removal(stock, TOOL_LIBRARY["em6"], path)
    assert stock.bounds == original_bounds
    assert path.moves == original_moves


def test_vertical_plunge_from_safe_clearance_is_clipped_to_stock_top():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(
        stock, tool, start_x_mm=-5, end_x_mm=5,
        total_depth_mm=0.5, safe_clearance_mm=5,
    )
    result = simulate_2p5d_stock_removal(stock, tool, path, resolution_mm=0.4)
    assert result.removed_volume_mm3 > 0
    assert float(result.height_map_mm.min()) == pytest.approx(stock.bounds[5] - 0.5)


def test_slot_default_path_fits_small_default_stock():
    stock = make_stock()
    path = generate_linear_slot_toolpath(
        stock, TOOL_LIBRARY["em6"], total_depth_mm=0.5,
    )
    radius = TOOL_LIBRARY["em6"].diameter_mm / 2
    xmin, xmax, ymin, ymax, *_ = stock.bounds
    for move in path.moves:
        for x, y, _z in (move.start, move.end):
            assert xmin + radius <= x <= xmax - radius
            assert ymin + radius <= y <= ymax - radius



def test_circular_pocket_builds_remaining_stock_heightfield():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_circular_pocket_toolpath(
        stock, tool, diameter_mm=12,
        total_depth_mm=0.5, depth_per_pass_mm=0.5,
        chord_tolerance_mm=0.05,
    )
    result = simulate_2p5d_stock_removal(
        stock, tool, path, resolution_mm=0.5,
    )
    assert result.removed_volume_mm3 > 0
    assert result.removed_node_count > 0
    assert float(result.height_map_mm.min()) < stock.bounds[5]



def test_external_and_internal_contours_produce_stock_removal_preview():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    external = generate_rectangular_contour_toolpath(
        stock, tool, width_mm=8, height_mm=4,
        corner_radius_mm=1, contour_mode="external",
        total_depth_mm=0.5, depth_per_pass_mm=0.5,
        safe_clearance_mm=5,
    )
    external_result = simulate_2p5d_stock_removal(
        stock, tool, external, resolution_mm=0.5,
    )
    assert external_result.removed_volume_mm3 > 0

    internal = generate_rectangular_contour_toolpath(
        stock, tool, width_mm=14, height_mm=12,
        corner_radius_mm=4, contour_mode="internal",
        total_depth_mm=0.5, depth_per_pass_mm=0.5,
        safe_clearance_mm=5,
    )
    internal_result = simulate_2p5d_stock_removal(
        stock, tool, internal, resolution_mm=0.5,
    )
    assert internal_result.removed_volume_mm3 > 0


def test_sequential_simulation_carries_remaining_stock_between_operations():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    first = generate_linear_slot_toolpath(
        stock, tool, start_x_mm=-5, end_x_mm=5,
        total_depth_mm=0.5, depth_per_pass_mm=0.5, safe_clearance_mm=5,
    )
    second = generate_linear_slot_toolpath(
        stock, tool, start_x_mm=-5, end_x_mm=5,
        total_depth_mm=1.0, depth_per_pass_mm=0.5, safe_clearance_mm=5,
    )
    first_result = simulate_2p5d_stock_removal(stock, tool, first, resolution_mm=0.4)
    incremental = simulate_2p5d_stock_removal(
        stock, tool, second, resolution_mm=0.4,
        initial_height_map=first_result.height_map_mm,
    )
    sequence = simulate_2p5d_stock_sequence(
        stock, [(tool, first), (tool, second)], resolution_mm=0.4,
    )
    single_deep = simulate_2p5d_stock_removal(stock, tool, second, resolution_mm=0.4)

    assert float(sequence.height_map_mm.min()) == pytest.approx(stock.bounds[5] - 1.0)
    assert sequence.removed_volume_mm3 == pytest.approx(
        first_result.removed_volume_mm3 + incremental.removed_volume_mm3
    )
    assert sequence.removed_volume_mm3 == pytest.approx(single_deep.removed_volume_mm3)
    assert incremental.removed_volume_mm3 < single_deep.removed_volume_mm3
    assert sequence.removed_node_count >= first_result.removed_node_count
    assert any("последовательно" in warning for warning in sequence.warnings)


def test_sequential_simulation_rejects_mismatched_initial_height_map():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(stock, tool, total_depth_mm=0.5)
    with pytest.raises(ValueError, match="не совпадает"):
        simulate_2p5d_stock_removal(
            stock, tool, path, initial_height_map=np.zeros((3, 3)),
        )



def test_repeated_operation_with_no_new_cut_is_valid_in_sequence():
    stock = make_stock()
    tool = TOOL_LIBRARY["em6"]
    path = generate_linear_slot_toolpath(
        stock, tool, start_x_mm=-5, end_x_mm=5,
        total_depth_mm=0.5, depth_per_pass_mm=0.5, safe_clearance_mm=5,
    )
    first = simulate_2p5d_stock_removal(stock, tool, path, resolution_mm=0.4)
    repeated = simulate_2p5d_stock_removal(
        stock, tool, path, resolution_mm=0.4,
        initial_height_map=first.height_map_mm,
    )
    assert repeated.removed_volume_mm3 == pytest.approx(0.0)
    assert np.array_equal(repeated.height_map_mm, first.height_map_mm)



@pytest.mark.parametrize("resolution", [True, "0.5", 10**400])
def test_simulation_rejects_boolean_text_and_overflow_resolution(resolution):
    stock = make_stock()
    path = generate_linear_slot_toolpath(stock, TOOL_LIBRARY["em6"], total_depth_mm=0.5)
    with pytest.raises(ValueError, match="Шаг высотной сетки"):
        simulate_2p5d_stock_removal(
            stock, TOOL_LIBRARY["em6"], path, resolution_mm=resolution,
        )


def test_simulation_rejects_boolean_grid_limit():
    stock = make_stock()
    path = generate_linear_slot_toolpath(stock, TOOL_LIBRARY["em6"], total_depth_mm=0.5)
    with pytest.raises(ValueError, match="Лимит ячеек"):
        simulate_2p5d_stock_removal(
            stock, TOOL_LIBRARY["em6"], path, max_grid_cells=True,
        )


def test_simulation_rejects_overflowing_toolpath_coordinates():
    stock = make_stock()
    path = ToolpathResult(
        name="overflow",
        moves=(ToolpathMove((0, 0, 20), (10**400, 0, 20), "cut", 100),),
        pass_levels_mm=(20,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    with pytest.raises(ValueError, match="координаты не являются числовыми тройками"):
        simulate_2p5d_stock_removal(stock, TOOL_LIBRARY["em6"], path)


def test_drill_simulation_uses_configured_135_degree_point_angle():
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="drill-135",
        moves=(
            ToolpathMove((0, 0, top + 5), (0, 0, top), "rapid"),
            ToolpathMove((0, 0, top), (0, 0, top - 2.0), "cut", 100),
        ),
        pass_levels_mm=(top - 2.0,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    result = simulate_2p5d_stock_removal(
        stock, drill, path, resolution_mm=0.25, drill_point_angle_deg=135.0,
    )
    center_x = int(np.argmin(np.abs(result.x_values_mm)))
    center_y = int(np.argmin(np.abs(result.y_values_mm)))
    radius_x = int(np.argmin(np.abs(result.x_values_mm - 2.0)))
    expected_cone_height = top - 2.0 + 2.0 / math.tan(math.radians(135.0 / 2.0))
    assert result.height_map_mm[center_y, center_x] == pytest.approx(top - 2.0)
    assert result.height_map_mm[center_y, radius_x] == pytest.approx(expected_cone_height)
    assert any("135°" in warning for warning in result.warnings)


def test_sequential_drilling_uses_each_operations_saved_point_angle():
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    top = stock.bounds[5]
    safe_z = top + 5.0

    def make_drill_path(name, x, angle):
        return ToolpathResult(
            name=name,
            moves=(
                ToolpathMove((x, 0, safe_z), (x, 0, top), "rapid"),
                ToolpathMove((x, 0, top), (x, 0, top - 1.0), "cut", 100),
                ToolpathMove((x, 0, top - 1.0), (x, 0, safe_z), "rapid"),
            ),
            pass_levels_mm=(top - 1.0,),
            lane_count=1,
            stepover_mm=0,
            estimated_time_seconds=1,
            warnings=(),
        )

    first = make_drill_path("drill-118", -4.0, 118.0)
    second = make_drill_path("drill-135", 4.0, 135.0)
    result = simulate_2p5d_stock_sequence(
        stock,
        [(drill, first, 118.0), (drill, second, 135.0)],
        resolution_mm=0.25,
    )
    assert result.removed_volume_mm3 > 0
    assert any("118°" in warning for warning in result.warnings)
    assert any("135°" in warning for warning in result.warnings)


def test_sequential_simulation_keeps_legacy_two_item_steps_at_default_118_degrees():
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    top = stock.bounds[5]
    path = ToolpathResult(
        name="legacy-drill",
        moves=(
            ToolpathMove((0, 0, top + 5), (0, 0, top), "rapid"),
            ToolpathMove((0, 0, top), (0, 0, top - 1.0), "cut", 100),
        ),
        pass_levels_mm=(top - 1.0,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )
    result = simulate_2p5d_stock_sequence(stock, [(drill, path)], resolution_mm=0.25)
    assert any("118°" in warning for warning in result.warnings)
