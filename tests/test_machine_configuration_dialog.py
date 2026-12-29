import pytest
from PySide6.QtWidgets import QApplication

from zentrix_cam.machine_configuration import (
    AxisDefinition,
    MachineConfiguration,
    SpindleDefinition,
    TurretDefinition,
)
from zentrix_cam.machine_configuration_dialog import MachineConfigurationDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def complete_configuration():
    return MachineConfiguration(
        machine_id="doosan-test",
        manufacturer="DN Solutions",
        family="Puma",
        model="Puma 2600",
        model_variant="SY",
        controller_family="FANUC 31i",
        controller_revision="A5",
        installed_options=("Y-axis", "sub-spindle", "live tooling"),
        axes=(
            AxisDefinition("x-main", "X", "linear", (1.0, 0.0, 0.0),
                           -250.0, 250.0, True, True),
            AxisDefinition("z-main", "Z", "linear", (0.0, 0.0, 1.0),
                           -600.0, 100.0, True, True),
            AxisDefinition("c-main", "C", "rotary", (0.0, 0.0, 1.0),
                           -360.0, 360.0, True, True, (0.0, 0.0, 0.0)),
        ),
        spindles=(
            SpindleDefinition("main", "main", True, (0.0, 0.0, 1.0),
                              50, 3500, True),
        ),
        turrets=(
            TurretDefinition("upper", "BMT", True, 12,
                             (0.0, 1.0, 0.0), True, "c-main"),
        ),
        axis_inventory_confirmed=True,
        spindle_inventory_confirmed=True,
        turret_inventory_confirmed=True,
        options_inventory_confirmed=True,
        reference_notes="Only a test configuration; not machine evidence.",
    )


def test_empty_dialog_keeps_machine_kinematics_unknown(qapp):
    dialog = MachineConfigurationDialog()

    configuration = dialog.build_configuration()
    readiness = configuration.evaluate_readiness()

    assert configuration.axes == ()
    assert configuration.spindles == ()
    assert configuration.turrets == ()
    assert readiness.status == "incomplete"
    assert readiness.nc_export_allowed is False
    assert "НЕ ПОЛНАЯ" in dialog.readiness_label.text()

    dialog.close()


def test_dialog_round_trips_machine_identity_axes_spindles_and_turrets(qapp):
    original = complete_configuration()
    dialog = MachineConfigurationDialog(original)

    restored = dialog.build_configuration()

    assert restored == original
    assert restored.evaluate_readiness().status == "configured_not_verified"
    assert restored.evaluate_readiness().nc_export_allowed is False

    dialog.close()


def test_dialog_reports_invalid_vector_input(qapp):
    dialog = MachineConfigurationDialog()
    row = dialog._blank_row(dialog.axes_table)
    values = ("x-main", "X", "linear", "1, 0", "-100", "100", "Да", "Да", "")
    for column, value in enumerate(values):
        dialog._set_cell(dialog.axes_table, row, column, value)

    with pytest.raises(ValueError, match="три значения"):
        dialog.build_configuration()

    dialog.close()


def test_dialog_does_not_infer_axes_from_machine_family(qapp):
    configuration = MachineConfiguration(
        machine_id="doosan-puma-unknown",
        manufacturer="DN Solutions",
        family="Puma",
    )
    dialog = MachineConfigurationDialog(configuration)

    assert dialog.build_configuration().axes == ()
    assert "оси станка" in "\n".join(
        configuration.evaluate_readiness().blocking_reasons
    )

    dialog.close()
