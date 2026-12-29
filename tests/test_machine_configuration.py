import math

import pytest

from zentrix_cam.machine_configuration import (
    AxisDefinition,
    MachineConfiguration,
    SpindleDefinition,
    TurretDefinition,
)


def make_configuration(**overrides):
    values = {
        "machine_id": "doosan-puma-test",
        "manufacturer": "DN Solutions",
        "family": "Puma",
        "model": "Puma 2600",
        "model_variant": "SY",
        "controller_family": "FANUC 31i",
        "controller_revision": "A5",
        "installed_options": ("Y-axis", "sub-spindle", "live tooling"),
        "axes": (
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, True),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, True, True, (0.0, 0.0, 0.0)),
        ),
        "spindles": (
            SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                              50, 3500, True),
            SpindleDefinition("milling", "milling", True, (0.0, 1.0, 0.0),
                              50, 8000, None),
        ),
        "turrets": (
            TurretDefinition("upper", "BMT", True, 12,
                             (0.0, 1.0, 0.0), True, "c-main"),
        ),
        "axis_inventory_confirmed": True,
        "spindle_inventory_confirmed": True,
        "turret_inventory_confirmed": True,
        "options_inventory_confirmed": True,
        "reference_notes": "Test fixture only; not a real machine definition.",
    }
    values.update(overrides)
    return MachineConfiguration(**values)


def test_empty_configuration_is_incomplete_and_never_allows_nc():
    config = MachineConfiguration(machine_id="doosan-unconfigured")
    result = config.evaluate_readiness()

    assert result.status == "incomplete"
    assert not result.is_complete
    assert result.nc_export_allowed is False
    assert any("точную модель" in reason for reason in result.blocking_reasons)
    assert any("оси" in reason.lower() for reason in result.blocking_reasons)


def test_complete_configuration_is_still_not_machine_verified_or_nc_enabled():
    result = make_configuration().evaluate_readiness()

    assert result.status == "configured_not_verified"
    assert result.is_complete
    assert result.blocking_reasons == ()
    assert result.nc_export_allowed is False


def test_unknown_installed_axis_is_a_readiness_blocker():
    config = make_configuration(
        axes=(
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, True),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, None, None, (0.0, 0.0, 0.0)),
        )
    )
    result = config.evaluate_readiness()

    assert result.status == "incomplete"
    assert any("Не подтверждено наличие оси C" in reason for reason in result.blocking_reasons)


def test_axis_rejects_mismatched_letter_kind_and_invalid_limits():
    with pytest.raises(ValueError, match="must be declared as rotary"):
        AxisDefinition("axis-a", "A", "linear").validate()

    with pytest.raises(ValueError, match="minimum must be below maximum"):
        AxisDefinition("axis-x", "X", "linear",
                       (1.0, 0.0, 0.0), 5.0, 5.0).validate()


def test_axis_rejects_non_unit_direction_and_non_finite_numbers():
    with pytest.raises(ValueError, match="unit direction"):
        AxisDefinition("axis-x", "X", "linear",
                       (2.0, 0.0, 0.0), -1.0, 1.0).validate()

    with pytest.raises(ValueError, match="finite"):
        AxisDefinition("axis-x", "X", "linear",
                       (1.0, 0.0, 0.0), -math.inf, 1.0).validate()


def test_rotary_axis_center_is_required_for_complete_readiness():
    config = make_configuration(
        axes=(
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, True),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, True, True),
        )
    )
    result = config.evaluate_readiness()

    assert result.status == "incomplete"
    assert any("центр вращения оси C" in reason for reason in result.blocking_reasons)


def test_duplicate_axis_spindle_and_turret_ids_are_rejected():
    duplicate_axes = make_configuration(
        axes=(
            AxisDefinition("same", "X", "linear"),
            AxisDefinition("same", "Z", "linear"),
        )
    )
    with pytest.raises(ValueError, match="duplicate axes IDs"):
        duplicate_axes.validate()

    duplicate_spindles = make_configuration(
        spindles=(
            SpindleDefinition("main", "main"),
            SpindleDefinition("main", "sub"),
        )
    )
    with pytest.raises(ValueError, match="duplicate spindles IDs"):
        duplicate_spindles.validate()

    duplicate_turrets = make_configuration(
        turrets=(
            TurretDefinition("turret", "disk"),
            TurretDefinition("turret", "gang"),
        )
    )
    with pytest.raises(ValueError, match="duplicate turrets IDs"):
        duplicate_turrets.validate()


