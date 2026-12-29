from types import SimpleNamespace
import math

import pytest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QWidget,
)

from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_operations import make_operation_record
from zentrix_cam.cam_setup import create_stock, get_wcs_origin
from zentrix_cam.fanuc_post import generate_fanuc_sequence_program
from zentrix_cam.main import MainWindow
from zentrix_cam.operations_2d import generate_circular_drilling_pattern_toolpath


def make_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-12.0, 12.0, -12.0, 12.0, 0.0, 20.0),
    )
    return create_stock(model, kind="block", allowance=2.0)


def test_pcd_generator_places_holes_at_equal_angles_from_plus_x():
    stock = make_stock()
    path = generate_circular_drilling_pattern_toolpath(
        stock,
        TOOL_LIBRARY["drill8"],
        center_x_mm=1.0,
        center_y_mm=-1.0,
        circle_diameter_mm=16.0,
        hole_count=4,
        start_angle_deg=45.0,
        total_depth_mm=1.0,
        feed_rate_mm_min=100.0,
    )
    cuts = [move for move in path.moves if move.motion == "cut"]
    offset = 8.0 / math.sqrt(2.0)
    expected = (
        (1.0 + offset, -1.0 + offset),
        (1.0 - offset, -1.0 + offset),
        (1.0 - offset, -1.0 - offset),
        (1.0 + offset, -1.0 - offset),
    )
    assert path.lane_count == 4
    assert len(cuts) == 4
    assert all(
        (move.start[0], move.start[1]) == pytest.approx(point)
        for move, point in zip(cuts, expected)
    )
    assert all(move.start[2] == pytest.approx(stock.bounds[5] + 5.0) for move in cuts)
    assert all(move.end[2] == pytest.approx(stock.bounds[5] - 1.0) for move in cuts)
    assert all(left.end == pytest.approx(right.start) for left, right in zip(path.moves, path.moves[1:]))
    assert any("PCD" in warning for warning in path.warnings)


def test_pcd_generator_supports_full_retract_peck_drilling():
    stock = make_stock()
    path = generate_circular_drilling_pattern_toolpath(
        stock,
        TOOL_LIBRARY["drill8"],
        circle_diameter_mm=16.0,
        hole_count=4,
        start_angle_deg=45.0,
        total_depth_mm=1.0,
        peck_depth_mm=0.4,
    )
    cuts = [move for move in path.moves if move.motion == "cut"]
    retracts = [
        move for move in path.moves
        if move.motion == "rapid"
        and move.start[2] <= stock.bounds[5] + 1e-9
        and move.end[2] > stock.bounds[5]
    ]
    assert len(cuts) == 12
    assert len(retracts) == 12
    assert path.pass_levels_mm == pytest.approx((
        stock.bounds[5] - 0.4,
        stock.bounds[5] - 0.8,
        stock.bounds[5] - 1.0,
    ))
    assert all(move.end[2] == pytest.approx(stock.bounds[5] + 5.0) for move in retracts)


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"center_x_mm": True}, "конечными числами"),
        ({"circle_diameter_mm": 0.0}, "PCD должен быть больше нуля"),
        ({"circle_diameter_mm": "16"}, "конечными числами"),
        ({"circle_diameter_mm": 10**400}, "конечными числами"),
        ({"start_angle_deg": float("nan")}, "конечными числами"),
        ({"start_angle_deg": 3601.0}, "диапазоне"),
        ({"hole_count": True}, "целым числом"),
        ({"hole_count": 1}, "целым числом"),
        ({"hole_count": 501}, "целым числом"),
    ],
)
def test_pcd_generator_rejects_invalid_values(kwargs, message):
    with pytest.raises(ValueError, match=message):
        generate_circular_drilling_pattern_toolpath(
            make_stock(),
            TOOL_LIBRARY["drill8"],
            total_depth_mm=1.0,
            **kwargs,
        )


def test_pcd_generator_rejects_tool_envelope_outside_stock():
    with pytest.raises(ValueError, match="PCD.*выходит за границы"):
        generate_circular_drilling_pattern_toolpath(
            make_stock(),
            TOOL_LIBRARY["drill8"],
            circle_diameter_mm=28.0,
            hole_count=4,
            total_depth_mm=1.0,
        )


