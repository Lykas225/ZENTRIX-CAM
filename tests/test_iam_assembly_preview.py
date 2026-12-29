from types import SimpleNamespace

import pytest

from PySide6.QtWidgets import QMessageBox

from zentrix_cam.main import MainWindow


class FakeCombo:
    def __init__(self, value):
        self.value = value

    def currentData(self):
        return self.value


class FakeButton:
    def __init__(self):
        self.enabled = None
        self.text = None
        self.tooltip = None

    def setEnabled(self, value):
        self.enabled = bool(value)

    def setText(self, value):
        self.text = value

    def setToolTip(self, value):
        self.tooltip = value


def test_iam_file_is_detected_as_preview_only():
    assert MainWindow.is_assembly_preview_path("gearbox.iam")
    assert MainWindow.is_assembly_preview_path("gearbox.IAM")
    assert not MainWindow.is_assembly_preview_path("housing.ipt")
    assert not MainWindow.is_assembly_preview_path("housing.step")
    assert not MainWindow.is_assembly_preview_path(None)


def test_assembly_preview_is_detected_from_flag_or_saved_path():
    assert MainWindow.is_assembly_preview_active(
        SimpleNamespace(assembly_preview_only=True, part_path="gearbox.iam")
    )
    assert MainWindow.is_assembly_preview_active(
        SimpleNamespace(part_path="gearbox.iam")
    )
    assert not MainWindow.is_assembly_preview_active(
        SimpleNamespace(assembly_preview_only=False, part_path="housing.ipt")
    )


def test_assembly_preview_action_is_blocked_with_explanation(monkeypatch):
    messages = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, message: messages.append((title, message)),
    )
    window = SimpleNamespace(part_path="gearbox.iam", assembly_preview_only=False)

    blocked = MainWindow.block_assembly_preview_action(window, "расчёт заготовки")

    assert blocked is True
    assert len(messages) == 1
    assert "объединённая сетка" in messages[0][1]
    assert ".ipt" in messages[0][1]


def test_part_preview_action_is_not_blocked(monkeypatch):
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *_args: pytest.fail("A valid part must not show the IAM warning."),
    )
    window = SimpleNamespace(part_path="housing.ipt", assembly_preview_only=False)

    assert MainWindow.block_assembly_preview_action(window, "расчёт заготовки") is False


@pytest.mark.parametrize(
    ("method_name", "label"),
    [
        ("calculate_stock", "расчёт заготовки"),
        ("calculate_turning_preview", "расчёт токарной операции"),
        ("calculate_toolpath", "расчёт CAM-траектории"),
        ("run_autodesk_post", "запуск Autodesk Post Engine"),
        ("export_fanuc_turning_nc", "токарный NC-экспорт"),
        ("export_fanuc_nc", "NC-экспорт"),
    ],
)
def test_all_machining_and_nc_entry_points_fail_closed_for_iam(
    monkeypatch, method_name, label
):
    messages = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, message: messages.append((title, message)),
    )
    window = SimpleNamespace(part_path="gearbox.iam", assembly_preview_only=True)

    getattr(MainWindow, method_name)(window)

    assert len(messages) == 1
    assert "IAM" in messages[0][0]
    assert label in messages[0][1] or "Загрузите отдельную деталь" in messages[0][1]


def test_generic_fanuc_export_does_not_dispatch_to_turning_for_iam(monkeypatch):
    messages = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda parent, title, message: messages.append((title, message)),
    )
    window = SimpleNamespace(part_path="gearbox.iam", assembly_preview_only=True)

    MainWindow.export_fanuc_nc(window)

    assert len(messages) == 1
    assert "IAM" in messages[0][0]


def test_iam_preview_disables_generic_fanuc_profile_export(monkeypatch):
    button = FakeButton()
    window = SimpleNamespace(
        assembly_preview_only=True,
        part_path="gearbox.iam",
        machine_type=FakeCombo("mill"),
        post_profile_combo=FakeCombo("fanuc_milling"),
        export_nc_button=button,
    )

    MainWindow.update_nc_export_availability(window)

    assert button.enabled is False
    assert "IAM-СБОРКИ" in button.text
    assert "объединённая сетка" in button.tooltip


def test_iam_preview_remains_safe_when_opened_from_legacy_project_path(monkeypatch):
    window = SimpleNamespace(
        assembly_preview_only=False,
        part_path="portable_project_assets/gearbox.iam",
    )

    assert MainWindow.is_assembly_preview_active(window)
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *_args: None
    )
    assert MainWindow.block_assembly_preview_action(
        window, "расчёт CAM-траектории"
    )
