from dataclasses import replace
import json

import pytest

from zentrix_cam.cam_library import TOOL_LIBRARY, ToolDefinition
from zentrix_cam.turning_tools import (
    TURNING_TOOL_LIBRARY,
    TurningToolDefinition,
)
from zentrix_cam.tool_library_io import (
    TOOL_LIBRARY_FORMAT,
    TOOL_LIBRARY_SCHEMA_VERSION,
    create_tool_library_document,
    read_tool_library,
    validate_tool_library_document,
    write_tool_library,
)


def sample_milling_tool(tool_id="custom_portable_mill", name="Portable end mill"):
    return ToolDefinition(
        tool_id=tool_id,
        name=name,
        kind="end_mill",
        diameter_mm=8.0,
        flute_count=4,
        max_rpm=12000,
        max_feed_mm_min=2400.0,
        stickout_mm=30.0,
        holder="BT40 ER25",
        description="User-defined portable milling tool",
        center_cutting=True,
    )


def sample_turning_tool(tool_id="turn_custom_portable", name="Portable PARTING 2 mm"):
    return replace(
        TURNING_TOOL_LIBRARY["turn_parting_2mm"],
        tool_id=tool_id,
        name=name,
        holder_model="User-defined cut-off holder",
    )


def document(milling=None, turning=None):
    return {
        "format": TOOL_LIBRARY_FORMAT,
        "schema_version": TOOL_LIBRARY_SCHEMA_VERSION,
        "milling_tools": milling or [],
        "turning_tools": turning or [],
    }


def test_tool_library_document_exports_only_custom_records_and_restores_both_kinds():
    mill = sample_milling_tool()
    lathe = sample_turning_tool()

    exported = create_tool_library_document([mill], [lathe])

    assert exported["format"] == "zentrix-cam-tool-library"
    assert exported["schema_version"] == 1
    assert [record["tool_id"] for record in exported["milling_tools"]] == [mill.tool_id]
    assert [record["tool_id"] for record in exported["turning_tools"]] == [lathe.tool_id]
    assert all(record["tool_id"] not in TOOL_LIBRARY for record in exported["milling_tools"])
    assert all(record["tool_id"] not in TURNING_TOOL_LIBRARY for record in exported["turning_tools"])

    restored_milling, restored_turning = validate_tool_library_document(exported)
    assert restored_milling == {mill.tool_id: mill}
    assert restored_turning == {lathe.tool_id: lathe}


def test_tool_library_file_round_trip_is_utf8_and_deterministic(tmp_path):
    mill = sample_milling_tool()
    lathe = sample_turning_tool()
    destination = tmp_path / "shop-tools.ztlib"

    written = write_tool_library(destination, [mill], [lathe])
    raw = destination.read_text(encoding="utf-8")
    restored_milling, restored_turning = read_tool_library(destination)

    assert written == destination
    assert "Portable end mill" in raw
    assert restored_milling == {mill.tool_id: mill}
    assert restored_turning == {lathe.tool_id: lathe}
    assert raw.endswith("\n")


def test_tool_library_import_rejects_existing_ids_without_returning_partial_additions():
    incoming = document(
        [{
            "tool_id": "custom_duplicate",
            "name": "Incoming mill",
            "kind": "end_mill",
            "diameter_mm": 8.0,
            "flute_count": 4,
            "max_rpm": 12000,
            "max_feed_mm_min": 2400.0,
            "stickout_mm": 30.0,
            "holder": "BT40 ER25",
            "description": "Portable tool",
            "center_cutting": True,
        }],
        [],
    )
    existing = {"custom_duplicate": sample_milling_tool("custom_duplicate", "Existing mill")}

    with pytest.raises(ValueError, match="ID фрезерных инструментов уже существуют"):
        validate_tool_library_document(
            incoming,
            existing_milling_tools=existing,
            existing_turning_tools=TURNING_TOOL_LIBRARY,
        )

    assert existing["custom_duplicate"].name == "Existing mill"


def test_tool_library_import_rejects_case_insensitive_name_conflicts_with_existing_and_builtin():
    incoming = document(
        [{
            "tool_id": "custom_duplicate_name",
            "name": TOOL_LIBRARY["em10"].name.upper(),
            "kind": "end_mill",
            "diameter_mm": 8.0,
            "flute_count": 4,
            "max_rpm": 12000,
            "max_feed_mm_min": 2400.0,
            "stickout_mm": 30.0,
            "holder": "BT40 ER25",
            "description": "Portable tool",
            "center_cutting": True,
        }],
        [],
    )
    with pytest.raises(ValueError, match="уже существует"):
        validate_tool_library_document(incoming)