def test_pcd_parameters_are_validated_and_persisted_in_operation_record():
    record = make_operation_record(
        "drilling",
        {
            "drill_pattern_mode": "circular",
            "drill_circle_center_x_mm": 1.25,
            "drill_circle_center_y_mm": -2.5,
            "drill_circle_diameter_mm": 24.0,
            "drill_hole_count": 8,
            "drill_start_angle_deg": 22.5,
        },
        "drill8",
        "PCD 24 / 8 holes",
    )
    assert record["parameters"]["drill_pattern_mode"] == "circular"
    assert record["parameters"]["drill_circle_center_x_mm"] == pytest.approx(1.25)
    assert record["parameters"]["drill_circle_center_y_mm"] == pytest.approx(-2.5)
    assert record["parameters"]["drill_circle_diameter_mm"] == pytest.approx(24.0)
    assert record["parameters"]["drill_hole_count"] == 8
    assert record["parameters"]["drill_start_angle_deg"] == pytest.approx(22.5)

    for field, value in (
        ("drill_pattern_mode", "spiral"),
        ("drill_circle_diameter_mm", 0.0),
        ("drill_hole_count", 1),
        ("drill_hole_count", 501),
        ("drill_hole_count", True),
        ("drill_start_angle_deg", 3601.0),
    ):
        with pytest.raises(ValueError):
            make_operation_record(
                "drilling",
                {"drill_pattern_mode": "circular", field: value},
                "drill8",
                "Invalid PCD",
            )


def make_fanuc_pcd_program(peck_enabled=False):
    stock = make_stock()
    drill = TOOL_LIBRARY["drill8"]
    parameters = {
        "drill_pattern_mode": "circular",
        "drill_circle_center_x_mm": 0.0,
        "drill_circle_center_y_mm": 0.0,
        "drill_circle_diameter_mm": 16.0,
        "drill_hole_count": 4,
        "drill_start_angle_deg": 45.0,
        "total_depth_mm": 1.2,
        "drill_peck_enabled": peck_enabled,
        "drill_peck_depth_mm": 0.5,
        "feed_rate_mm_min": 120.0,
        "spindle_rpm": 1200,
        "safe_clearance_mm": 5.0,
    }
    path = generate_circular_drilling_pattern_toolpath(
        stock,
        drill,
        center_x_mm=parameters["drill_circle_center_x_mm"],
        center_y_mm=parameters["drill_circle_center_y_mm"],
        circle_diameter_mm=parameters["drill_circle_diameter_mm"],
        hole_count=parameters["drill_hole_count"],
        start_angle_deg=parameters["drill_start_angle_deg"],
        total_depth_mm=parameters["total_depth_mm"],
        peck_depth_mm=0.5 if peck_enabled else None,
        feed_rate_mm_min=parameters["feed_rate_mm_min"],
        rapid_rate_mm_min=MACHINE_LIBRARY["mill"].rapid_rate_mm_min,
        safe_clearance_mm=parameters["safe_clearance_mm"],
    )
    operation = make_operation_record("drilling", parameters, "drill8", "Сверление PCD")
    program = generate_fanuc_sequence_program(
        [operation],
        {operation["id"]: path},
        TOOL_LIBRARY,
        MACHINE_LIBRARY["mill"],
        stock,
        get_wcs_origin(stock, "bottom_center"),
        {"drill8": (3, 3)},
        program_number=3212,
    )
    return program, path, operation, stock


def test_fanuc_post_exports_pcd_direct_drilling_as_g81():
    program, path, _operation, _stock = make_fanuc_pcd_program(False)
    cycle = next(
        line for line in program.splitlines()
        if line.startswith("N") and " G98 G81 " in line
    )
    assert "X5.657 Y5.657" in cycle
    hole_blocks = [
        line for line in program.splitlines()
        if line.startswith("N") and "X" in line and "Y" in line
    ]
    assert len(hole_blocks) == 4
    assert program.splitlines().count("G80") == 1
    assert not any(" G1 " in line for line in program.splitlines())
    assert len([move for move in path.moves if move.motion == "cut"]) == 4