def test_spindle_and_turret_reject_invalid_limits_and_counts():
    with pytest.raises(ValueError, match="RPM limits are invalid"):
        SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                          1000, 500).validate()

    with pytest.raises(ValueError, match="station count must be a positive integer"):
        TurretDefinition("upper", station_count=0).validate()


def test_unsupported_controller_keeps_configuration_incomplete():
    config = make_configuration(controller_family="FANUC 0i-TF Plus")
    result = config.evaluate_readiness()

    assert result.status == "incomplete"
    assert any("FANUC 0i или FANUC 31i" in reason for reason in result.blocking_reasons)


def test_machine_configuration_record_round_trip():
    original = make_configuration()
    record = original.to_record()
    restored = MachineConfiguration.from_record(record)

    assert restored == original
    assert restored.evaluate_readiness() == original.evaluate_readiness()


def test_from_record_rejects_malformed_nested_records():
    with pytest.raises(ValueError, match="incomplete"):
        MachineConfiguration.from_record({
            "machine_id": "broken",
            "axes": [{"axis_id": "x"}],
        })


def test_machine_configuration_rejects_unknown_or_linear_turret_indexing_axis():
    unknown_axis = make_configuration(
        turrets=(
            TurretDefinition("upper", "BMT", True, 12, (0.0, 1.0, 0.0), True, "missing-axis"),
        )
    )
    with pytest.raises(ValueError, match="unknown indexing axis"):
        unknown_axis.validate()

    linear_axis = make_configuration(
        turrets=(
            TurretDefinition("upper", "BMT", True, 12, (0.0, 1.0, 0.0), True, "x-main"),
        )
    )
    with pytest.raises(ValueError, match="must reference a rotary"):
        linear_axis.validate()


def test_readiness_requires_enabled_linear_and_rotary_axes():
    disabled_rotary = make_configuration(
        axes=(
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, True),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, True, False, (0.0, 0.0, 0.0)),
        )
    )
    readiness = disabled_rotary.evaluate_readiness()

    assert readiness.status == "incomplete"
    assert any("включённая круговая ось" in reason for reason in readiness.blocking_reasons)


def test_installed_axis_with_unknown_enabled_state_blocks_readiness():
    unknown_enabled = make_configuration(
        axes=(
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, None),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, True, True, (0.0, 0.0, 0.0)),
        )
    )
    readiness = unknown_enabled.evaluate_readiness()

    assert readiness.status == "incomplete"
    assert any("Не подтверждено включение оси X" in reason for reason in readiness.blocking_reasons)


def test_two_spindle_configuration_requires_known_synchronization_capability():
    config = make_configuration(
        spindles=(
            SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                              50, 3500, None),
            SpindleDefinition("sub", "sub", True, (0.0, 0.0, -1.0),
                              50, 3500, None),
        )
    )
    readiness = config.evaluate_readiness()

    assert readiness.status == "incomplete"
    assert any("синхронизации шпинделя main" in reason for reason in readiness.blocking_reasons)
    assert any("синхронизации шпинделя sub" in reason for reason in readiness.blocking_reasons)


def test_numeric_overflow_is_reported_as_validation_error():
    with pytest.raises(ValueError, match="finite"):
        AxisDefinition(
            "axis-x", "X", "linear", (1.0, 0.0, 0.0), -(10 ** 400), 1.0
        ).validate()

def test_driven_tool_turret_requires_present_milling_spindle():
    missing_milling_spindle = make_configuration(
        spindles=(
            SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                              50, 3500, True),
        )
    )
    readiness = missing_milling_spindle.evaluate_readiness()

    assert readiness.status == "incomplete"
    assert any(
        "шпиндель приводного инструмента" in reason
        for reason in readiness.blocking_reasons
    )

    unknown_milling_orientation = make_configuration(
        spindles=(
            SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                              50, 3500, True),
            SpindleDefinition("milling", "milling", True, None, 50, 8000, None),
        )
    )
    readiness = unknown_milling_orientation.evaluate_readiness()

    assert readiness.status == "incomplete"
    assert any(
        "направление шпинделя milling" in reason
        for reason in readiness.blocking_reasons
    )