def test_tool_library_import_rejects_duplicate_names_inside_one_file():
    first = sample_milling_tool("custom_one", "Same name")
    second = sample_milling_tool("custom_two", "same NAME")
    with pytest.raises(ValueError, match="уже существует"):
        validate_tool_library_document(
            document([{
                **first.__dict__,
                "tool_id": first.tool_id,
            }, {
                **second.__dict__,
                "tool_id": second.tool_id,
            }], [])
        )


def test_tool_library_import_rejects_turning_id_conflicts_and_name_conflicts():
    turning = sample_turning_tool("turn_custom_duplicate", "Imported PARTING")
    record = {
        "tool_id": turning.tool_id,
        "name": turning.name,
        "insert_code": turning.insert_code,
        "insert_shape": turning.insert_shape,
        "hand": turning.hand,
        "nose_radius_mm": turning.nose_radius_mm,
        "inscribed_circle_mm": turning.inscribed_circle_mm,
        "insert_thickness_mm": turning.insert_thickness_mm,
        "clearance_angle_deg": turning.clearance_angle_deg,
        "holder_width_mm": turning.holder_width_mm,
        "holder_height_mm": turning.holder_height_mm,
        "holder_length_mm": turning.holder_length_mm,
        "orientation_code": turning.orientation_code,
        "max_rpm": turning.max_rpm,
        "max_feed_mm_min": turning.max_feed_mm_min,
        "holder_model": turning.holder_model,
        "cutting_width_mm": turning.cutting_width_mm,
        "thread_pitch_mm": turning.thread_pitch_mm,
    }
    with pytest.raises(ValueError, match="ID токарных инструментов уже существуют"):
        validate_tool_library_document(
            document([], [record]),
            existing_milling_tools=TOOL_LIBRARY,
            existing_turning_tools={**TURNING_TOOL_LIBRARY, turning.tool_id: turning},
        )

    renamed = {**record, "tool_id": "turn_custom_name_conflict",
               "name": TURNING_TOOL_LIBRARY["turn_parting_2mm"].name.upper()}
    with pytest.raises(ValueError, match="уже используется"):
        validate_tool_library_document(document([], [renamed]))


@pytest.mark.parametrize(
    ("bad_document", "message"),
    [
        ([], "JSON-объект"),
        ({"format": "other", "schema_version": 1, "milling_tools": [], "turning_tools": []}, "(?i)формат"),
        ({"format": TOOL_LIBRARY_FORMAT, "schema_version": 2, "milling_tools": [], "turning_tools": []}, "Версия"),
        ({**document(), "schema_version": True}, "Версия"),
        ({**document(), "extra": []}, "неизвестные разделы"),
        ({key: value for key, value in document().items() if key != "turning_tools"}, "отсутствуют разделы"),
        ({**document(), "milling_tools": {}}, "должны быть списками"),
        ({**document(), "turning_tools": "not a list"}, "должны быть списками"),
        ({**document(), "milling_tools": [{"tool_id": "custom_bad"}]}, "отсутствуют"),
        ({**document(), "milling_tools": [{"tool_id": "custom_bad", "extra": 1}]}, "неизвестные поля"),
    ],
)
def test_tool_library_document_rejects_invalid_envelopes_and_records(bad_document, message):
    with pytest.raises(ValueError, match=message):
        validate_tool_library_document(bad_document)


def test_tool_library_reader_rejects_invalid_json_and_non_finite_numbers(tmp_path):
    invalid_json = tmp_path / "broken.ztlib"
    invalid_json.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="повреждён"):
        read_tool_library(invalid_json)

    non_finite = tmp_path / "non-finite.ztlib"
    non_finite.write_text(
        '{"format":"zentrix-cam-tool-library","schema_version":1,'
        '"milling_tools":[],"turning_tools":[],"x":NaN}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="повреждён|неизвестные разделы"):
        read_tool_library(non_finite)


def test_tool_library_reader_rejects_oversized_and_empty_files(tmp_path):
    oversized = tmp_path / "oversized.ztlib"
    oversized.write_bytes(b" " * (5 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="от 1 байта до 5 МБ"):
        read_tool_library(oversized)

    empty = tmp_path / "empty.ztlib"
    empty.write_bytes(b"")
    with pytest.raises(ValueError, match="от 1 байта до 5 МБ"):
        read_tool_library(empty)


def test_tool_library_export_validates_before_replacing_existing_file(tmp_path):
    destination = tmp_path / "existing.ztlib"
    destination.write_text("keep original", encoding="utf-8")

    invalid_tool = replace(sample_milling_tool(), diameter_mm=0.0)
    with pytest.raises(ValueError):
        write_tool_library(destination, [invalid_tool], [])

    assert destination.read_text(encoding="utf-8") == "keep original"