def test_fanuc_post_exports_pcd_peck_drilling_as_g83():
    program, path, _operation, _stock = make_fanuc_pcd_program(True)
    cycle = next(
        line for line in program.splitlines()
        if line.startswith("N") and " G98 G83 " in line
    )
    assert "X5.657 Y5.657" in cycle
    assert "Q0.500" in cycle
    assert program.splitlines().count("G80") == 1
    assert len([move for move in path.moves if move.motion == "cut"]) == 12


def test_fanuc_post_rejects_pcd_geometry_mismatch_before_export():
    _program, path, operation, stock = make_fanuc_pcd_program(False)
    altered = {
        **operation,
        "parameters": {
            **operation["parameters"],
            "drill_start_angle_deg": 90.0,
        },
    }
    with pytest.raises(ValueError, match="не совпадает с шаблоном"):
        generate_fanuc_sequence_program(
            [altered],
            {operation["id"]: path},
            TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"],
            stock,
            get_wcs_origin(stock, "bottom_center"),
            {"drill8": (3, 3)},
            program_number=3213,
        )


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_pcd_mode_shows_circle_fields_and_hides_rectangular_fields(qapp):
    widget = QWidget()
    form = QFormLayout(widget)
    names = (
        "stepover", "facing_entry_mode", "depth_per_pass",
        "feature_center_x", "feature_center_y", "pocket_width", "pocket_height",
        "circular_pocket_diameter", "circular_contour_diameter",
        "circular_contour_chord_tolerance", "contour_mode", "contour_corner_radius",
        "slot_start_x", "slot_start_y", "slot_end_x", "slot_end_y",
        "drill_start_x", "drill_start_y", "drill_columns", "drill_rows",
        "drill_spacing_x", "drill_spacing_y", "drill_circle_center_x",
        "drill_circle_center_y", "drill_circle_diameter", "drill_hole_count",
        "drill_start_angle", "drill_peck_depth", "drill_point_angle",
    )
    controls = {}
    for name in names:
        controls[name] = QDoubleSpinBox()
        form.addRow(name, controls[name])
    strategy = QComboBox()
    strategy.addItem("Сверление", "drilling")
    pattern = QComboBox()
    pattern.addItem("Прямоугольный", "rectangular")
    pattern.addItem("PCD", "circular")
    pattern.setCurrentIndex(1)
    circular_contour_mode = QComboBox()
    circular_contour_mode.addItem("Внешний круг", "external")
    circular_contour_mode.addItem("Внутренний круг", "internal")
    form.addRow("Режим кругового контура", circular_contour_mode)
    form.addRow("Схема отверстий", pattern)
    peck = QComboBox()
    peck.addItem("Прямое", False)
    peck.addItem("Peck", True)
    instance = SimpleNamespace(
        operation_strategy=strategy,
        operation_form=form,
        drill_pattern_mode=pattern,
        drill_peck_mode=peck,
        circular_contour_mode=circular_contour_mode,
        **controls,
    )
    MainWindow.update_operation_parameter_visibility(instance)

    assert form.isRowVisible(pattern)
    for name in (
        "drill_circle_center_x", "drill_circle_center_y",
        "drill_circle_diameter", "drill_hole_count", "drill_start_angle",
    ):
        assert form.isRowVisible(controls[name])
    for name in (
        "drill_start_x", "drill_start_y", "drill_columns", "drill_rows",
        "drill_spacing_x", "drill_spacing_y",
    ):
        assert not form.isRowVisible(controls[name])


