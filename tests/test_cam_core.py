from dataclasses import replace
from types import SimpleNamespace
import math

import pytest

from zentrix_cam.cam_library import (
    MACHINE_LIBRARY,
    MATERIAL_LIBRARY,
    TOOL_LIBRARY,
    calculate_cutting_data,
)
from zentrix_cam.cam_project import load_cam_project, save_cam_project
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.toolpath_engine import generate_facing_toolpath, path_polydata


def sample_model():
    return SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -8.0, 8.0, 0.0, 20.0),
    )


def sample_stock(kind="block", allowance=2.0):
    return create_stock(sample_model(), kind=kind, allowance=allowance)


def test_stock_dimensions_and_allowance_are_consistent():
    stock = sample_stock()
    assert stock.dimensions == pytest.approx((24.0, 20.0, 24.0))
    assert stock.model_bounds == pytest.approx(sample_model().bounds)
    assert stock.allowance == pytest.approx(2.0)
    assert stock.bounds == pytest.approx((-12, 12, -10, 10, -2, 22))


def test_wcs_bottom_center_and_lower_corner():
    stock = sample_stock()
    assert get_wcs_origin(stock, "bottom_center") == pytest.approx((0, 0, -2))
    assert get_wcs_origin(stock, "lower_corner") == pytest.approx((-12, -10, -2))


def test_cutting_data_respects_tool_and_machine_rpm_limits():
    data = calculate_cutting_data(
        TOOL_LIBRARY["em10"],
        MATERIAL_LIBRARY["aluminum"],
        MACHINE_LIBRARY["mill"],
    )
    assert 1 <= data.spindle_rpm <= 8000
    assert data.feed_rate_mm_min > 0
    assert data.cutting_speed_m_min > 0
    assert data.chipload_mm_tooth > 0


def test_face_path_is_generated_and_stays_above_model_skin():
    stock = sample_stock()
    toolpath = generate_facing_toolpath(
        stock,
        TOOL_LIBRARY["em10"],
        stepover_percent=40,
        total_depth_mm=1.0,
        depth_per_pass_mm=0.5,
        feed_rate_mm_min=600,
        spindle_rpm=2000,
    )
    assert toolpath.moves
    assert toolpath.lane_count >= 2
    assert len(toolpath.pass_levels_mm) == 2
    assert all(z >= 20.5 - 1e-9 for z in toolpath.pass_levels_mm)
    assert all(move.motion in ("rapid", "cut") for move in toolpath.moves)
    assert toolpath.estimated_time_seconds > 0
    assert path_polydata(toolpath, "cut").n_cells > 0
    assert path_polydata(toolpath, "rapid").n_cells > 0


def test_face_path_rejects_depth_that_would_reach_the_part():
    with pytest.raises(ValueError, match="припуск"):
        generate_facing_toolpath(
            sample_stock(allowance=1.0),
            TOOL_LIBRARY["em10"],
            total_depth_mm=0.75,
            minimum_skin_mm=0.5,
        )


def test_face_path_rejects_cylindrical_stock_for_rectangular_strategy():
    with pytest.raises(ValueError, match="прямоугольную"):
        generate_facing_toolpath(
            sample_stock(kind="cylinder"),
            TOOL_LIBRARY["em10"],
        )


def test_face_path_rejects_tool_larger_than_stock():
    oversized_center_cutting_tool = replace(
        TOOL_LIBRARY["em10"], diameter_mm=32.0
    )
    with pytest.raises(ValueError, match="слишком мала"):
        generate_facing_toolpath(
            sample_stock(allowance=2.0),
            oversized_center_cutting_tool,
        )


def test_face_path_rejects_invalid_stepover():
    with pytest.raises(ValueError, match="Перекрытие"):
        generate_facing_toolpath(
            sample_stock(),
            TOOL_LIBRARY["em10"],
            stepover_percent=95,
        )


