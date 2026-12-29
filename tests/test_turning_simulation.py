"""Tests for the axisymmetric lathe remaining-stock preview."""
from types import SimpleNamespace

import numpy as np
import pytest

from zentrix_cam.cam_setup import create_stock
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult
from zentrix_cam.turning_simulation import simulate_turning_stock_sequence
from zentrix_cam.turning_operations import (
    generate_od_threading_preview, generate_od_parting_preview,
    generate_od_roughing_preview,
    generate_id_boring_preview,
)


def cylindrical_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 20.0),
    )
    return create_stock(model, kind="cylinder", allowance=2.0)


def threading_stock():
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 20.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    return create_stock(model, kind="cylinder", allowance=2.0)


def toolpath(*moves):
    return ToolpathResult(
        name="test turning path",
        moves=tuple(moves),
        pass_levels_mm=(),
        lane_count=1,
        stepover_mm=0.0,
        estimated_time_seconds=1.0,
        warnings=(),
    )


def test_od_simulation_reduces_outer_radius_and_builds_mesh():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((10.0, 0.0, -2.0), (10.0, 0.0, 22.0), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock, [(path, "turning_od", {})], resolution_mm=0.25,
    )

    assert result.mesh.n_points > 0
    assert result.mesh.n_cells > 0
    assert np.min(result.outer_radius_mm) == pytest.approx(10.0)
    assert result.removed_volume_mm3 > 0
    assert result.remaining_volume_mm3 < result.initial_volume_mm3
    assert len(result.warnings) >= 3



def test_od_simulation_interpolates_tapered_cut_radius_along_z():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((10.0, 0.0, 0.0), (8.0, 0.0, 20.0), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock, [(path, "turning_od", {})], resolution_mm=0.25,
    )

    front = int(np.argmin(np.abs(result.z_values_mm - 0.0)))
    middle = int(np.argmin(np.abs(result.z_values_mm - 10.0)))
    rear = int(np.argmin(np.abs(result.z_values_mm - 20.0)))
    assert result.outer_radius_mm[front] == pytest.approx(10.0)
    assert result.outer_radius_mm[middle] == pytest.approx(9.0)
    assert result.outer_radius_mm[rear] == pytest.approx(8.0)
    assert result.removed_volume_mm3 > 0


def test_id_simulation_interpolates_tapered_bore_radius_along_z():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((4.0, 0.0, 0.0), (6.0, 0.0, 20.0), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_id", {
            "initial_bore_diameter_mm": 8.0,
            "bore_depth_mm": 20.0,
        })],
        resolution_mm=0.25,
    )

    front = int(np.argmin(np.abs(result.z_values_mm - 0.0)))
    middle = int(np.argmin(np.abs(result.z_values_mm - 10.0)))
    rear = int(np.argmin(np.abs(result.z_values_mm - 20.0)))
    assert result.inner_radius_mm[front] == pytest.approx(4.0)
    assert result.inner_radius_mm[middle] == pytest.approx(5.0)
    assert result.inner_radius_mm[rear] == pytest.approx(6.0)
    assert result.removed_volume_mm3 > 0

def test_id_simulation_applies_prebore_then_enlarges_inner_radius():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((3.0, 0.0, 0.0), (6.0, 0.0, 0.0), "cut", 180.0),
        ToolpathMove((6.0, 0.0, 0.0), (6.0, 0.0, 10.0), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_id", {
            "initial_bore_diameter_mm": 8.0,
            "bore_depth_mm": 10.0,
        })],
        resolution_mm=0.25,
    )

    at_depth = int(np.argmin(np.abs(result.z_values_mm - 5.0)))
    beyond_depth = int(np.argmin(np.abs(result.z_values_mm - 15.0)))
    assert result.inner_radius_mm[at_depth] == pytest.approx(6.0)
    assert result.inner_radius_mm[beyond_depth] == pytest.approx(0.0)
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0




