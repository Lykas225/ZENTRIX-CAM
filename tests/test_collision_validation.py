from types import SimpleNamespace

import pytest

from zentrix_cam.cam_library import TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.collision_validation import (
    FixtureBox, MeshObstacle, check_fixture_collisions,
    check_mesh_collisions, check_turning_fixture_collisions,
)
from zentrix_cam.turning_tools import TURNING_TOOL_LIBRARY
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


def make_stock():
    return create_stock(
        SimpleNamespace(n_points=8, bounds=(-20, 20, -15, 15, 0, 20)),
        kind="block",
        allowance=2.0,
    )


def make_path(start=(-10, 0, 25), end=(10, 0, 25)):
    return ToolpathResult(
        name="fixture-check",
        moves=(ToolpathMove(start, end, "rapid", 0),),
        pass_levels_mm=(10,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )


def test_clearance_report_accepts_fixture_outside_swept_tool_and_holder():
    fixture = FixtureBox("clamp-a", "Левый зажим", (-15, -12, 4, 8, 0, 12))
    report = check_fixture_collisions(
        make_path(), TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=30, holder_length_mm=40,
    )
    assert report.is_clear
    assert report.checked_moves == 1
    assert not report.issues
    assert report.warnings


def test_detects_cutter_collision_with_fixture_during_xy_sweep():
    fixture = FixtureBox("clamp-a", "Зажим", (-1, 1, -2, 2, 0, 10))
    report = check_fixture_collisions(
        make_path(start=(-10, 0, 5), end=(10, 0, 5)), TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=30, holder_length_mm=40,
    )
    assert not report.is_clear
    assert any(issue.component == "cutter" for issue in report.issues)
    assert all(issue.move_index == 1 for issue in report.issues)


def test_detects_holder_collision_even_when_cutter_tip_is_above_fixture():
    fixture = FixtureBox("clamp-a", "Высокий зажим", (-1, 1, -2, 2, 28, 34))
    report = check_fixture_collisions(
        make_path(start=(0, 0, 5), end=(0, 0, 5)),
        TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=30, holder_length_mm=40,
    )
    assert any(issue.component == "holder" for issue in report.issues)


def test_holder_clearance_passes_when_fixture_is_below_holder_envelope():
    fixture = FixtureBox("clamp-a", "Низкий зажим", (-1, 1, -2, 2, 0, 10))
    report = check_fixture_collisions(
        make_path(start=(0, 0, 25), end=(0, 0, 25)),
        TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=30, holder_length_mm=40,
    )
    assert report.is_clear


def test_clearance_parameter_expands_collision_envelope():
    fixture = FixtureBox("clamp-a", "Зажим", (-1, 1, 4, 6, 50, 60))
    path = make_path(start=(0, 0, 25), end=(0, 0, 25))
    clear = check_fixture_collisions(
        path, TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=4, holder_length_mm=20,
    )
    close = check_fixture_collisions(
        path, TOOL_LIBRARY["em6"], make_stock(), [fixture],
        holder_diameter_mm=4, holder_length_mm=20, clearance_mm=3,
    )
    assert clear.is_clear
    assert not close.is_clear


@pytest.mark.parametrize(
    "bounds",
    [
        (0, 0, 0, 1, 0, 1),
        (0, 1, 0, 1, 2, 1),
        (0, 1, 0, float("inf"), 0, 1),
    ],
)
def test_rejects_invalid_fixture_geometry(bounds):
    fixture = FixtureBox("bad", "Некорректный зажим", bounds)
    with pytest.raises(ValueError):
        check_fixture_collisions(
            make_path(), TOOL_LIBRARY["em6"], make_stock(), [fixture],
            holder_diameter_mm=20, holder_length_mm=20,
        )


def test_rejects_duplicate_fixture_ids():
    fixtures = [
        FixtureBox("same", "Первый", (0, 1, 0, 1, 0, 1)),
        FixtureBox("same", "Второй", (2, 3, 2, 3, 2, 3)),
    ]
    with pytest.raises(ValueError, match="Повторяется ID"):
        check_fixture_collisions(
            make_path(), TOOL_LIBRARY["em6"], make_stock(), fixtures,
            holder_diameter_mm=20, holder_length_mm=20,
        )


def test_rejects_invalid_holder_dimensions():
    with pytest.raises(ValueError, match="положительными"):
        check_fixture_collisions(
            make_path(), TOOL_LIBRARY["em6"], make_stock(), [],
            holder_diameter_mm=0, holder_length_mm=20,
        )



def test_detects_holder_clearance_violation_against_imported_part_bounds():
    report = check_fixture_collisions(
        make_path(start=(0, 0, -10), end=(0, 0, -10)),
        TOOL_LIBRARY["em6"], make_stock(), [],
        holder_diameter_mm=30, holder_length_mm=40,
    )
    assert any(issue.component == "part-clearance" for issue in report.issues)


def test_milling_fixture_check_warns_when_no_fixture_boxes_are_configured():
    report = check_fixture_collisions(
        make_path(),
        TOOL_LIBRARY["em6"],
        make_stock(),
        [],
        holder_diameter_mm=20,
        holder_length_mm=30,
    )
    assert report.is_clear
    assert any("Прямоугольные зажимы не заданы" in warning for warning in report.warnings)
    assert any("только проверка державки" in warning for warning in report.warnings)


def test_turning_fixture_check_warns_when_no_fixture_boxes_are_configured():
    report = check_turning_fixture_collisions(
        make_path(),
        TURNING_TOOL_LIBRARY["turn_cnmg_right"],
        [],
    )
    assert report.is_clear
    assert any("Прямоугольные зажимы не заданы" in warning for warning in report.warnings)
    assert any("не проверялись" in warning for warning in report.warnings)


def test_mesh_collision_detects_cutter_against_closed_triangle_mesh():
    import pyvista as pv

    tool = TOOL_LIBRARY["em6"]
    obstacle = pv.Cube(
        # The complete cube is inside the cutter cylinder. This guards
        # against missing a collision when closed solids are fully contained.
        center=(0, 0, float(tool.stickout_mm) / 2.0),
        x_length=2,
        y_length=2,
        z_length=2,
    )
    report = check_mesh_collisions(
        make_path(start=(-5, 0, 0), end=(5, 0, 0)),
        tool,
        [MeshObstacle("mesh-clamp", "3D зажим", obstacle)],
        holder_diameter_mm=20,
        holder_length_mm=30,
        max_sample_step_mm=0.25,
    )
    assert not report.is_clear
    assert any(issue.component == "cutter" for issue in report.issues)
    assert report.checked_moves == 1
    assert any("треугольным поверхностям" in warning for warning in report.warnings)


def test_mesh_collision_ignores_distant_closed_mesh():
    import pyvista as pv

    report = check_mesh_collisions(
        make_path(start=(-5, 0, 0), end=(5, 0, 0)),
        TOOL_LIBRARY["em6"],
        [MeshObstacle("far", "Далёкий зажим", pv.Cube(center=(100, 100, 100)))],
        holder_diameter_mm=20,
        holder_length_mm=30,
        max_sample_step_mm=0.5,
    )
    assert report.is_clear


def test_mesh_collision_rejects_excessive_sample_budget_without_coarsening_density():
    from dataclasses import replace
    import pyvista as pv

    tiny_tool = replace(TOOL_LIBRARY["em6"], diameter_mm=1e-8)
    obstacle = MeshObstacle("small", "Препятствие", pv.Cube())
    with pytest.raises(ValueError, match="слишком объёмная"):
        check_mesh_collisions(
            make_path(start=(-5, 0, 0), end=(5, 0, 0)),
            tiny_tool,
            [obstacle],
            holder_diameter_mm=20,
            holder_length_mm=30,
        )


def test_mesh_collision_rejects_intersection_budget_below_pose_budget():
    from dataclasses import replace
    import pyvista as pv

    tiny_tool = replace(TOOL_LIBRARY["em6"], diameter_mm=0.001)
    obstacles = [
        MeshObstacle(f"small-{index}", f"Препятствие {index}", pv.Cube())
        for index in range(3)
    ]
    with pytest.raises(ValueError, match="200000 проверок"):
        check_mesh_collisions(
            make_path(start=(-5, 0, 0), end=(5, 0, 0)),
            tiny_tool,
            obstacles,
            holder_diameter_mm=20,
            holder_length_mm=30,
        )


def test_mesh_collision_with_no_obstacles_reports_that_no_geometry_was_checked():
    report = check_mesh_collisions(
        make_path(),
        TOOL_LIBRARY["em6"],
        [],
        holder_diameter_mm=20,
        holder_length_mm=30,
    )
    assert report.is_clear
    assert report.checked_moves == 1
    assert any("не выполнялась" in warning for warning in report.warnings)


def test_mesh_collision_rejects_open_surface():
    import pyvista as pv

    open_surface = pv.Plane(i_resolution=2, j_resolution=2)
    with pytest.raises(ValueError, match="замкнутой поверхностью"):
        check_mesh_collisions(
            make_path(),
            TOOL_LIBRARY["em6"],
            [MeshObstacle("open", "Открытая поверхность", open_surface)],
            holder_diameter_mm=20,
            holder_length_mm=30,
        )

def test_make_mesh_obstacle_scales_a_copy_and_preserves_source_geometry():
    import pyvista as pv
    from zentrix_cam.collision_validation import make_mesh_obstacle

    source = pv.Cube(center=(1, 2, 3))
    original_bounds = source.bounds
    obstacle = make_mesh_obstacle(
        "scaled", "Масштабированный зажим", source, scale_to_mm=25.4
    )
    assert obstacle.geometry.bounds == pytest.approx(
        tuple(value * 25.4 for value in original_bounds)
    )
    assert source.bounds == pytest.approx(original_bounds)


def test_make_mesh_obstacle_rejects_open_surface_and_invalid_scale():
    import pyvista as pv
    from zentrix_cam.collision_validation import make_mesh_obstacle

    with pytest.raises(ValueError, match="замкнутой поверхностью"):
        make_mesh_obstacle(
            "open", "Открытая поверхность",
            pv.Plane(i_resolution=2, j_resolution=2),
        )
    with pytest.raises(ValueError, match="(?i)масштаб"):
        make_mesh_obstacle("bad-scale", "Плохой масштаб", pv.Cube(), scale_to_mm=0)


def make_turning_path(start=(-20, 0, 10), end=(20, 0, 10)):
    return ToolpathResult(
        name="turning-fixture-check",
        moves=(ToolpathMove(start, end, "rapid", 0),),
        pass_levels_mm=(10,),
        lane_count=1,
        stepover_mm=0,
        estimated_time_seconds=1,
        warnings=(),
    )


def test_turning_fixture_check_detects_conservative_tool_envelope():
    from zentrix_cam.turning_tools import TURNING_TOOL_LIBRARY
    from zentrix_cam.collision_validation import check_turning_fixture_collisions

    tool = TURNING_TOOL_LIBRARY["turn_cnmg_right"]
    fixture = FixtureBox("turret-near", "Оснастка рядом с траекторией", (0, 1, -1, 1, 9, 11))
    report = check_turning_fixture_collisions(make_turning_path(), tool, [fixture])

    assert not report.is_clear
    assert report.checked_moves == 1
    assert report.issues[0].component == "turning-tool-envelope"
    assert report.issues[0].fixture_id == "turret-near"
    assert report.warnings


def test_turning_fixture_check_applies_user_clearance_to_envelope():
    from zentrix_cam.turning_tools import TURNING_TOOL_LIBRARY
    from zentrix_cam.collision_validation import check_turning_fixture_collisions

    tool = TURNING_TOOL_LIBRARY["turn_cnmg_right"]
    radius = tool.conservative_envelope_radius_mm
    fixture = FixtureBox(
        "clearance-test", "Проверка зазора",
        (radius + 5, radius + 10, -1, 1, 9, 11),
    )
    path = make_turning_path(start=(0, 0, 10), end=(0, 0, 10))

    clear = check_turning_fixture_collisions(path, tool, [fixture])
    close = check_turning_fixture_collisions(path, tool, [fixture], clearance_mm=6)

    assert clear.is_clear
    assert not close.is_clear


def test_turning_fixture_check_rejects_duplicate_fixture_ids():
    from zentrix_cam.turning_tools import TURNING_TOOL_LIBRARY
    from zentrix_cam.collision_validation import check_turning_fixture_collisions

    fixtures = [
        FixtureBox("same", "Первый", (0, 1, 0, 1, 0, 1)),
        FixtureBox("same", "Второй", (2, 3, 2, 3, 2, 3)),
    ]
    with pytest.raises(ValueError, match="Повторяется ID"):
        check_turning_fixture_collisions(
            make_turning_path(), TURNING_TOOL_LIBRARY["turn_cnmg_right"], fixtures
        )


def test_mesh_collision_caps_coarse_requested_sampling_to_detect_narrow_obstacle():
    import pyvista as pv

    tool = TOOL_LIBRARY["em6"]
    obstacle = pv.Cube(
        center=(0.5, 0, float(tool.stickout_mm) / 2.0),
        x_length=0.2,
        y_length=0.8,
        z_length=0.8,
    )
    report = check_mesh_collisions(
        make_path(start=(-5, 0, 0), end=(5, 0, 0)),
        tool,
        [MeshObstacle("thin", "Тонкий зажим", obstacle)],
        holder_diameter_mm=20,
        holder_length_mm=30,
        max_sample_step_mm=10.0,
    )

    assert not report.is_clear
    assert any(issue.component == "cutter" for issue in report.issues)
    assert any(warning.startswith("Проверено 41 дискретных") for warning in report.warnings)
    assert any("автоматически уменьшен" in warning for warning in report.warnings)


@pytest.mark.parametrize(
    "bounds",
    [
        (True, 1, 0, 1, 0, 1),
        (10**400, 10**400 + 1, 0, 1, 0, 1),
    ],
)
def test_fixture_validation_rejects_boolean_and_overflow_bounds(bounds):
    with pytest.raises(ValueError, match="границы"):
        FixtureBox("bad", "Некорректный зажим", bounds).validate()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("holder_diameter_mm", True),
        ("holder_length_mm", 10**400),
        ("clearance_mm", True),
    ],
)
def test_fixture_collision_rejects_boolean_and_overflow_dimensions(field, value):
    kwargs = {"holder_diameter_mm": 20, "holder_length_mm": 20, "clearance_mm": 0}
    kwargs[field] = value
    with pytest.raises(ValueError):
        check_fixture_collisions(make_path(), TOOL_LIBRARY["em6"], make_stock(), [], **kwargs)


def test_fixture_collision_rejects_boolean_and_overflow_coordinates():
    for coordinate in (True, 10**400):
        with pytest.raises(ValueError, match="координаты"):
            check_fixture_collisions(
                make_path(start=(coordinate, 0, 25)), TOOL_LIBRARY["em6"], make_stock(), [],
                holder_diameter_mm=20, holder_length_mm=20,
            )


def test_mesh_obstacle_rejects_boolean_and_overflow_scale():
    import pyvista as pv
    from zentrix_cam.collision_validation import make_mesh_obstacle

    for scale in (True, 10**400):
        with pytest.raises(ValueError):
            make_mesh_obstacle("bad-scale", "Плохой масштаб", pv.Cube(), scale_to_mm=scale)
