import json
from pathlib import Path

import pytest

from zentrix_cam.cam_project import (
    PROJECT_SCHEMA_VERSION,
    load_cam_project,
    migrate_project_data,
    save_cam_project,
)
from zentrix_cam.machine_configuration import (
    AxisDefinition,
    MachineConfiguration,
    SpindleDefinition,
    TurretDefinition,
)


def legacy_v1_project():
    return {
        "schema_version": 1,
        "part": {"path": "", "source_units": "mm", "internal_units": "mm"},
        "machine": {"type": "mill", "controller": "FANUC", "post_profile_id": None},
        "stock": {
            "kind": "block",
            "allowance_mm": 2.0,
            "material_id": "steel",
            "calculated": False,
            "wcs_mode": "bottom_center",
        },
        "tool": {"tool_id": "em10", "spindle_rpm": 1200, "feed_rate_mm_min": 300.0},
        "operations": [],
        "custom_tools": [],
        "turning_tools": [],
        "turning_tool_id": "turn_cnmg_right",
        "operation_histories": {"mill": [], "lathe": []},
        "fixtures": [],
        "mesh_obstacles": [],
        "postprocessor": None,
        "legacy_custom_metadata": {"kept": True, "note": "do not discard"},
    }


def configured_machine_record():
    configuration = MachineConfiguration(
        machine_id="doosan-puma-example",
        manufacturer="DN Solutions",
        family="Puma",
        model="",
        controller_family="",
        axes=(
            AxisDefinition(
                axis_id="x-main",
                axis_letter="X",
                kind="linear",
                direction_vector=(1.0, 0.0, 0.0),
                minimum=-250.0,
                maximum=250.0,
                installed=True,
                enabled=True,
            ),
        ),
        spindles=(
            SpindleDefinition(spindle_id="main", role="main", present=None),
        ),
        turrets=(
            TurretDefinition(turret_id="upper", present=None),
        ),
    )
    return configuration.to_record()


def mill_turn_project():
    project = legacy_v1_project()
    project["machine"] = {
        "type": "mill_turn",
        "controller": "FANUC 31i",
        "post_profile_id": "doosan_mill_turn_fanuc",
    }
    project["stock"]["kind"] = "cylinder"
    project.pop("schema_version", None)
    project["machine_configuration"] = configured_machine_record()
    return project


def test_v1_migration_adds_machine_configuration_without_inventing_kinematics():
    legacy = legacy_v1_project()
    migrated = migrate_project_data(legacy)

    assert migrated["schema_version"] == 2
    assert migrated["machine_configuration"] is None
    assert migrated["legacy_custom_metadata"] == legacy["legacy_custom_metadata"]
    assert legacy["schema_version"] == 1
    assert "machine_configuration" not in legacy


def test_v2_migration_is_idempotent_and_non_destructive():
    document = mill_turn_project()
    document["schema_version"] = 2
    migrated = migrate_project_data(document)

    assert migrated == document
    assert migrated is not document


def test_unknown_schema_versions_are_rejected():
    for version in (0, 3, True, "1"):
        with pytest.raises(ValueError, match="Версия CAM-проекта"):
            migrate_project_data({"schema_version": version})


def test_load_project_migrates_v1_file_and_preserves_existing_fields(tmp_path):
    source = tmp_path / "legacy-v1.zcam"
    legacy = legacy_v1_project()
    source.write_text(json.dumps(legacy), encoding="utf-8")

    loaded = load_cam_project(source)

    assert loaded["schema_version"] == PROJECT_SCHEMA_VERSION == 2
    assert loaded["machine_configuration"] is None
    assert loaded["legacy_custom_metadata"] == legacy["legacy_custom_metadata"]
    assert loaded["operations"] == []
    assert loaded["machine"] == legacy["machine"]


def test_save_and_load_v2_persists_machine_configuration(tmp_path):
    project_path = save_cam_project(tmp_path / "mill-turn.zcam", mill_turn_project())
    loaded = load_cam_project(project_path)

    assert loaded["schema_version"] == 2
    restored = MachineConfiguration.from_record(loaded["machine_configuration"])
    expected = MachineConfiguration.from_record(configured_machine_record())
    assert restored == expected
    assert loaded["machine"]["post_profile_id"] == "doosan_mill_turn_fanuc"


def test_save_rejects_machine_configuration_attached_to_non_mill_turn_project(tmp_path):
    project = legacy_v1_project()
    project["machine_configuration"] = configured_machine_record()

    with pytest.raises(ValueError, match="только для режима mill_turn"):
        save_cam_project(tmp_path / "wrong-mode.zcam", project)


def test_save_defaults_machine_configuration_for_existing_snapshots(tmp_path):
    project = legacy_v1_project()
    project.pop("schema_version")
    saved = save_cam_project(tmp_path / "ordinary.zcam", project)
    loaded = load_cam_project(saved)

    assert loaded["schema_version"] == 2
    assert loaded["machine_configuration"] is None


def test_save_and_load_iam_asset_preserves_extension_and_portable_copy(tmp_path):
    source_dir = tmp_path / "external"
    source_dir.mkdir()
    assembly_path = source_dir / "gearbox.iam"
    assembly_payload = b"Inventor assembly fixture"
    assembly_path.write_bytes(assembly_payload)

    project_data = legacy_v1_project()
    project_data["part"]["path"] = str(assembly_path)
    project_path = tmp_path / "projects" / "gearbox.zcam"

    saved = save_cam_project(project_path, project_data)
    loaded = load_cam_project(saved)

    stored_path = Path(loaded["part"]["path"])
    assert stored_path.suffix.lower() == ".iam"
    assert stored_path.is_file()
    assert stored_path.read_bytes() == assembly_payload
    assert stored_path.resolve() != assembly_path.resolve()
    assert stored_path.parent.name == "gearbox_assets"