def test_cam_project_round_trip(tmp_path):
    destination = tmp_path / "demo.zcam"
    data = {
        "part": {"path": "part.step", "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [{"strategy": "face"}],
    }
    save_cam_project(destination, data)
    loaded = load_cam_project(destination)
    assert loaded["schema_version"] == 2
    assert loaded["part"]["path"] == str((tmp_path / "part.step").resolve())
    assert loaded["part"]["source_units"] == data["part"]["source_units"]
    assert loaded["operations"] == data["operations"]


def test_cam_project_round_trips_machine_specific_operation_histories(tmp_path):
    from zentrix_cam.cam_operations import make_operation_record

    milling = make_operation_record(
        "facing", {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
        "em10", "Фрезерное торцевание", "mill-history-1",
    )
    turning = make_operation_record(
        "turning_od", {"target_diameter_mm": 28.0, "feed_rate_mm_min": 180.0},
        "turn_cnmg_right", "Токарное продольное точение", "lathe-history-1",
    )
    parting = make_operation_record(
        "turning_parting",
        {
            "parting_start_from_front_mm": 4.0,
            "parting_width_mm": 2.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_parting",
            "turning_tool_id": "turn_parting_2mm",
        },
        "turn_parting_2mm", "Отрезка 2 мм", "lathe-history-parting-1",
    )
    destination = tmp_path / "mode-histories.zcam"
    save_cam_project(destination, {
        "part": {"path": "part.step", "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [milling],
        "operation_histories": {
            "mill": [milling],
            "lathe": [turning, parting],
        },
    })

    loaded = load_cam_project(destination)

    assert [item["id"] for item in loaded["operations"]] == ["mill-history-1"]
    assert [item["id"] for item in loaded["operation_histories"]["mill"]] == [
        "mill-history-1"
    ]
    assert [item["id"] for item in loaded["operation_histories"]["lathe"]] == [
        "lathe-history-1", "lathe-history-parting-1"
    ]
    assert loaded["operation_histories"]["lathe"][1]["operation_type"] == "turning_parting"
    assert loaded["operation_histories"]["lathe"][1]["tool_id"] == "turn_parting_2mm"


def test_cam_project_rejects_parting_operation_in_wrong_mode_history(tmp_path):
    import json
    from zentrix_cam.cam_operations import make_operation_record

    parting = make_operation_record(
        "turning_parting",
        {
            "parting_start_from_front_mm": 4.0,
            "parting_width_mm": 2.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_parting",
        },
        "turn_parting_2mm", "Отрезка 2 мм", "wrong-mode-parting-1",
    )
    destination = tmp_path / "wrong-mode-parting-history.zcam"
    destination.write_text(json.dumps({
        "schema_version": 1,
        "part": {"path": "", "source_units": "mm"},
        "machine": {"type": "mill"},
        "stock": {"kind": "block"},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "operation_histories": {"mill": [parting]},
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="токарная стратегия"):
        load_cam_project(destination)


def test_cam_project_round_trips_fixture_boxes(tmp_path):
    destination = tmp_path / "fixtures.zcam"
    fixtures = [
        {
            "fixture_id": "fixture-01",
            "name": "Левые тиски",
            "bounds": [-30.0, -20.0, -15.0, 15.0, -2.0, 18.0],
        }
    ]
    data = {
        "part": {"path": "part.step", "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "fixtures": fixtures,
    }
    save_cam_project(destination, data)
    loaded = load_cam_project(destination)
    assert loaded["fixtures"] == fixtures


def test_cam_project_rejects_invalid_version(tmp_path):
    destination = tmp_path / "invalid.zcam"
    destination.write_text(
        '{"schema_version": 99, "part": {}, "machine": {}, "stock": {}, "tool": {}, "operations": []}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="не поддерживается"):
        load_cam_project(destination)

def test_face_path_rejects_non_center_cutting_face_mill():
    tool = replace(TOOL_LIBRARY["em10"], center_cutting=False)
    with pytest.raises(ValueError, match="осевого врезания"):
        generate_facing_toolpath(sample_stock(), tool)


def test_face_path_ramp_entry_is_continuous_and_supports_non_center_cutting_tools():
    tool = replace(TOOL_LIBRARY["em10"], center_cutting=False)
    result = generate_facing_toolpath(
        sample_stock(), tool, total_depth_mm=0.6, depth_per_pass_mm=0.3,
        feed_rate_mm_min=600, entry_mode="ramp",
    )
    ramp_moves = [
        move for move in result.moves
        if move.motion == "cut"
        and abs(move.start[2] - move.end[2]) > 1e-9
        and math.hypot(move.end[0] - move.start[0], move.end[1] - move.start[1]) > 1e-9
    ]
    assert len(ramp_moves) == result.lane_count * len(result.pass_levels_mm)
    assert all(
        math.degrees(math.atan2(abs(move.end[2] - move.start[2]),
                                abs(move.end[0] - move.start[0]))) <= 3.0 + 1e-8
        for move in ramp_moves
    )
    assert all(move.feed_rate_mm_min == pytest.approx(150.0) for move in ramp_moves)
    assert all(
        move.start[:2] == pytest.approx(move.end[:2])
        for move in result.moves
        if move.motion == "rapid" and abs(move.start[2] - move.end[2]) > 1e-9
    )
    assert all(
        previous.end == pytest.approx(current.start)
        for previous, current in zip(result.moves, result.moves[1:])
    )
    assert any("Рамповый заход" in warning for warning in result.warnings)


def test_face_path_ramp_entry_rejects_insufficient_lane_length():
    narrow_model = SimpleNamespace(
        n_points=8, bounds=(-7.5, 7.5, -8.0, 8.0, 0.0, 20.0)
    )
    narrow_stock = create_stock(narrow_model, kind="block", allowance=2.0)
    with pytest.raises(ValueError, match="недостаточна длина прохода"):
        generate_facing_toolpath(
            narrow_stock, TOOL_LIBRARY["em10"],
            total_depth_mm=0.5, depth_per_pass_mm=0.5, entry_mode="ramp",
        )


def test_face_path_rejects_unknown_entry_mode():
    with pytest.raises(ValueError, match="vertical или ramp"):
        generate_facing_toolpath(sample_stock(), TOOL_LIBRARY["em10"], entry_mode="helix")


def test_post_library_reads_cps_metadata_without_execution(tmp_path):
    from zentrix_cam.post_library import inspect_cps_file

    cps = tmp_path / "fanuc.cps"
    cps.write_text(
        'description = "Generic FANUC";\n'
        'vendor = "Fanuc";\n'
        'extension = "nc";\n'
        'minimumRevision = 45702;\n'
        'certificationLevel = 2;\n'
        'capabilities = CAPABILITY_MILLING | CAPABILITY_MACHINE_SIMULATION;\n'
        'dangerous_call();\n',
        encoding="utf-8",
    )

    info = inspect_cps_file(cps)
    assert info.name == "Generic FANUC"
    assert info.vendor == "Fanuc"
    assert info.extension == "nc"
    assert info.minimum_revision == 45702
    assert info.certification_level == 2
    assert "CAPABILITY_MILLING" in info.capabilities
    assert len(info.sha256) == 64


def test_post_library_rejects_non_cps_files(tmp_path):
    from zentrix_cam.post_library import inspect_cps_file

    other = tmp_path / "not_a_post.txt"
    other.write_text("not a CPS file", encoding="utf-8")
    with pytest.raises(ValueError, match="расширение .cps"):
        inspect_cps_file(other)


def test_post_library_scans_nested_cps_files_and_skips_invalid(tmp_path):
    from zentrix_cam.post_library import scan_cps_directory

    nested = tmp_path / "vendor" / "posts"
    nested.mkdir(parents=True)
    (nested / "fanuc.cps").write_text(
        'description = "FANUC";\nvendor = "Fanuc";',
        encoding="utf-8",
    )
    (nested / "broken.cps").write_text("", encoding="utf-8")
    (nested / "readme.txt").write_text("ignore", encoding="utf-8")

    posts = scan_cps_directory(tmp_path)
    assert [post.name for post in posts] == ["FANUC"]


def test_operation_records_round_trip_multiple_independent_operations():
    from zentrix_cam.cam_operations import make_operation_record, normalize_operation_records

    first = make_operation_record(
        "facing", {"total_depth_mm": 1.5, "feed_rate_mm_min": 400}, "em10", "Торцевание"
    )
    second = make_operation_record(
        "pocket", {"width_mm": 22.0, "height_mm": 14.0, "total_depth_mm": 3.0},
        "em6", "Карман",
    )
    restored = normalize_operation_records([first, second])
    assert len(restored) == 2
    assert restored[0]["parameters"]["total_depth_mm"] == pytest.approx(1.5)
    assert restored[1]["parameters"]["width_mm"] == pytest.approx(22.0)
    assert restored[0]["tool_id"] == "em10"
    assert restored[1]["tool_id"] == "em6"
    assert restored[0]["id"] != restored[1]["id"]


def test_operation_records_migrate_legacy_flat_project_operations():
    from zentrix_cam.cam_operations import normalize_operation_records

    restored = normalize_operation_records([
        {
            "strategy": "rectangular_pocket",
            "operation_type": "pocket",
            "name": "Старый карман",
            "tool_id": "em10",
            "width_mm": 18.0,
            "total_depth_mm": 2.0,
        }
    ])
    assert restored[0]["operation_type"] == "pocket"
    assert restored[0]["strategy"] == "rectangular_pocket"
    assert restored[0]["parameters"]["width_mm"] == pytest.approx(18.0)
    assert restored[0]["id"] == "legacy-0001"


def test_operation_records_reject_duplicate_ids_and_non_json_values():
    from zentrix_cam.cam_operations import make_operation_record, normalize_operation_records

    record = make_operation_record("facing", {"total_depth_mm": 1.0}, "em10")
    with pytest.raises(ValueError, match="Повторяется ID"):
        normalize_operation_records([record, record])
    with pytest.raises(ValueError, match="не могут быть сохранены"):
        make_operation_record("facing", {"bad": float("nan")}, "em10")



def test_cam_project_stores_internal_dependencies_as_relative_paths(tmp_path):
    import json

    project_dir = tmp_path / "portable-job"
    project_dir.mkdir()
    model = project_dir / "models" / "part.step"
    obstacle = project_dir / "fixtures" / "clamp.stl"
    post = project_dir / "posts" / "fanuc.cps"
    for path in (model, obstacle, post):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture", encoding="utf-8")

    destination = project_dir / "project.zcam"
    data = {
        "part": {"path": str(model), "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "mesh_obstacles": [{
            "obstacle_id": "obstacle-1",
            "name": "clamp",
            "path": str(obstacle),
            "scale_to_mm": 1.0,
        }],
        "postprocessor": {"path": str(post), "name": "FANUC"},
    }

    save_cam_project(destination, data)
    stored = json.loads(destination.read_text(encoding="utf-8"))
    assert stored["part"]["path"] == "models/part.step"
    assert stored["mesh_obstacles"][0]["path"] == "fixtures/clamp.stl"
    assert stored["postprocessor"]["path"] == "posts/fanuc.cps"

    loaded = load_cam_project(destination)
    assert loaded["part"]["path"] == str(model.resolve())
    assert loaded["mesh_obstacles"][0]["path"] == str(obstacle.resolve())
    assert loaded["postprocessor"]["path"] == str(post.resolve())


def test_cam_project_resolves_legacy_relative_paths_from_project_folder(tmp_path):
    import json

    project_dir = tmp_path / "legacy-job"
    project_dir.mkdir()
    model = project_dir / "part.step"
    model.write_text("fixture", encoding="utf-8")
    destination = project_dir / "legacy.zcam"
    destination.write_text(json.dumps({
        "schema_version": 1,
        "part": {"path": "part.step"},
        "machine": {"type": "mill"},
        "stock": {"kind": "block"},
        "tool": {"tool_id": "em10"},
        "operations": [],
    }), encoding="utf-8")

    loaded = load_cam_project(destination)
    assert loaded["part"]["path"] == str(model.resolve())


def test_cam_project_rejects_invalid_section_types(tmp_path):
    import json

    destination = tmp_path / "invalid-section.zcam"
    destination.write_text(json.dumps({
        "schema_version": 1,
        "part": [],
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="Раздел 'part'"):
        load_cam_project(destination)


def test_cam_project_rejects_non_finite_json_constants(tmp_path):
    destination = tmp_path / "non-finite.zcam"
    destination.write_text(
        '{"schema_version": 1, "part": {}, "machine": {}, "stock": {}, '
        '"tool": {}, "operations": [], "extra": NaN}',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="некорректные данные"):
        load_cam_project(destination)



def test_cam_project_copies_external_dependencies_into_assets_folder(tmp_path):
    import json
    from pathlib import Path

    project_dir = tmp_path / "portable-job"
    project_dir.mkdir()
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    model = external_dir / "part.step"
    obstacle = external_dir / "clamp.stl"
    post = external_dir / "fanuc.cps"
    model.write_bytes(b"STEP geometry fixture")
    obstacle.write_bytes(b"STL geometry fixture")
    post.write_bytes(b"CPS metadata fixture")

    destination = project_dir / "project.zcam"
    data = {
        "part": {"path": str(model), "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "mesh_obstacles": [{
            "obstacle_id": "obstacle-1",
            "name": "clamp",
            "path": str(obstacle),
            "scale_to_mm": 1.0,
        }],
        "postprocessor": {"path": str(post), "name": "FANUC"},
    }

    save_cam_project(destination, data)
    stored = json.loads(destination.read_text(encoding="utf-8"))
    project_assets = project_dir / "project_assets"
    assert stored["part"]["path"].startswith("project_assets/")
    assert stored["mesh_obstacles"][0]["path"].startswith("project_assets/")
    assert stored["postprocessor"]["path"].startswith("project_assets/")

    for relative, original in (
        (stored["part"]["path"], model),
        (stored["mesh_obstacles"][0]["path"], obstacle),
        (stored["postprocessor"]["path"], post),
    ):
        copied = project_dir / relative
        assert copied.is_file()
        assert copied.read_bytes() == original.read_bytes()

    loaded = load_cam_project(destination)
    assert Path(loaded["part"]["path"]).read_bytes() == model.read_bytes()
    assert Path(loaded["mesh_obstacles"][0]["path"]).read_bytes() == obstacle.read_bytes()
    assert Path(loaded["postprocessor"]["path"]).read_bytes() == post.read_bytes()


def test_cam_project_keeps_missing_external_dependency_reference(tmp_path):
    import json

    project_dir = tmp_path / "job"
    project_dir.mkdir()
    missing = (tmp_path / "not-present" / "part.step").resolve()
    destination = project_dir / "project.zcam"
    save_cam_project(destination, {
        "part": {"path": str(missing)},
        "machine": {"type": "mill"},
        "stock": {"kind": "block"},
        "tool": {"tool_id": "em10"},
        "operations": [],
    })

    stored = json.loads(destination.read_text(encoding="utf-8"))
    assert stored["part"]["path"] == str(missing)
    loaded = load_cam_project(destination)
    assert loaded["part"]["path"] == str(missing)



def test_find_missing_project_files_reports_all_dependency_types(tmp_path):
    from zentrix_cam.cam_project import find_missing_project_files

    data = {
        "part": {"path": str(tmp_path / "missing.step")},
        "mesh_obstacles": [{
            "name": "left clamp",
            "path": str(tmp_path / "missing.stl"),
        }],
        "postprocessor": {
            "name": "FANUC custom",
            "path": str(tmp_path / "missing.cps"),
        },
    }

    missing = find_missing_project_files(data)
    assert [item["kind"] for item in missing] == [
        "CAD-модель", "3D-препятствие", "постпроцессор"
    ]
    assert [item["name"] for item in missing] == [
        "missing.step", "left clamp", "FANUC custom"
    ]


def test_find_missing_project_files_ignores_available_dependencies(tmp_path):
    from zentrix_cam.cam_project import find_missing_project_files

    model = tmp_path / "part.step"
    obstacle = tmp_path / "clamp.stl"
    post = tmp_path / "fanuc.cps"
    for path in (model, obstacle, post):
        path.write_text("available", encoding="utf-8")

    assert find_missing_project_files({
        "part": {"path": str(model)},
        "mesh_obstacles": [{"name": "clamp", "path": str(obstacle)}],
        "postprocessor": {"path": str(post)},
    }) == []


def test_cam_project_rejects_invalid_fixture_geometry_before_ui_restore(tmp_path):
    import json

    destination = tmp_path / "invalid-fixture.zcam"
    destination.write_text(json.dumps({
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
        "fixtures": [{
            "fixture_id": "clamp-1",
            "name": "Clamp",
            "bounds": [10, 0, 0, 10, 0, 10],
        }],
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="размеры должны быть положительными"):
        load_cam_project(destination)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("part", "source_units", "meter"),
        ("machine", "type", "mill_turning"),
        ("stock", "kind", "sphere"),
        ("stock", "material_id", "unlisted_material"),
        ("stock", "wcs_mode", "unknown_origin"),
        ("tool", "tool_id", "missing_tool"),
    ],
)
def test_cam_project_rejects_unknown_machine_setup_values(
    tmp_path, section, field, value
):
    import json

    destination = tmp_path / "invalid-setup.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
    }
    data[section][field] = value
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("part", "source_units", []),
        ("machine", "type", {}),
        ("stock", "kind", []),
        ("stock", "material_id", {}),
        ("stock", "wcs_mode", []),
    ],
)
def test_cam_project_rejects_non_string_setup_identifiers(
    tmp_path, section, field, value
):
    import json

    destination = tmp_path / "invalid-setup-type.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
    }
    data[section][field] = value
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


@pytest.mark.parametrize(
    "record",
    [
        {"operation_type": [], "parameters": {}, "tool_id": "em10"},
        {"strategy": [], "tool_id": "em10"},
        {"operation_type": "facing", "parameters": [], "tool_id": "em10"},
        {"operation_type": "facing", "parameters": None, "tool_id": "em10"},
    ],
)
def test_operation_records_reject_malformed_schema_values(record):
    from zentrix_cam.cam_operations import normalize_operation_records

    with pytest.raises(ValueError):
        normalize_operation_records([record])


def test_make_operation_record_rejects_non_string_operation_type():
    from zentrix_cam.cam_operations import make_operation_record

    with pytest.raises(ValueError):
        make_operation_record([], {}, "em10")


def test_cam_project_rejects_non_string_turning_tool_reference(tmp_path):
    import json

    destination = tmp_path / "invalid-turning-tool-reference.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {"type": "lathe"},
        "stock": {"kind": "cylinder"},
        "tool": {"tool_id": "em10"},
        "operations": [{
            "operation_type": "turning_od",
            "tool_id": "turn_cnmg_right",
            "parameters": {"turning_tool_id": []},
        }],
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


@pytest.mark.parametrize(
    "nc_settings",
    [
        {"program_number": 10000},
        {"tool_number": 1000},
        {"length_offset_number": 1000},
        {"turning_offset_number": 100},
    ],
)
def test_cam_project_rejects_nc_settings_outside_supported_ranges(tmp_path, nc_settings):
    import json

    destination = tmp_path / "invalid-nc-settings.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
        "nc_settings": nc_settings,
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


def test_cam_project_rejects_duplicate_fixture_ids(tmp_path):
    import json

    destination = tmp_path / "duplicate-fixtures.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
        "fixtures": [
            {"fixture_id": "clamp-01", "name": "First", "bounds": [0, 1, 0, 1, 0, 1]},
            {"fixture_id": "clamp-01", "name": "Second", "bounds": [2, 3, 2, 3, 2, 3]},
        ],
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="Повторяется ID зажима"):
        load_cam_project(destination)


def test_cam_project_rejects_duplicate_mesh_obstacle_ids(tmp_path):
    import json

    destination = tmp_path / "duplicate-obstacles.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {},
        "stock": {},
        "tool": {},
        "operations": [],
        "mesh_obstacles": [
            {"obstacle_id": "vise-01", "name": "First", "path": "first.stl"},
            {"obstacle_id": "vise-01", "name": "Second", "path": "second.stl"},
        ],
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError, match="Повторяется ID 3D-препятствия"):
        load_cam_project(destination)


def test_operation_records_reject_non_string_names():
    from zentrix_cam.cam_operations import normalize_operation_records

    with pytest.raises(ValueError):
        normalize_operation_records([{
            "operation_type": "facing",
            "tool_id": "em10",
            "name": ["not", "a", "label"],
            "parameters": {},
        }])


def test_make_operation_record_rejects_non_string_name():
    from zentrix_cam.cam_operations import make_operation_record

    with pytest.raises(ValueError):
        make_operation_record("facing", {}, "em10", name=["not", "a", "label"])


@pytest.mark.parametrize(
    ("operation_type", "machine_type", "stock_kind", "tool_id", "parameters"),
    [
        ("pocket", "mill", "block", "em10", {"width_mm": []}),
        ("facing", "mill", "block", "em10", {"feed_rate_mm_min": "500"}),
        ("facing", "mill", "block", "em10", {"spindle_rpm": 1200.5}),
        ("drilling", "mill", "block", "drill8", {"drill_columns": 2.5}),
        ("pocket", "mill", "block", "em10", {"stepover_percent": 90}),
        ("contour", "mill", "block", "em10", {"contour_mode": "outside"}),
        ("turning_facing", "lathe", "cylinder", "turn_cnmg_right", {"turning_face": "side"}),
        ("turning_od", "lathe", "cylinder", "turn_cnmg_right", {"radial_depth_per_pass_mm": 1001}),
        ("turning_id", "lathe", "cylinder", "turn_ccmt_boring_right", {"safe_clearance_mm": 0}),
    ],
)
def test_cam_project_rejects_operation_parameters_that_cannot_be_restored(
    tmp_path, operation_type, machine_type, stock_kind, tool_id, parameters
):
    import json

    destination = tmp_path / "invalid-operation-parameters.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {"type": machine_type},
        "stock": {"kind": stock_kind},
        "tool": {"tool_id": "em10"},
        "operations": [{
            "id": "operation-01",
            "name": "Invalid restore parameter",
            "operation_type": operation_type,
            "tool_id": tool_id,
            "parameters": parameters,
        }],
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


def test_make_operation_record_rejects_parameters_outside_gui_ranges():
    from zentrix_cam.cam_operations import make_operation_record

    with pytest.raises(ValueError):
        make_operation_record("pocket", {"stepover_percent": 90}, "em10")


@pytest.mark.parametrize("name", ["", " ", chr(9)])
def test_make_operation_record_rejects_blank_name(name):
    from zentrix_cam.cam_operations import make_operation_record

    with pytest.raises(ValueError):
        make_operation_record("facing", {}, "em10", name=name)


@pytest.mark.parametrize(
    ("machine_type", "stock_kind", "operation_type", "tool_id"),
    [
        ("mill", "block", "turning_od", "turn_cnmg_right"),
        ("lathe", "cylinder", "facing", "em10"),
        ("mill_turn", "block", "facing", "em10"),
        ("mill", "cylinder", "facing", "em10"),
        ("lathe", "block", "turning_od", "turn_cnmg_right"),
    ],
)
def test_cam_project_rejects_machine_operation_or_stock_mismatch(
    tmp_path, machine_type, stock_kind, operation_type, tool_id
):
    import json

    destination = tmp_path / "incompatible-machine-operation.zcam"
    data = {
        "schema_version": 1,
        "part": {},
        "machine": {"type": machine_type},
        "stock": {"kind": stock_kind},
        "tool": {"tool_id": "em10"},
        "operations": [{
            "id": "operation-01",
            "name": "Incompatible operation",
            "operation_type": operation_type,
            "tool_id": tool_id,
            "parameters": {},
        }],
    }
    destination.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ValueError):
        load_cam_project(destination)