def test_tapered_id_simulation_interpolates_bore_radius_at_front_mid_and_depth_end():
    stock = cylindrical_stock()
    path = generate_id_boring_preview(
        stock,
        initial_bore_diameter_mm=8.0,
        target_bore_diameter_mm=12.0,
        target_bore_diameter_rear_mm=13.0,
        bore_depth_mm=20.0,
        boring_bar_width_mm=6.0,
        radial_depth_per_pass_mm=0.5,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    result = simulate_turning_stock_sequence(
        stock, [(path, "turning_id", {
            "initial_bore_diameter_mm": 8.0,
            "bore_depth_mm": 20.0,
        })], resolution_mm=0.25,
    )
    front = int(np.argmin(np.abs(result.z_values_mm - stock.model_bounds[4])))
    middle = int(np.argmin(np.abs(result.z_values_mm - (stock.model_bounds[4] + 10.0))))
    rear = int(np.argmin(np.abs(result.z_values_mm - (stock.model_bounds[4] + 20.0))))
    assert result.inner_radius_mm[front] == pytest.approx(6.0)
    assert result.inner_radius_mm[middle] == pytest.approx(6.25)
    assert result.inner_radius_mm[rear] == pytest.approx(6.5)
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0


def test_facing_simulation_removes_front_stock_allowance():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((stock.center[0] + stock.dimensions[0] / 2.0, 0.0, 0.0),
                     (stock.center[0] + 0.25, 0.0, 0.0), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock, [(path, "turning_facing", {})], resolution_mm=0.25,
    )

    assert result.z_values_mm[0] == pytest.approx(0.0)
    assert result.removed_volume_mm3 > 0
    assert result.remaining_volume_mm3 < result.initial_volume_mm3


def test_turning_simulation_rejects_bad_bore_and_unsupported_geometry():
    stock = cylindrical_stock()
    path = toolpath(
        ToolpathMove((3.0, 0.0, 0.0), (6.0, 0.0, 0.0), "cut", 180.0),
        ToolpathMove((6.0, 0.0, 0.0), (6.0, 0.0, 10.0), "cut", 180.0),
    )
    with pytest.raises(ValueError, match="исходное отверстие"):
        simulate_turning_stock_sequence(
            stock,
            [(path, "turning_id", {
                "initial_bore_diameter_mm": 40.0,
                "bore_depth_mm": 10.0,
            })],
        )
    with pytest.raises(ValueError, match="поддерживаемая стратегия"):
        simulate_turning_stock_sequence(stock, [(path, "turning_thread", {})])



@pytest.mark.parametrize("resolution", [True, "0.5", 10**400])
def test_turning_simulation_rejects_boolean_text_and_overflow_resolution(resolution):
    path = toolpath(ToolpathMove((10, 0, 0), (10, 0, 20), "cut", 100))
    with pytest.raises(ValueError, match="Шаг осевой сетки"):
        simulate_turning_stock_sequence(
            cylindrical_stock(), [(path, "turning_od", {})], resolution_mm=resolution,
        )


@pytest.mark.parametrize("limit_name,kwargs", [
    ("max_z_samples", {"max_z_samples": True}),
    ("angular_segments", {"angular_segments": True}),
])
def test_turning_simulation_rejects_boolean_grid_limits(limit_name, kwargs):
    path = toolpath(ToolpathMove((10, 0, 0), (10, 0, 20), "cut", 100))
    message = "Лимит осевой сетки" if limit_name == "max_z_samples" else "угловых сегментов"
    with pytest.raises(ValueError, match=message):
        simulate_turning_stock_sequence(
            cylindrical_stock(), [(path, "turning_od", {})], **kwargs,
        )


@pytest.mark.parametrize("value", [True, 10**400])
def test_turning_simulation_rejects_invalid_id_bore_numeric_values(value):
    path = toolpath(ToolpathMove((3, 0, 0), (6, 0, 10), "cut", 100))
    with pytest.raises(ValueError, match="исходный диаметр и глубину"):
        simulate_turning_stock_sequence(
            cylindrical_stock(),
            [(path, "turning_id", {
                "initial_bore_diameter_mm": value,
                "bore_depth_mm": 10,
            })],
        )


def test_turning_simulation_rejects_overflowing_toolpath_coordinates():
    path = toolpath(ToolpathMove((10, 0, 0), (10**400, 0, 20), "cut", 100))
    with pytest.raises(ValueError, match="координаты некорректны"):
        simulate_turning_stock_sequence(
            cylindrical_stock(), [(path, "turning_od", {})],
        )


def test_grooving_simulation_removes_material_only_inside_defined_axial_band():
    stock = cylindrical_stock()
    stock_radius = stock.dimensions[0] / 2.0
    target_radius = stock_radius - 0.75
    center_z = stock.model_bounds[4] + 5.0 + 1.5
    path = toolpath(
        ToolpathMove((stock.center[0] + stock_radius, 0.0, center_z),
                     (stock.center[0] + stock_radius - 0.375, 0.0, center_z), "cut", 180.0),
        ToolpathMove((stock.center[0] + stock_radius, 0.0, center_z),
                     (stock.center[0] + target_radius, 0.0, center_z), "cut", 180.0),
    )

    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_grooving", {
            "groove_start_from_front_mm": 5.0,
            "groove_width_mm": 3.0,
        })],
        resolution_mm=0.25,
    )

    groove_low = stock.model_bounds[4] + 5.0
    groove_high = groove_low + 3.0
    groove_band = (
        (result.z_values_mm >= groove_low - 1e-9)
        & (result.z_values_mm <= groove_high + 1e-9)
    )
    outside_band = ~groove_band
    assert np.min(result.outer_radius_mm[groove_band]) == pytest.approx(target_radius)
    assert np.min(result.outer_radius_mm[outside_band]) == pytest.approx(stock_radius)
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0


