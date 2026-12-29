from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton

from zentrix_cam.machine_configuration import (
    AxisDefinition,
    MachineConfiguration,
    SpindleDefinition,
    TurretDefinition,
)
from zentrix_cam.machine_configuration_dialog import MachineConfigurationDialog
from zentrix_cam.main import MainWindow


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
            SpindleDefinition("milling", "milling", True, (0.0, 1.0, 0.0),
                              50, 8000, None),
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

def _machine_status_instance(configuration):
    machine_type = QComboBox()
    machine_type.addItem("Токарно-фрезерный", "mill_turn")
    return SimpleNamespace(
        machine_type=machine_type,
        machine_configuration=configuration,
        machine_configuration_button=QPushButton(),
        machine_configuration_status=QLabel(),
    )


def test_main_window_shows_catalog_only_status_before_configuration(qapp):
    instance = _machine_status_instance(None)

    MainWindow.update_machine_configuration_status(instance)

    text = instance.machine_configuration_status.text().lower()
    assert "только каталог" in text
    assert "nc заблокирован" in text


def test_main_window_distinguishes_incomplete_and_configured_not_verified(qapp):
    incomplete = _machine_status_instance(
        MachineConfiguration(machine_id="doosan-unconfigured")
    )
    MainWindow.update_machine_configuration_status(incomplete)

    incomplete_text = incomplete.machine_configuration_status.text().lower()
    assert "неполная" in incomplete_text
    assert "nc заблокирован" in incomplete_text
    assert incomplete.machine_configuration_status.toolTip()

    configured = _machine_status_instance(complete_configuration())
    MainWindow.update_machine_configuration_status(configured)

    configured_text = configured.machine_configuration_status.text().lower()
    assert "не проверена" in configured_text
    assert "nc заблокирован" in configured_text