def test_restoring_saved_circular_drilling_parameters(qapp):
    def spin(default):
        control = QDoubleSpinBox()
        control.setRange(-100000, 100000)
        control.setValue(default)
        return control

    strategy = QComboBox()
    strategy.addItem("Торцевание", "facing")
    strategy.addItem("Сверление", "drilling")
    tool = QComboBox()
    tool.addItem("EM10", "em10")
    tool.addItem("Сверло Ø8", "drill8")
    combo_values = {
        "contour_mode": QComboBox(),
        "circular_contour_mode": QComboBox(),
        "drill_peck_mode": QComboBox(),
        "drill_pattern_mode": QComboBox(),
    }
    combo_values["contour_mode"].addItem("Внешний", "external")
    combo_values["circular_contour_mode"].addItem("Внешний круг", "external")
    combo_values["circular_contour_mode"].addItem("Внутренний круг", "internal")
    combo_values["drill_peck_mode"].addItem("Прямое", False)
    combo_values["drill_peck_mode"].addItem("Peck", True)
    combo_values["drill_pattern_mode"].addItem("Прямоугольный", "rectangular")
    combo_values["drill_pattern_mode"].addItem("PCD", "circular")
    numeric = {
        "stepover": 40.0, "total_depth": 0.5, "depth_per_pass": 0.5,
        "feed_rate": 500.0, "spindle_rpm": 1000.0, "safe_clearance": 5.0,
        "feature_center_x": 0.0, "feature_center_y": 0.0,
        "pocket_width": 30.0, "pocket_height": 20.0,
        "circular_pocket_diameter": 20.0,
        "circular_contour_diameter": 30.0,
        "circular_contour_chord_tolerance": 0.05,
        "contour_corner_radius": 3.0,
        "slot_start_x": -5.0, "slot_start_y": 0.0,
        "slot_end_x": 5.0, "slot_end_y": 0.0,
        "drill_start_x": -5.0, "drill_start_y": 0.0,
        "drill_circle_center_x": 0.0, "drill_circle_center_y": 0.0,
        "drill_circle_diameter": 18.0, "drill_hole_count": 4,
        "drill_start_angle": 0.0, "drill_columns": 2, "drill_rows": 2,
        "drill_spacing_x": 20.0, "drill_spacing_y": 20.0,
        "drill_peck_depth": 2.0, "drill_point_angle": 118.0,
    }
    controls = {name: spin(value) for name, value in numeric.items()}
    for control in controls.values():
        control.setValue(99.0)
    instance = SimpleNamespace(
        operation_strategy=strategy,
        tool_combo=tool,
        contour_mode=combo_values["contour_mode"],
        circular_contour_mode=combo_values["circular_contour_mode"],
        drill_peck_mode=combo_values["drill_peck_mode"],
        drill_pattern_mode=combo_values["drill_pattern_mode"],
        **controls,
        facing_entry_mode=QComboBox(),
        pocket_entry_mode=QComboBox(),
        circular_pocket_entry_mode=QComboBox(),
    )
    MainWindow.apply_operation_parameters(
        instance,
        {
            "operation_type": "drilling",
            "tool_id": "drill8",
            "parameters": {
                "drill_pattern_mode": "circular",
                "drill_circle_center_x_mm": 1.5,
                "drill_circle_center_y_mm": -2.5,
                "drill_circle_diameter_mm": 36.0,
                "drill_hole_count": 8,
                "drill_start_angle_deg": 22.5,
            },
        },
    )
    assert instance.drill_pattern_mode.currentData() == "circular"
    assert controls["drill_circle_center_x"].value() == pytest.approx(1.5)
    assert controls["drill_circle_center_y"].value() == pytest.approx(-2.5)
    assert controls["drill_circle_diameter"].value() == pytest.approx(36.0)
    assert controls["drill_hole_count"].value() == pytest.approx(8.0)
    assert controls["drill_start_angle"].value() == pytest.approx(22.5)



def test_pcd_generator_rejects_overlapping_neighbor_holes():
    with pytest.raises(ValueError, match="Шаг между соседними отверстиями PCD"):
        generate_circular_drilling_pattern_toolpath(
            make_stock(),
            TOOL_LIBRARY["drill8"],
            circle_diameter_mm=10.0,
            hole_count=4,
            start_angle_deg=45.0,
            total_depth_mm=1.0,
        )


def test_fanuc_post_rejects_overlapping_saved_pcd_pattern():
    _program, path, operation, stock = make_fanuc_pcd_program(False)
    altered = {
        **operation,
        "parameters": {
            **operation["parameters"],
            "drill_circle_diameter_mm": 10.0,
        },
    }
    with pytest.raises(ValueError, match="Шаг между соседними отверстиями PCD"):
        generate_fanuc_sequence_program(
            [altered],
            {operation["id"]: path},
            TOOL_LIBRARY,
            MACHINE_LIBRARY["mill"],
            stock,
            get_wcs_origin(stock, "bottom_center"),
            {"drill8": (3, 3)},
            program_number=3214,
        )
