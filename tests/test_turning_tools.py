import pytest

from zentrix_cam.turning_tools import (
    INSERT_SHAPES,
    TURNING_TOOL_LIBRARY,
    TurningToolDefinition,
    turning_tool_from_record,
    turning_tool_to_record,
    validate_turning_tool_limits,
    validate_grooving_tool,
    validate_threading_tool,
    validate_parting_tool,
)


def test_builtin_turning_tools_are_valid_and_have_conservative_envelopes():
    for tool in TURNING_TOOL_LIBRARY.values():
        tool.validate()
        assert tool.conservative_envelope_radius_mm > tool.holder_length_mm
        assert tool.geometry_warnings


def test_turning_tool_round_trip_preserves_geometry_and_orientation():
    original = TURNING_TOOL_LIBRARY["turn_cnmg_right"]
    restored = turning_tool_from_record(turning_tool_to_record(original))
    assert restored == original
    assert restored.nose_radius_mm == pytest.approx(0.8)
    assert restored.orientation_code == 3
    assert restored.hand == "right"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("nose_radius_mm", 0.0, "Радиус вершины"),
        ("nose_radius_mm", 7.0, "половину вписанной окружности"),
        ("insert_shape", "UNKNOWN", "Неизвестная форма"),
        ("hand", "up", "Направление резца"),
        ("clearance_angle_deg", 50.0, "Угол задней поверхности"),
        ("holder_length_mm", -1.0, "Габариты державки"),
        ("orientation_code", 10, "Код ориентации"),
        ("max_rpm", 0, "Максимальные обороты"),
        ("max_feed_mm_min", 0.0, "Максимальная подача"),
    ],
)
def test_turning_tool_rejects_invalid_geometry_and_limits(field, value, message):
    from dataclasses import replace

    tool = replace(TURNING_TOOL_LIBRARY["turn_cnmg_right"], **{field: value})
    with pytest.raises(ValueError, match=message):
        tool.validate()


def test_turning_tool_record_requires_core_fields():
    with pytest.raises(ValueError, match="отсутствуют поля"):
        turning_tool_from_record({"tool_id": "x"})


def test_turning_tool_rejects_non_object_record():
    with pytest.raises(ValueError, match="должна быть объектом"):
        turning_tool_from_record([])


def test_turning_tool_catalog_has_supported_insert_shapes():
    assert "CNMG" in INSERT_SHAPES
    assert "VNMG" in INSERT_SHAPES
    assert len(TURNING_TOOL_LIBRARY) >= 3
    boring = TURNING_TOOL_LIBRARY["turn_ccmt_boring_right"]
    boring.validate()
    assert boring.holder_width_mm < 14.0
    assert boring.holder_height_mm < 14.0


@pytest.mark.parametrize("field,value", [("orientation_code", 3.5), ("max_rpm", 2500.5), ("max_rpm", True)])
def test_turning_tool_record_rejects_non_integer_limits(field, value):
    record = turning_tool_to_record(TURNING_TOOL_LIBRARY["turn_cnmg_right"])
    record[field] = value
    with pytest.raises(ValueError):
        turning_tool_from_record(record)


def test_turning_tool_limits_reject_feed_and_rpm_above_selected_tool():
    tool = TURNING_TOOL_LIBRARY["turn_cnmg_right"]
    with pytest.raises(ValueError, match="ограничение выбранного резца"):
        validate_turning_tool_limits(tool, spindle_rpm=tool.max_rpm + 1, feed_rate_mm_min=100.0)
    with pytest.raises(ValueError, match="ограничение выбранного резца"):
        validate_turning_tool_limits(tool, spindle_rpm=1000, feed_rate_mm_min=tool.max_feed_mm_min + 1.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("nose_radius_mm", 10**400),
        ("max_feed_mm_min", 10**400),
    ],
)
def test_turning_tool_rejects_numeric_overflow(field, value):
    from dataclasses import replace

    tool = replace(TURNING_TOOL_LIBRARY["turn_cnmg_right"], **{field: value})
    with pytest.raises(ValueError, match="конечными числами"):
        tool.validate()



def test_legacy_turning_tool_records_default_to_no_grooving_width():
    record = turning_tool_to_record(TURNING_TOOL_LIBRARY["turn_cnmg_right"])
    record.pop("cutting_width_mm")
    restored = turning_tool_from_record(record)
    assert restored.cutting_width_mm == 0.0


