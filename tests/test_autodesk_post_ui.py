from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QMessageBox, QSpinBox

from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_instance(tmp_path, *, profile="doosan_vmc_fanuc", machine="mill",
                  name="Doosan VMC FANUC", description="DN Solutions Doosan VMC FANUC",
                  extension="nc", engine=True, toolpath=True, wcs=True,
                  engine_revision=45917, cps_minimum_revision=45917):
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
        minimum_revision=cps_minimum_revision,
    )
    return SimpleNamespace(
        machine_type=machine_combo,
        post_profile_combo=profile_combo,
        postprocessor_info=info,
        autodesk_post_engine_path=engine_path,
        autodesk_post_engine_revision=SimpleNamespace(value=lambda: engine_revision),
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



def test_local_autodesk_bridge_fails_closed_when_engine_revision_is_unconfirmed(
    qapp, tmp_path
):
    instance = make_instance(tmp_path, engine_revision=0)

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()
    assert "не подтверждена" in instance.autodesk_post_engine_label.text().casefold()
    assert "45917" in instance.autodesk_post_engine_label.text()


def test_local_autodesk_bridge_rejects_engine_revision_below_profile_minimum(
    qapp, tmp_path
):
    instance = make_instance(tmp_path, engine_revision=45916)

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()
    assert "45916 ниже" in instance.autodesk_post_engine_label.text()


def test_local_autodesk_bridge_uses_higher_minimum_from_selected_cps(
    qapp, tmp_path
):
    instance = make_instance(
        tmp_path, engine_revision=45919, cps_minimum_revision=45920
    )

    assert MainWindow.update_autodesk_post_availability(instance) is False
    assert not instance.autodesk_post_button.isEnabled()
    assert "45920" in instance.autodesk_post_engine_label.text()


def test_local_autodesk_bridge_accepts_engine_revision_at_effective_minimum(
    qapp, tmp_path
):
    instance = make_instance(
        tmp_path, engine_revision=45920, cps_minimum_revision=45920
    )

    assert MainWindow.update_autodesk_post_availability(instance) is True
    assert instance.autodesk_post_button.isEnabled()
    assert "Минимальная ревизия: 45920" in instance.autodesk_post_engine_label.text()



def test_selecting_another_post_engine_resets_reported_revision(
    qapp, tmp_path, monkeypatch
):
    engine_path = tmp_path / "post.exe"
    engine_path.write_bytes(b"selected engine")
    revision = QSpinBox()
    revision.setRange(0, 999999)
    revision.setValue(45917)
    instance = SimpleNamespace(
        autodesk_post_engine_path=None,
        autodesk_post_engine_revision=revision,
        update_autodesk_post_availability=lambda: None,
    )

    monkeypatch.setattr(
        "zentrix_cam.main.QFileDialog.getOpenFileName",
        lambda *_args, **_kwargs: (str(engine_path), "Autodesk Post Engine (post.exe)"),
    )

    MainWindow.choose_autodesk_post_engine(instance)

    assert instance.autodesk_post_engine_path == engine_path
    assert revision.value() == 0


def test_fanuc_turning_profile_details_match_current_preview_scope(qapp, monkeypatch):
    monkeypatch.setattr(MainWindow, "update_nc_export_availability", lambda _self: None)
    monkeypatch.setattr(MainWindow, "update_autodesk_post_availability", lambda _self: None)
    combo = QComboBox()
    combo.addItem("FANUC Turning", "fanuc_turning")
    instance = SimpleNamespace(
        post_profile_combo=combo,
        controller_label=QLabel(),
        post_profile_details=QLabel(),
    )

    MainWindow.update_post_profile_details(instance)

    details = instance.post_profile_details.text()
    assert "многопозиционные наружные канавки G75" in details
    assert "отдельный двухблочный G76" in details
    assert "OD-конус" in details
    assert "конический ID" in details
    assert "отрезка NC заблокированы" in details
    assert "не Doosan-пост" in details
    assert "не проверен для конкретного станка" in details
