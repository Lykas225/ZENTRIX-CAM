import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QScrollArea

from zentrix_cam.cam_library import MACHINE_LIBRARY, MATERIAL_LIBRARY
from zentrix_cam.tool_dialog import CustomToolDialog


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def make_dialog():
    return CustomToolDialog(
        material=MATERIAL_LIBRARY["aluminum"],
        machine=MACHINE_LIBRARY["mill"],
    )


def test_custom_tool_dialog_builds_valid_default_tool(qapp):
    dialog = make_dialog()

    tool = dialog.build_tool()

    assert tool.name == "Моя фреза"
    assert tool.kind == "end_mill"
    assert tool.diameter_mm == pytest.approx(10.0)
    assert tool.flute_count == 4
    assert tool.holder == "BT40 ER32"


def test_custom_tool_dialog_applies_face_mill_preset(qapp):
    dialog = make_dialog()
    dialog.kind_combo.setCurrentIndex(dialog.kind_combo.findData("face_mill"))

    dialog.apply_kind_preset()
    tool = dialog.build_tool()

    assert tool.kind == "face_mill"
    assert tool.diameter_mm == pytest.approx(32.0)
    assert tool.flute_count == 5
    assert tool.center_cutting is False
    assert tool.holder == "BT40 face mill"


def test_custom_tool_dialog_preserves_existing_tool_id(qapp):
    dialog = CustomToolDialog(
        existing={
            "tool_id": "custom_saved_tool",
            "name": "Сохранённая фреза",
            "kind": "ball_end_mill",
            "diameter_mm": 6.0,
            "flute_count": 2,
            "max_rpm": 12000,
            "max_feed_mm_min": 1800.0,
            "stickout_mm": 25.0,
            "holder": "BT40 ER25",
            "description": "Сферическая фреза",
            "center_cutting": True,
        },
        material=MATERIAL_LIBRARY["steel"],
        machine=MACHINE_LIBRARY["mill"],
    )

    assert dialog.build_tool().tool_id == "custom_saved_tool"


def test_custom_tool_dialog_shows_cutting_estimate_and_updates_it(qapp):
    dialog = make_dialog()
    initial_estimate = dialog.estimate_label.text()

    assert "об/мин" in initial_estimate
    assert "мм/мин" in initial_estimate
    assert "не режим резания для запуска" in initial_estimate

    dialog.diameter.setValue(8.0)

    assert dialog.estimate_label.text()
    assert dialog.estimate_label.text() != initial_estimate


def test_custom_tool_dialog_rejects_empty_name(qapp):
    dialog = make_dialog()
    dialog.name_edit.setText("   ")

    with pytest.raises(ValueError, match="название"):
        dialog.build_tool()


def test_custom_tool_dialog_uses_scrollable_content(qapp):
    dialog = make_dialog()

    scroll = dialog.findChild(QScrollArea)

    assert scroll is not None
    assert scroll.widgetResizable()
    assert scroll.verticalScrollBarPolicy().name == "ScrollBarAsNeeded"
