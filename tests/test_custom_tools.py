import pytest

from zentrix_cam.cam_library import (
    TOOL_LIBRARY,
    ToolDefinition,
    normalize_custom_tools,
    tool_from_record,
    tool_to_record,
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