@pytest.mark.parametrize("operation_id", [True, 17, [], ["bad-id"], "", " "])
def test_make_operation_record_rejects_invalid_operation_id(operation_id):
    from zentrix_cam.cam_operations import make_operation_record

    with pytest.raises(ValueError):
        make_operation_record("facing", {}, "em10", operation_id=operation_id)


@pytest.mark.parametrize("operation_id", ["", " "])
def test_normalize_operation_records_rejects_blank_existing_id(operation_id):
    from zentrix_cam.cam_operations import normalize_operation_records

    with pytest.raises(ValueError):
        normalize_operation_records([{
            "id": operation_id,
            "name": "Invalid ID",
            "operation_type": "facing",
            "tool_id": "em10",
            "parameters": {},
        }])


def test_cam_project_does_not_copy_dependencies_before_json_validation(tmp_path):
    import json

    project_dir = tmp_path / "atomic-save"
    project_dir.mkdir()
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    model = external_dir / "part.step"
    model.write_bytes(b"STEP geometry fixture")

    destination = project_dir / "project.zcam"
    destination.write_text('{"existing":"project"}', encoding="utf-8")

    data = {
        "part": {"path": str(model), "source_units": "mm"},
        "machine": {"type": "mill"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "unexpected_metadata": object(),
    }

    with pytest.raises(ValueError, match="не могут быть сохранены|JSON|serial"):
        save_cam_project(destination, data)

    assert destination.read_text(encoding="utf-8") == '{"existing":"project"}'
    assert not (project_dir / "project_assets").exists()


def test_cam_project_does_not_copy_partial_assets_when_later_dependency_fails(tmp_path, monkeypatch):
    from pathlib import Path
    import zentrix_cam.cam_project as project_module

    project_dir = tmp_path / "partial-copy"
    project_dir.mkdir()
    external_dir = tmp_path / "external"
    external_dir.mkdir()
    model = external_dir / "part.step"
    obstacle = external_dir / "clamp.stl"
    model.write_bytes(b"STEP geometry fixture")
    obstacle.write_bytes(b"STL obstacle fixture")

    destination = project_dir / "project.zcam"
    original_copy = project_module.shutil.copy2
    calls = []

    def fail_second_copy(source, target):
        calls.append(Path(source))
        if len(calls) == 2:
            raise OSError("simulated dependency copy failure")
        return original_copy(source, target)

    monkeypatch.setattr(project_module.shutil, "copy2", fail_second_copy)
    data = {
        "part": {"path": str(model), "source_units": "mm"},
        "machine": {"type": "mill"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": "em10"},
        "operations": [],
        "mesh_obstacles": [{
            "obstacle_id": "clamp-01",
            "name": "Clamp",
            "path": str(obstacle),
            "scale_to_mm": 1.0,
        }],
    }

    with pytest.raises(OSError, match="simulated dependency copy failure"):
        save_cam_project(destination, data)

    assert not destination.exists()
    assets_dir = project_dir / "project_assets"
    assert not assets_dir.exists() or not list(assets_dir.iterdir())



def test_cam_project_round_trips_imported_milling_and_turning_tool_libraries(tmp_path):
    from dataclasses import replace
    from zentrix_cam.cam_library import ToolDefinition, tool_to_record
    from zentrix_cam.cam_operations import make_operation_record
    from zentrix_cam.turning_tools import (
        TURNING_TOOL_LIBRARY,
        turning_tool_to_record,
    )

    milling = ToolDefinition(
        "custom_project_mill",
        "Project custom end mill",
        "end_mill",
        8.0,
        4,
        12000,
        2400.0,
        30.0,
        "BT40 ER25",
        "Portable library persistence test",
        True,
    )
    turning = replace(
        TURNING_TOOL_LIBRARY["turn_parting_2mm"],
        tool_id="turn_custom_project_parting",
        name="Project custom PARTING",
    )
    milling_operation = make_operation_record(
        "facing",
        {"total_depth_mm": 1.0, "feed_rate_mm_min": 400.0},
        milling.tool_id,
        "Custom milling operation",
        "custom-milling-history",
    )
    turning_operation = make_operation_record(
        "turning_parting",
        {
            "parting_start_from_front_mm": 4.0,
            "parting_width_mm": 2.0,
            "radial_depth_per_pass_mm": 0.5,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_parting",
            "turning_tool_id": turning.tool_id,
        },
        turning.tool_id,
        "Custom parting operation",
        "custom-turning-history",
    )
    destination = tmp_path / "custom-tools.zcam"
    save_cam_project(destination, {
        "part": {"path": "", "source_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC"},
        "stock": {"kind": "block", "allowance_mm": 2.0},
        "tool": {"tool_id": milling.tool_id},
        "custom_tools": [tool_to_record(milling)],
        "turning_tools": [turning_tool_to_record(turning)],
        "turning_tool_id": turning.tool_id,
        "operations": [milling_operation],
        "operation_histories": {
            "mill": [milling_operation],
            "lathe": [turning_operation],
        },
    })

    loaded = load_cam_project(destination)

    assert loaded["tool"]["tool_id"] == milling.tool_id
    assert loaded["turning_tool_id"] == turning.tool_id
    assert loaded["custom_tools"][0]["tool_id"] == milling.tool_id
    assert loaded["turning_tools"][0]["tool_id"] == turning.tool_id
    assert loaded["operations"][0]["tool_id"] == milling.tool_id
    assert loaded["operation_histories"]["lathe"][0]["tool_id"] == turning.tool_id
