from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QMessageBox

from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_instance(tmp_path, *, profile="doosan_vmc_fanuc", machine="mill",
                  name="Doosan VMC FANUC", description="DN Solutions Doosan VMC FANUC",
                  extension="nc", engine=True, toolpath=True, wcs=True):
    machine_combo = QComboBox()
    machine_combo.addItem(machine, machine)
    profile_combo = QComboBox()
    profile_combo.addItem(profile, profile)
    button = QPushButton()
    label = QLabel()

    cps = tmp_path / "doosan_vmc.cps"
    cps.write_text(
        f'description = "{name}";\n'
        f'longDescription = "{description}";\n'
        f'vendor = "Autodesk";\n'
        f'extension = "{extension}";\n',
        encoding="utf-8",
    )
    engine_path = None
    if engine:
        engine_path = tmp_path / "post.exe"
        engine_path.write_bytes(b"test executable")

    info = SimpleNamespace(
        path=str(cps),
        name=name,
        description=description,
        vendor="Autodesk",
        extension=extension,
        sha256="test-hash",
        minimum_revision=45917,
    )
    return SimpleNamespace(
        machine_type=machine_combo,
        post_profile_combo=profile_combo,
        postprocessor_info=info,
        autodesk_post_engine_path=engine_path,
        toolpath_result=object() if toolpath else None,
        wcs_origin=(0.0, 0.0, 0.0) if wcs else None,
        autodesk_post_button=button,
        autodesk_post_engine_label=label,
    )


def test_local_autodesk_bridge_requires_selected_vmc_profile_and_matching_cps(qapp, tmp_path):
    instance = make_instance(tmp_path)

    assert MainWindow.update_autodesk_post_availability(instance) is True
    assert instance.autodesk_post_button.isEnabled()
    assert "СФОРМИРОВАТЬ DOOSAN VMC NC" in instance.autodesk_post_button.text()
    assert "Post Engine:" in instance.autodesk_post_engine_label.text()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"profile": "doosan_mill_turn_fanuc"},
        {"machine": "mill_turn"},
        {"description": "DN Solutions Doosan Mill Turn FANUC"},
        {"extension": "tap"},
        {"engine": False},
        {"toolpath": False},
        {"wcs": False},
    ],
)
def test_local_autodesk_bridge_fails_closed_for_unsupported_profiles_or_missing_inputs(
    qapp, tmp_path, kwargs
):
    instance = make_instance(tmp_path, **kwargs)

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()
    assert "НЕДОСТУПЕН" in instance.autodesk_post_button.text()


def test_local_autodesk_bridge_disables_when_selected_cps_file_is_removed(qapp, tmp_path):
    instance = make_instance(tmp_path)
    Path(instance.postprocessor_info.path).unlink()

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()


def test_external_cps_is_never_run_when_confirmation_is_declined(qapp, tmp_path, monkeypatch):
    instance = make_instance(tmp_path)
    instance.stock_result = object()
    instance.file_label = QLabel()
    instance.nc_tool_number = SimpleNamespace(value=lambda: 4)
    instance.spindle_rpm = SimpleNamespace(value=lambda: 1200)
    instance.current_tool = lambda: object()
    instance.current_machine = lambda: object()
    calls = []

    monkeypatch.setattr("zentrix_cam.main.generate_autodesk_apt", lambda *a, **k: "MODE/MILL\nFINI\n")
    monkeypatch.setattr(
        "zentrix_cam.main.QFileDialog.getSaveFileName",
        lambda *_a, **_k: (str(tmp_path / "output.nc"), "NC files (*.nc)"),
    )
    monkeypatch.setattr(
        "zentrix_cam.main.QMessageBox.question",
        lambda *_a, **_k: QMessageBox.StandardButton.No,
    )
    monkeypatch.setattr(
        "zentrix_cam.main.run_autodesk_post_engine",
        lambda *a, **k: calls.append((a, k)),
    )

    MainWindow.run_autodesk_post(instance)

    assert calls == []


@pytest.mark.parametrize(
    "description",
    [
        "DN Solutions Doosan MillTurn FANUC",
        "DN Solutions Doosan VMC FANUC Mill-Turn",
        "DN Solutions Doosan VMC FANUC Turning",
        "DN Solutions Doosan Turn-Mill FANUC",
        "DN Solutions Doosan FANUC Turning",
        "DN Solutions Doosan FANUC Lathe",
        "DN Solutions Doosan FANUC Sub-Spindle VMC",
        "DN Solutions Doosan FANUC MultiTask VMC",
    ],
)
def test_local_autodesk_bridge_rejects_compact_or_alternate_turning_metadata(
    qapp, tmp_path, description
):
    instance = make_instance(tmp_path, description=description)

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()

def test_mill_turn_autodesk_route_never_opens_save_dialog_or_launches_engine(
    qapp, tmp_path, monkeypatch
):
    instance = make_instance(
        tmp_path,
        profile="doosan_mill_turn_fanuc",
        machine="mill_turn",
        name="Doosan Mill Turn FANUC",
        description="DN Solutions Doosan Mill Turn FANUC",
    )
    save_dialog_calls = []
    engine_calls = []
    output = tmp_path / "must_not_be_created.nc"

    monkeypatch.setattr(
        QMessageBox, "warning", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        "zentrix_cam.main.QFileDialog.getSaveFileName",
        lambda *_args, **_kwargs: (
            save_dialog_calls.append(True) or (str(output), "NC files (*.nc)")
        ),
    )
    monkeypatch.setattr(
        "zentrix_cam.main.run_autodesk_post_engine",
        lambda *args, **kwargs: engine_calls.append((args, kwargs)),
    )

    MainWindow.run_autodesk_post(instance)

    assert save_dialog_calls == []
    assert engine_calls == []
    assert not output.exists()


def test_mill_turn_fanuc_export_stops_before_save_dialog(qapp, tmp_path, monkeypatch):
    machine_type = QComboBox()
    machine_type.addItem("Токарно-фрезерный", "mill_turn")
    instance = SimpleNamespace(machine_type=machine_type)
    save_dialog_calls = []
    output = tmp_path / "must_not_be_created_fanuc.nc"

    monkeypatch.setattr(
        QMessageBox, "warning", lambda *_args, **_kwargs: None
    )
    monkeypatch.setattr(
        "zentrix_cam.main.QFileDialog.getSaveFileName",
        lambda *_args, **_kwargs: (
            save_dialog_calls.append(True) or (str(output), "NC files (*.nc)")
        ),
    )

    MainWindow.export_fanuc_nc(instance)

    assert save_dialog_calls == []
    assert not output.exists()