@pytest.mark.parametrize(
    "parameters",
    [
        {"groove_start_from_front_mm": -1.0, "groove_width_mm": 3.0},
        {"groove_start_from_front_mm": 5.0, "groove_width_mm": 0.0},
        {"groove_start_from_front_mm": 19.0, "groove_width_mm": 3.0},
        {"groove_start_from_front_mm": True, "groove_width_mm": 3.0},
    ],
)
def test_grooving_simulation_rejects_invalid_axial_band(parameters):
    path = toolpath(
        ToolpathMove((0.0, 0.0, 6.5), (-1.0, 0.0, 6.5), "cut", 180.0),
    )
    with pytest.raises(ValueError, match="канав"):
        simulate_turning_stock_sequence(
            cylindrical_stock(), [(path, "turning_grooving", parameters)],
        )




def test_multi_groove_simulation_removes_material_only_in_each_axial_band():
    stock = cylindrical_stock()
    stock_radius = stock.dimensions[0] / 2.0
    target_radius = stock_radius - 1.0
    groove_width = 2.0
    start = 2.0
    pitch = 5.0
    count = 3
    centres = tuple(
        stock.model_bounds[4] + start + index * pitch + groove_width / 2.0
        for index in range(count)
    )
    path = toolpath(*[
        ToolpathMove(
            (stock.center[0] + stock_radius, 0.0, centre),
            (stock.center[0] + target_radius, 0.0, centre),
            "cut",
            180.0,
        )
        for centre in centres
    ])

    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_grooving", {
            "groove_start_from_front_mm": start,
            "groove_width_mm": groove_width,
            "groove_count": count,
            "groove_pitch_mm": pitch,
        })],
        resolution_mm=0.25,
    )

    expected_bands = [
        (stock.model_bounds[4] + start + index * pitch,
         stock.model_bounds[4] + start + index * pitch + groove_width)
        for index in range(count)
    ]
    removed_mask = np.zeros_like(result.z_values_mm, dtype=bool)
    for low, high in expected_bands:
        band = (
            (result.z_values_mm >= low - 1e-9)
            & (result.z_values_mm <= high + 1e-9)
        )
        removed_mask |= band
        assert np.min(result.outer_radius_mm[band]) == pytest.approx(target_radius)
    assert np.min(result.outer_radius_mm[~removed_mask]) == pytest.approx(stock_radius)
    assert result.removed_volume_mm3 > 0


def test_threading_simulation_uses_root_diameter_for_the_configured_axial_band():
    stock = threading_stock()
    path = generate_od_threading_preview(
        stock, major_diameter_mm=20.0, thread_pitch_mm=1.0, thread_length_mm=10.0,
        radial_depth_per_pass_mm=0.5, thread_min_cut_depth_mm=0.05, finishing_passes=2,
        feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_threading", {
            "target_diameter_mm": 20.0, "thread_pitch_mm": 1.0,
            "thread_length_mm": 10.0, "safe_clearance_mm": 5.0,
        })],
        resolution_mm=0.25,
    )
    root_radius = 10.0 - 0.613435
    threaded = (result.z_values_mm >= -1e-9) & (result.z_values_mm <= 10.0 + 1e-9)
    outside = ~threaded
    assert np.min(result.outer_radius_mm[threaded]) == pytest.approx(root_radius)
    assert np.min(result.outer_radius_mm[outside]) == pytest.approx(12.0)
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0
    assert any("винтовая поверхность" in warning for warning in result.warnings)