def test_grooving_tool_requires_explicit_shape_and_matching_cutting_width():
    from dataclasses import replace

    tool = replace(
        TURNING_TOOL_LIBRARY["turn_cnmg_right"],
        tool_id="custom_groove",
        insert_shape="GROOVING",
        cutting_width_mm=3.0,
    )
    tool.validate()
    validate_grooving_tool(tool, groove_width_mm=3.0)
    validate_grooving_tool(tool, groove_width_mm=3.001)

    with pytest.raises(ValueError, match="GROOVING"):
        validate_grooving_tool(
            TURNING_TOOL_LIBRARY["turn_cnmg_right"],
            groove_width_mm=3.0,
        )
    with pytest.raises(ValueError, match="не совпадает"):
        validate_grooving_tool(tool, groove_width_mm=4.0)


@pytest.mark.parametrize("width", [0.0, -1.0, float("nan"), float("inf")])
def test_grooving_tool_rejects_invalid_cutting_width(width):
    from dataclasses import replace

    tool = replace(
        TURNING_TOOL_LIBRARY["turn_cnmg_right"],
        insert_shape="GROOVING",
        cutting_width_mm=width,
    )
    with pytest.raises(ValueError):
        tool.validate()

def test_turning_tool_limit_validation_rejects_feed_overflow():
    tool = TURNING_TOOL_LIBRARY["turn_cnmg_right"]
    with pytest.raises(ValueError, match="Подача токарного инструмента"):
        validate_turning_tool_limits(tool, spindle_rpm=1000, feed_rate_mm_min=10**400)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("nose_radius_mm", True),
        ("insert_thickness_mm", True),
        ("clearance_angle_deg", False),
        ("holder_width_mm", True),
        ("holder_height_mm", True),
        ("holder_length_mm", True),
        ("max_feed_mm_min", "3000"),
        ("thread_pitch_mm", True),
    ],
)
def test_turning_tool_record_rejects_coerced_numeric_values(field, value):
    record = turning_tool_to_record(TURNING_TOOL_LIBRARY["turn_cnmg_right"])
    record[field] = value
    with pytest.raises(ValueError):
        turning_tool_from_record(record)


def test_builtin_external_threading_insert_is_available_and_type_checked():
    tool = TURNING_TOOL_LIBRARY["turn_thread_16er_1p5"]
    tool.validate()
    validate_threading_tool(tool, thread_pitch_mm=1.5)
    assert tool.insert_shape == "THREADING"
    assert tool.thread_pitch_mm == pytest.approx(1.5)
    with pytest.raises(ValueError, match="не совпадает"):
        validate_threading_tool(tool, thread_pitch_mm=2.0)
    assert INSERT_SHAPES["THREADING"]
    with pytest.raises(ValueError, match="THREADING"):
        validate_threading_tool(TURNING_TOOL_LIBRARY["turn_cnmg_right"])
    from dataclasses import replace
    legacy_thread_tool = replace(tool, thread_pitch_mm=0.0)
    legacy_record = turning_tool_to_record(legacy_thread_tool)
    legacy_record.pop("thread_pitch_mm")
    restored_legacy = turning_tool_from_record(legacy_record)
    with pytest.raises(ValueError, match="номинальный шаг"):
        validate_threading_tool(restored_legacy, thread_pitch_mm=1.5)


def test_builtin_parting_insert_is_available_and_width_checked():
    tool = TURNING_TOOL_LIBRARY["turn_parting_2mm"]
    tool.validate()
    validate_parting_tool(tool, parting_width_mm=2.0)
    assert tool.insert_shape == "PARTING"
    assert tool.cutting_width_mm == pytest.approx(2.0)
    assert INSERT_SHAPES["PARTING"]
    with pytest.raises(ValueError, match="не совпадает"):
        validate_parting_tool(tool, parting_width_mm=2.1)
    with pytest.raises(ValueError, match="PARTING"):
        validate_parting_tool(TURNING_TOOL_LIBRARY["turn_cnmg_right"])


def test_parting_tool_record_round_trip_preserves_cutting_width():
    tool = TURNING_TOOL_LIBRARY["turn_parting_2mm"]
    restored = turning_tool_from_record(turning_tool_to_record(tool))
    assert restored == tool
    assert restored.cutting_width_mm == pytest.approx(2.0)
