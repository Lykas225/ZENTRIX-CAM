import pytest

from zentrix_cam.cam_operations import (
    duplicate_operation_record,
    is_tapered_od_operation_record,
    is_tapered_id_operation_record,
    make_operation_record,
    move_operation_record,
)


def make_records():
    return [
        make_operation_record("facing", {"depth": 1.0}, "em10", "Торцевание", "op-1"),
        make_operation_record("pocket", {"depth": 2.0}, "em6", "Карман", "op-2"),
        make_operation_record("slot", {"depth": 3.0}, "em8", "Паз", "op-3"),
    ]


def test_tapered_od_record_classifier_preserves_legacy_and_fails_closed():
    legacy = make_operation_record(
        "turning_od",
        {"target_diameter_mm": 25.0},
        "turn_cnmg_right",
    )
    tapered = make_operation_record(
        "turning_od",
        {"target_diameter_mm": 25.0, "target_diameter_rear_mm": 24.5},
        "turn_cnmg_right",
    )
    assert is_tapered_od_operation_record(legacy) is False
    assert is_tapered_od_operation_record(tapered) is True
    assert is_tapered_od_operation_record(
        {"operation_type": "turning_od", "parameters": {}}
    ) is True
    assert is_tapered_od_operation_record(
        {"operation_type": "turning_id", "parameters": {}}
    ) is False




def test_move_operation_record_reorders_without_mutating_source():
    records = make_records()
    moved = move_operation_record(records, "op-3", -1)
    assert [item["id"] for item in moved] == ["op-1", "op-3", "op-2"]
    assert [item["id"] for item in records] == ["op-1", "op-2", "op-3"]


def test_move_operation_record_keeps_boundaries_and_rejects_invalid_requests():
    records = make_records()
    assert move_operation_record(records, "op-1", -1) == records
    assert move_operation_record(records, "op-3", 1) == records
    with pytest.raises(ValueError, match="(?i)смещение"):
        move_operation_record(records, "op-1", 2)
    with pytest.raises(ValueError, match="не найдена"):
        move_operation_record(records, "missing", 1)


def test_duplicate_operation_record_copies_parameters_with_new_identity():
    original = make_records()[1]
    duplicate = duplicate_operation_record(original)
    assert duplicate["id"] != original["id"]
    assert duplicate["name"] == "Копия — Карман"
    assert duplicate["operation_type"] == original["operation_type"]
    assert duplicate["tool_id"] == original["tool_id"]
    assert duplicate["parameters"] == original["parameters"]
    duplicate["parameters"]["depth"] = 99
    assert original["parameters"]["depth"] == 2.0


def test_turning_od_operation_record_is_serializable_and_duplicateable():
    from zentrix_cam.cam_operations import normalize_operation_records

    original = make_operation_record(
        "turning_od",
        {
            "target_diameter_mm": 24.5,
            "target_diameter_rear_mm": 26.0,
            "radial_depth_per_pass_mm": 0.4,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
        },
        "turning_preview_insert",
        "OD черновая",
        "turn-1",
    )
    assert original["strategy"] == "od_roughing"
    restored = normalize_operation_records([original])
    assert restored[0]["tool_id"] == "turn_cnmg_right"
    assert restored[0]["parameters"]["turning_tool_id"] == "turn_cnmg_right"
    duplicate = duplicate_operation_record(restored[0])
    assert duplicate["id"] != original["id"]
    assert duplicate["operation_type"] == "turning_od"
    assert duplicate["tool_id"] == "turn_cnmg_right"
    assert duplicate["parameters"] == restored[0]["parameters"]
    assert restored[0]["parameters"]["target_diameter_rear_mm"] == pytest.approx(26.0)


def test_turning_od_finish_parameters_round_trip_with_operation_snapshot():
    original = make_operation_record(
        "turning_od",
        {
            "target_diameter_mm": 30.0,
            "radial_depth_per_pass_mm": 0.5,
            "finish_allowance_mm": 0.3,
            "finish_feed_rate_mm_min": 90.0,
        },
        "turn_cnmg_right",
    )
    assert original["parameters"]["finish_allowance_mm"] == pytest.approx(0.3)
    assert original["parameters"]["finish_feed_rate_mm_min"] == pytest.approx(90.0)


