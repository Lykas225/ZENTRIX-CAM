from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QComboBox, QDoubleSpinBox, QFormLayout, QWidget

from zentrix_cam.main import MainWindow


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.mark.parametrize(
    ("strategy", "visible_fields"),
    [
        ("facing", {"stepover", "depth_per_pass"}),
        ("pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height"}),
        ("circular_pocket", {"stepover", "depth_per_pass", "feature_center_x", "feature_center_y", "circular_pocket_diameter"}),
        ("contour", {"depth_per_pass", "feature_center_x", "feature_center_y", "pocket_width", "pocket_height", "contour_mode", "contour_corner_radius"}),
        ("slot", {"depth_per_pass", "slot_start_x", "slot_start_y", "slot_end_x", "slot_end_y"}),
        ("drilling", {"slot_start_x", "slot_start_y", "drill_columns", "drill_rows", "drill_spacing_x", "drill_spacing_y"}),
    ],
)
def test_strategy_only_shows_relevant_parameters(qapp, strategy, visible_fields):
    widget = QWidget()
    form = QFormLayout(widget)
    controls = {}
    names = (
        "stepover", "depth_per_pass", "feature_center_x", "feature_center_y",
        "pocket_width", "pocket_height", "circular_pocket_diameter",
        "contour_mode", "contour_corner_radius", "slot_start_x", "slot_start_y",
        "slot_end_x", "slot_end_y", "drill_columns", "drill_rows",
        "drill_spacing_x", "drill_spacing_y",
    )
    for name in names:
        control = QDoubleSpinBox()
        controls[name] = control
        form.addRow(name, control)
    combo = QComboBox()
    combo.addItem(strategy, strategy)
    combo.setCurrentIndex(0)
    instance = SimpleNamespace(
        operation_strategy=combo,
        operation_form=form,
        **controls,
    )

    MainWindow.update_operation_parameter_visibility(instance)

    for name, control in controls.items():
        assert form.isRowVisible(control) is (name in visible_fields)