def test_parting_simulation_removes_material_only_inside_cutoff_band():
    stock = cylindrical_stock()
    stock_radius = stock.dimensions[0] / 2.0
    path = generate_od_parting_preview(
        stock,
        parting_start_from_front_mm=5.0,
        parting_width_mm=2.0,
        radial_depth_per_pass_mm=3.0,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_parting", {
            "parting_start_from_front_mm": 5.0,
            "parting_width_mm": 2.0,
        })],
        resolution_mm=0.25,
    )
    low = stock.model_bounds[4] + 5.0
    high = low + 2.0
    band = (
        (result.z_values_mm >= low)
        & (result.z_values_mm <= high)
    )
    outside = ~band
    assert np.allclose(result.outer_radius_mm[band], 0.0, atol=1e-12)
    assert np.allclose(result.inner_radius_mm[band], 0.0, atol=1e-12)
    assert np.min(result.outer_radius_mm[outside]) == pytest.approx(stock_radius)
    assert result.parting_gap_bands_mm == ((low, high),)
    assert result.mesh_component_count == 2
    connected = result.mesh.connectivity()
    assert len(np.unique(connected.cell_data["RegionId"])) == 2
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0
    assert any("отдельных связных оболочек mesh" in warning for warning in result.warnings)


def test_multiple_parting_operations_create_three_separate_mesh_components():
    stock = cylindrical_stock()
    steps = []
    for start in (5.0, 15.0):
        path = generate_od_parting_preview(
            stock,
            parting_start_from_front_mm=start,
            parting_width_mm=2.0,
            radial_depth_per_pass_mm=3.0,
            feed_rate_mm_min=180.0,
            rapid_rate_mm_min=6000.0,
            safe_clearance_mm=5.0,
            max_feed_mm_min=3000.0,
            spindle_rpm=900,
            max_spindle_rpm=4000,
        )
        steps.append((path, "turning_parting", {
            "parting_start_from_front_mm": start,
            "parting_width_mm": 2.0,
        }))
    result = simulate_turning_stock_sequence(stock, steps, resolution_mm=0.5)

    expected_bands = (
        (stock.model_bounds[4] + 5.0, stock.model_bounds[4] + 7.0),
        (stock.model_bounds[4] + 15.0, stock.model_bounds[4] + 17.0),
    )
    assert result.parting_gap_bands_mm == expected_bands
    assert result.mesh_component_count == 3
    connected = result.mesh.connectivity()
    assert len(np.unique(connected.cell_data["RegionId"])) == 3


def test_parting_preview_preserves_exact_gap_boundaries_within_sample_budget():
    stock = cylindrical_stock()
    path = generate_od_parting_preview(
        stock,
        parting_start_from_front_mm=5.0,
        parting_width_mm=2.0,
        radial_depth_per_pass_mm=3.0,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    result = simulate_turning_stock_sequence(
        stock,
        [(path, "turning_parting", {
            "parting_start_from_front_mm": 5.0,
            "parting_width_mm": 2.0,
        })],
        resolution_mm=0.25,
        max_z_samples=100,
    )
    low, high = stock.model_bounds[4] + 5.0, stock.model_bounds[4] + 7.0
    assert np.count_nonzero(result.z_values_mm == low) == 1
    assert np.count_nonzero(result.z_values_mm == high) == 1
    assert np.any(result.z_values_mm < low)
    assert np.any(result.z_values_mm > high)

    with pytest.raises(ValueError, match="Лимит осевой сетки"):
        simulate_turning_stock_sequence(
            stock,
            [(path, "turning_parting", {
                "parting_start_from_front_mm": 5.0,
                "parting_width_mm": 2.0,
            })],
            resolution_mm=0.25,
            max_z_samples=5,
        )


def test_tapered_od_simulation_matches_both_stock_face_diameters():
    stock = cylindrical_stock()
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
    result = simulate_turning_stock_sequence(
        stock, [(path, "turning_od", {})], resolution_mm=0.25,
    )
    front = int(np.argmin(np.abs(result.z_values_mm - stock.bounds[4])))
    middle = int(np.argmin(np.abs(result.z_values_mm - (stock.bounds[4] + stock.bounds[5]) / 2.0)))
    rear = int(np.argmin(np.abs(result.z_values_mm - stock.bounds[5])))
    assert result.outer_radius_mm[front] == pytest.approx(15.0)
    assert result.outer_radius_mm[middle] == pytest.approx(15.25)
    assert result.outer_radius_mm[rear] == pytest.approx(15.5)
    assert result.removed_volume_mm3 > 0
    assert result.mesh.n_cells > 0
