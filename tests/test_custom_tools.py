import pytest

from zentrix_cam.cam_library import (
    TOOL_LIBRARY,
    ToolDefinition,
    normalize_custom_tools,
    tool_from_record,
    tool_to_record,
    validate_custom_tool_name,
)


def sample_tool():
    return ToolDefinition(
        "custom_test", "Фреза Ø8", "end_mill", 8.0, 4, 12000,
        2500.0, 28.0, "BT40 ER25", "Тестовый инструмент", True,
    )


def test_custom_tool_round_trip_preserves_geometry_and_limits():
    original = sample_tool()
    restored = tool_from_record(tool_to_record(original))
    assert restored == original
    assert normalize_custom_tools([tool_to_record(original)]) == {
        "custom_test": original
    }


def test_custom_tool_rejects_builtin_id_and_duplicate_ids():
    record = tool_to_record(sample_tool())
    record["tool_id"] = next(iter(TOOL_LIBRARY))
    with pytest.raises(ValueError, match="custom_"):
        tool_from_record(record)
    record = tool_to_record(sample_tool())
    with pytest.raises(ValueError, match="Повторяется"):
        normalize_custom_tools([record, record])


def test_custom_tool_rejects_invalid_geometry_and_kind():
    record = tool_to_record(sample_tool())
    record["diameter_mm"] = 0
    with pytest.raises(ValueError):
        tool_from_record(record)
    record = tool_to_record(sample_tool())
    record["kind"] = "unknown"
    with pytest.raises(ValueError, match="Неизвестный тип"):
        tool_from_record(record)


def test_custom_tool_name_is_unique_case_insensitively():
    tool = sample_tool()
    existing = {"em10": TOOL_LIBRARY["em10"]}
    with pytest.raises(ValueError, match="уже существует"):
        validate_custom_tool_name(
            ToolDefinition(
                tool.tool_id, TOOL_LIBRARY["em10"].name.upper(), tool.kind,
                tool.diameter_mm, tool.flute_count, tool.max_rpm,
                tool.max_feed_mm_min, tool.stickout_mm, tool.holder,
                tool.description, tool.center_cutting,
            ),
            existing,
        )


def test_custom_tool_name_validation_allows_renaming_same_tool():
    tool = sample_tool()
    existing = {tool.tool_id: tool}
    renamed = ToolDefinition(
        tool.tool_id, "Фреза Ø10", tool.kind, tool.diameter_mm,
        tool.flute_count, tool.max_rpm, tool.max_feed_mm_min,
        tool.stickout_mm, tool.holder, tool.description, tool.center_cutting,
    )
    assert validate_custom_tool_name(
        renamed, existing, exclude_tool_id=tool.tool_id
    ) == renamed


def test_custom_tool_name_rejects_blank_names():
    tool = sample_tool()
    blank = ToolDefinition(
        tool.tool_id, "   ", tool.kind, tool.diameter_mm, tool.flute_count,
        tool.max_rpm, tool.max_feed_mm_min, tool.stickout_mm, tool.holder,
        tool.description, tool.center_cutting,
    )
    with pytest.raises(ValueError, match="название"):
        validate_custom_tool_name(blank, {})


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("diameter_mm", True, "числовыми значениями"),
        ("diameter_mm", 10**400, "конечными числами"),
        ("max_feed_mm_min", 10**400, "конечными числами"),
        ("max_rpm", True, "целым числом"),
        ("max_rpm", 12000.5, "целым числом"),
        ("flute_count", True, "целым числом"),
    ],
)
def test_tool_validation_rejects_boolean_fractional_and_overflow_values(field, value, message):
    from dataclasses import replace

    with pytest.raises(ValueError, match=message):
        replace(sample_tool(), **{field: value}).validate()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("diameter_mm", True),
        ("max_feed_mm_min", "2500"),
        ("stickout_mm", True),
        ("flute_count", 4.8),
        ("max_rpm", 12000.9),
    ],
)
def test_custom_tool_record_rejects_coerced_numeric_values(field, value):
    record = tool_to_record(sample_tool())
    record[field] = value
    with pytest.raises(ValueError):
        tool_from_record(record)