def test_turning_id_operation_record_is_serializable_and_duplicateable():
    from zentrix_cam.cam_operations import normalize_operation_records

    original = make_operation_record(
        "turning_id",
        {
            "initial_bore_diameter_mm": 14.0,
            "target_diameter_mm": 16.0,
            "bore_depth_mm": 20.0,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_tool_id": "turn_ccmt_boring_right",
        },
        "turn_ccmt_boring_right",
        "ID расточка",
        "turn-id-1",
    )
    assert original["strategy"] == "id_boring"
    restored = normalize_operation_records([original])
    assert restored[0]["operation_type"] == "turning_id"
    assert restored[0]["tool_id"] == "turn_ccmt_boring_right"
    duplicate = duplicate_operation_record(restored[0])
    assert duplicate["operation_type"] == "turning_id"
    assert duplicate["tool_id"] == "turn_ccmt_boring_right"
    assert duplicate["parameters"] == restored[0]["parameters"]


def test_legacy_turning_id_placeholder_migrates_to_boring_bar():
    from zentrix_cam.cam_operations import normalize_operation_records, TURNING_PREVIEW_TOOL_ID

    record = {
        "id": "legacy-turn-id",
        "name": "Legacy ID",
        "operation_type": "turning_id",
        "tool_id": TURNING_PREVIEW_TOOL_ID,
        "parameters": {"turning_tool_id": TURNING_PREVIEW_TOOL_ID},
    }
    restored = normalize_operation_records([record])[0]
    assert restored["tool_id"] == "turn_ccmt_boring_right"
    assert restored["parameters"]["turning_tool_id"] == "turn_ccmt_boring_right"


def test_turning_grooving_operation_record_round_trips_with_manual_band_parameters():
    from zentrix_cam.cam_operations import normalize_operation_records

    original = make_operation_record(
        "turning_grooving",
        {
            "target_diameter_mm": 22.0,
            "radial_depth_per_pass_mm": 0.5,
            "groove_start_from_front_mm": 5.0,
            "groove_width_mm": 3.0,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_grooving",
            "turning_tool_id": "turn_cnmg_right",
        },
        "turn_cnmg_right",
        "OD groove",
        "groove-1",
    )
    assert original["strategy"] == "od_grooving"
    restored = normalize_operation_records([original])[0]
    duplicate = duplicate_operation_record(restored)
    assert restored["operation_type"] == "turning_grooving"
    assert restored["parameters"]["groove_width_mm"] == pytest.approx(3.0)
    assert duplicate["id"] != restored["id"]
    assert duplicate["parameters"] == restored["parameters"]



def test_circular_pocket_entry_mode_round_trips_and_rejects_unknown_value():
    from zentrix_cam.cam_operations import normalize_operation_records

    record = make_operation_record(
        "circular_pocket",
        {"circular_pocket_entry_mode": "helix"},
        "em6",
        "Круговой карман",
        "circle-helix-1",
    )
    restored = normalize_operation_records([record])[0]
    assert restored["parameters"]["circular_pocket_entry_mode"] == "helix"

    with pytest.raises(ValueError, match="circular_pocket_entry_mode"):
        make_operation_record(
            "circular_pocket",
            {"circular_pocket_entry_mode": "ramp"},
            "em6",
        )

def test_facing_entry_mode_round_trips_and_rejects_unknown_value():
    from zentrix_cam.cam_operations import normalize_operation_records

    record = make_operation_record(
        "facing", {"facing_entry_mode": "ramp"}, "em10", "Торцевание", "face-ramp-1"
    )
    restored = normalize_operation_records([record])[0]
    assert restored["parameters"]["facing_entry_mode"] == "ramp"

    with pytest.raises(ValueError, match="facing_entry_mode"):
        make_operation_record("facing", {"facing_entry_mode": "helix"}, "em10")



def test_external_thread_operation_record_is_serializable_and_duplicateable():
    from zentrix_cam.cam_operations import normalize_operation_records

    original = make_operation_record(
        "turning_threading",
        {
            "target_diameter_mm": 20.0,
            "radial_depth_per_pass_mm": 0.5,
            "thread_pitch_mm": 1.5,
            "thread_length_mm": 20.0,
            "thread_min_cut_depth_mm": 0.05,
            "thread_finishing_passes": 2,
            "g76_input_increment_mm": 0.001,
            "feed_rate_mm_min": 180.0,
            "spindle_rpm": 900,
            "safe_clearance_mm": 5.0,
            "turning_strategy": "turning_threading",
        },
        "custom_metric_thread",
        "ISO M20x1.5",
        "thread-record-1",
    )
    restored = normalize_operation_records([original])[0]
    duplicate = duplicate_operation_record(restored)
    assert restored["operation_type"] == "turning_threading"
    assert restored["strategy"] == "od_threading"
    assert restored["parameters"]["thread_pitch_mm"] == pytest.approx(1.5)
    assert restored["parameters"]["g76_input_increment_mm"] == pytest.approx(0.001)
    assert duplicate["id"] != restored["id"]
    assert duplicate["parameters"] == restored["parameters"]


