from zentrix_cam.machine_configuration import MachineConfiguration
from zentrix_cam.main import MainWindow


def test_machine_configuration_is_serialized_only_for_mill_turn_projects():
    configuration = MachineConfiguration(
        machine_id="doosan-puma-unverified",
        manufacturer="DN Solutions",
        family="Puma",
    )

    record = MainWindow.machine_configuration_to_project_record(
        "mill_turn", configuration
    )

    assert record == configuration.to_record()
    assert MainWindow.machine_configuration_to_project_record(
        "mill", configuration
    ) is None
    assert MainWindow.machine_configuration_to_project_record(
        "lathe", configuration
    ) is None
    assert MainWindow.machine_configuration_to_project_record(
        "mill_turn", None
    ) is None


def test_machine_configuration_project_restore_preserves_unknown_values_and_readiness():
    configuration = MachineConfiguration(
        machine_id="doosan-puma-unverified",
        manufacturer="DN Solutions",
        family="Puma",
    )
    record = MainWindow.machine_configuration_to_project_record(
        "mill_turn", configuration
    )

    restored = MainWindow.machine_configuration_from_project_data({
        "machine_configuration": record,
        "schema_version": 2,
    })

    assert restored == configuration
    assert restored.evaluate_readiness().status == "incomplete"
    assert restored.evaluate_readiness().nc_export_allowed is False


def test_machine_configuration_project_restore_supports_legacy_v1_without_inference():
    restored = MainWindow.machine_configuration_from_project_data({
        "schema_version": 2,
        "machine": {"type": "mill_turn"},
    })

    assert restored is None


def test_machine_configuration_project_restore_rejects_malformed_records():
    import pytest

    with pytest.raises(ValueError):
        MainWindow.machine_configuration_from_project_data({
            "machine_configuration": {"machine_id": "broken", "axes": [{"axis_id": "x"}]}
        })