def test_parting_operation_record_round_trips_and_rejects_missing_or_invalid_width():
    from zentrix_cam.cam_operations import normalize_operation_records

    parameters = {
        "parting_start_from_front_mm": 4.0,
        "parting_width_mm": 2.0,
        "radial_depth_per_pass_mm": 0.5,
        "feed_rate_mm_min": 180.0,
        "spindle_rpm": 900,
        "safe_clearance_mm": 5.0,
        "turning_strategy": "turning_parting",
        "turning_tool_id": "turn_parting_2mm",
    }
    original = make_operation_record(
        "turning_parting", parameters, "turn_parting_2mm",
        "Отрезка 2 мм", "parting-record-1",
    )
    restored = normalize_operation_records([original])[0]
    duplicate = duplicate_operation_record(restored)
    assert restored["operation_type"] == "turning_parting"
    assert restored["strategy"] == "od_parting"
    assert restored["parameters"]["parting_width_mm"] == pytest.approx(2.0)
    assert duplicate["id"] != restored["id"]
    assert duplicate["parameters"] == restored["parameters"]

    with pytest.raises(ValueError, match="ширину"):
        make_operation_record(
            "turning_parting",
            {key: value for key, value in parameters.items() if key != "parting_width_mm"},
            "turn_parting_2mm",
        )
    with pytest.raises(ValueError, match="диапазоне"):
        make_operation_record(
            "turning_parting",
            {**parameters, "parting_width_mm": 0.0},
            "turn_parting_2mm",
        )


def test_circular_contour_operation_record_round_trips_and_validates_mode():
    from zentrix_cam.cam_operations import normalize_operation_records

    record = make_operation_record(
        "circular_contour",
        {
            "center_x_mm": 4.0,
            "center_y_mm": 5.0,
            "circular_contour_diameter_mm": 18.0,
            "circular_contour_mode": "internal",
            "circular_contour_entry_mode": "helix",
            "circular_contour_chord_tolerance_mm": 0.05,
        },
        "em6",
        "Внутренний круговой контур",
        "circle-contour-1",
    )
    assert record["strategy"] == "circular_contour"
    restored = normalize_operation_records([record])[0]
    duplicate = duplicate_operation_record(restored)
    assert restored["operation_type"] == "circular_contour"
    assert restored["parameters"]["circular_contour_mode"] == "internal"
    assert restored["parameters"]["circular_contour_entry_mode"] == "helix"
    assert duplicate["parameters"] == restored["parameters"]
    assert duplicate["id"] != restored["id"]

    with pytest.raises(ValueError, match="circular_contour_mode"):
        make_operation_record(
            "circular_contour",
            {"circular_contour_mode": "helix"},
            "em6",
        )
    with pytest.raises(ValueError, match="circular_contour_entry_mode"):
        make_operation_record(
            "circular_contour",
            {"circular_contour_entry_mode": "ramp"},
            "em6",
        )
    with pytest.raises(ValueError, match="circular_contour_chord_tolerance_mm"):
        make_operation_record(
            "circular_contour",
            {"circular_contour_chord_tolerance_mm": 0.0001},
            "em6",
        )


def test_rear_diameter_parameter_is_restricted_to_longitudinal_turning():
    with pytest.raises(ValueError, match="только для продольного наружного OD или внутреннего ID"):
        make_operation_record(
            "turning_facing",
            {"target_diameter_rear_mm": 18.0},
            "turn_ccmt_boring_right",
        )




def test_tapered_id_record_classifier_preserves_legacy_and_fails_closed():
    legacy = make_operation_record(
        "turning_id",
        {"target_diameter_mm": 16.0, "initial_bore_diameter_mm": 14.0},
        "turn_ccmt_boring_right",
    )
    tapered = make_operation_record(
        "turning_id",
        {
            "target_diameter_mm": 16.0,
            "target_diameter_rear_mm": 17.0,
            "initial_bore_diameter_mm": 14.0,
        },
        "turn_ccmt_boring_right",
    )
    assert is_tapered_id_operation_record(legacy) is False
    assert is_tapered_id_operation_record(tapered) is True
    assert is_tapered_id_operation_record(
        {"operation_type": "turning_id", "parameters": {}}
    ) is True
    assert is_tapered_id_operation_record(
        {"operation_type": "turning_od", "parameters": {}}
    ) is False


def test_turning_od_rear_diameter_is_optional_for_legacy_records():
    from zentrix_cam.cam_operations import normalize_operation_records

    legacy = make_operation_record(
        "turning_od",
        {"target_diameter_mm": 28.0},
        "turn_cnmg_right",
    )
    restored = normalize_operation_records([legacy])[0]
    assert "target_diameter_rear_mm" not in restored["parameters"]
