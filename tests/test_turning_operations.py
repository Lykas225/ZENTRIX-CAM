from types import SimpleNamespace
import math

import pytest

from zentrix_cam.cam_setup import create_stock
from zentrix_cam.turning_operations import (
    generate_facing_turning_preview,
    generate_od_roughing_preview,
    generate_id_boring_preview,
    generate_od_threading_preview,
    generate_od_parting_preview,
)


def cylindrical_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    return create_stock(model, kind="cylinder", allowance=2.0)


def threading_stock():
    model = SimpleNamespace(
        n_points=4,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
        points=((10.0, 0.0, 0.0), (0.0, 10.0, 0.0),
                (-10.0, 0.0, 0.0), (0.0, -10.0, 0.0)),
    )
    return create_stock(model, kind="cylinder", allowance=2.0)


def make_preview(**overrides):
    options = {
        "target_diameter_mm": 30.0,
        "radial_depth_per_pass_mm": 0.5,
        "feed_rate_mm_min": 180.0,
        "rapid_rate_mm_min": 6000.0,
        "safe_clearance_mm": 5.0,
        "max_feed_mm_min": 3000.0,
        "spindle_rpm": 900,
        "max_spindle_rpm": 4000,
    }
    options.update(overrides)
    return generate_od_roughing_preview(cylindrical_stock(), **options)


def test_od_preview_generates_connected_radial_passes_and_axial_cuts():
    result = make_preview()

    assert result.name.startswith("Наружное продольное точение")
    assert result.lane_count == len(result.pass_levels_mm)
    assert result.lane_count >= 2
    assert result.estimated_time_seconds > 0
    assert any("отдельным постпроцессором" in warning for warning in result.warnings)
    assert not any("NC-экспорт для точения отключён" in warning for warning in result.warnings)
    assert len([move for move in result.moves if move.motion == "cut"]) == result.lane_count
    for previous, current in zip(result.moves, result.moves[1:]):
        assert previous.end == pytest.approx(current.start)
    for move in result.moves:
        if move.motion == "cut":
            assert move.start[0] == pytest.approx(move.end[0])
            assert move.start[1] == pytest.approx(move.end[1])
            assert move.end[2] > move.start[2]
        else:
            changed_axes = sum(
                abs(move.end[i] - move.start[i]) > 1e-9 for i in range(3)
            )
            assert changed_axes <= 1


def test_od_preview_adds_a_separate_finish_pass_after_roughing():
    stock = cylindrical_stock()
    target_diameter = stock.dimensions[0] - 2.0 * stock.allowance + 1.0
    result = generate_od_roughing_preview(
        stock,
        target_diameter_mm=target_diameter,
        radial_depth_per_pass_mm=0.5,
        finish_allowance_mm=0.3,
        finish_feed_rate_mm_min=90.0,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )

    cuts = [move for move in result.moves if move.motion == "cut"]
    final_radius = target_diameter / 2.0
    assert len(cuts) == result.lane_count
    assert cuts[-1].end[0] == pytest.approx(stock.center[0] + final_radius)
    assert cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert all(move.feed_rate_mm_min == pytest.approx(180.0) for move in cuts[:-1])
    assert cuts[-2].end[0] - cuts[-1].end[0] == pytest.approx(0.3)
    assert result.pass_levels_mm[-1] == pytest.approx(final_radius)
    assert any("отдельный чистовой проход" in warning for warning in result.warnings)

    rough_cut_length = sum(math.dist(move.start, move.end) for move in cuts[:-1])
    finish_cut_length = math.dist(cuts[-1].start, cuts[-1].end)
    rapid_length = sum(
        math.dist(move.start, move.end)
        for move in result.moves
        if move.motion == "rapid"
    )
    expected_seconds = (
        rough_cut_length / 180.0 * 60.0
        + finish_cut_length / 90.0 * 60.0
        + rapid_length / 6000.0 * 60.0
    )
    assert result.estimated_time_seconds == pytest.approx(expected_seconds)


@pytest.mark.parametrize(
    ("finish_allowance_mm", "finish_feed_rate_mm_min", "message"),
    [
        (-0.1, None, "припуск должен быть неотрицательным"),
        (10.0, None, "меньше радиальной глубины точения на обоих торцах"),
        (0.2, 0.0, "Подача чистового прохода должна быть больше нуля"),
        (0.2, 3001.0, "превышает ограничение станка"),
        (0.2, float("nan"), "конечными числами"),
        (0.2, True, "числовыми значениями"),
    ],
)
def test_od_preview_rejects_invalid_finish_pass_parameters(
    finish_allowance_mm, finish_feed_rate_mm_min, message
):
    with pytest.raises(ValueError, match=message):
        make_preview(
            target_diameter_mm=cylindrical_stock().dimensions[0] - 2.0 * cylindrical_stock().allowance + 1.0,
            finish_allowance_mm=finish_allowance_mm,
            finish_feed_rate_mm_min=finish_feed_rate_mm_min,
        )


def test_od_preview_keeps_radial_skin_over_conservative_cad_envelope():
    stock = cylindrical_stock()
    minimum_diameter = stock.dimensions[0] - 2.0 * stock.allowance + 1.0
    result = generate_od_roughing_preview(
        stock,
        target_diameter_mm=minimum_diameter,
        radial_depth_per_pass_mm=0.5,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    assert result.pass_levels_mm[-1] >= stock.dimensions[0] / 2 - stock.allowance + 0.5 - 1e-9


def test_od_preview_rejects_diameter_that_crosses_protected_cad_envelope():
    with pytest.raises(ValueError, match="защитной границы"):
        make_preview(target_diameter_mm=28.0)


def test_od_preview_rejects_target_diameter_not_smaller_than_stock():
    stock = cylindrical_stock()
    with pytest.raises(ValueError, match="меньше диаметра заготовки"):
        generate_od_roughing_preview(
            stock,
            target_diameter_mm=stock.dimensions[0],
            radial_depth_per_pass_mm=0.5,
            feed_rate_mm_min=180.0,
            rapid_rate_mm_min=6000.0,
            safe_clearance_mm=5.0,
            max_feed_mm_min=3000.0,
            spindle_rpm=900,
            max_spindle_rpm=4000,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("feed_rate_mm_min", 3001.0, "превышает ограничение станка"),
        ("spindle_rpm", 4001, "Обороты превышают"),
        ("radial_depth_per_pass_mm", 0.0, "должны быть больше нуля"),
        ("safe_clearance_mm", -1.0, "зазор"),
        ("target_diameter_mm", math.nan, "конечными числами"),
    ],
)
def test_od_preview_rejects_invalid_or_over_limit_parameters(field, value, message):
    with pytest.raises(ValueError, match=message):
        make_preview(**{field: value})


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("target_diameter_mm", True, "числовыми значениями"),
        ("radial_depth_per_pass_mm", False, "числовыми значениями"),
        ("feed_rate_mm_min", "180", "числовыми значениями"),
        ("safe_clearance_mm", 10**400, "конечными числами"),
        ("max_feed_mm_min", math.inf, "конечными числами"),
        ("max_spindle_rpm", True, "Предел оборотов должен быть целым числом"),
    ],
)
def test_od_preview_rejects_boolean_non_numeric_and_overflow_values(field, value, message):
    with pytest.raises(ValueError, match=message):
        make_preview(**{field: value})


def test_od_preview_rejects_rectangular_stock():
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -10.0, 10.0, 0.0, 40.0),
    )
    block = create_stock(model, kind="block", allowance=2.0)
    with pytest.raises(ValueError, match="цилиндрическая"):
        generate_od_roughing_preview(
            block,
            target_diameter_mm=30.0,
            radial_depth_per_pass_mm=0.5,
            feed_rate_mm_min=180.0,
            rapid_rate_mm_min=6000.0,
            safe_clearance_mm=5.0,
            max_feed_mm_min=3000.0,
            spindle_rpm=900,
            max_spindle_rpm=4000,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("feed_rate_mm_min", True, "числовыми значениями"),
        ("center_clearance_mm", "0.25", "числовыми значениями"),
        ("safe_clearance_mm", 10**400, "конечными числами"),
        ("max_feed_mm_min", math.inf, "конечными числами"),
    ],
)
def test_facing_preview_rejects_invalid_numeric_parameters(field, value, message):
    options = dict(
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    options[field] = value
    with pytest.raises(ValueError, match=message):
        generate_facing_turning_preview(cylindrical_stock(), **options)


def make_id_boring(**overrides):
    options = dict(initial_bore_diameter_mm=8.0, target_bore_diameter_mm=12.0,
        bore_depth_mm=30.0, boring_bar_width_mm=6.0, feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0, max_feed_mm_min=3000.0,
        spindle_rpm=900, max_spindle_rpm=4000)
    options.update(overrides)
    return generate_id_boring_preview(cylindrical_stock(), **options)




def test_id_taper_boring_generates_connected_multi_pass_diagonal_profiles():
    stock = cylindrical_stock()
    result = make_id_boring(target_bore_diameter_mm=12.0, target_bore_diameter_rear_mm=13.0, radial_depth_per_pass_mm=0.5)
    cuts = [move for move in result.moves if move.motion == "cut"]
    radial_entries = [move for move in cuts if abs(move.end[2] - move.start[2]) <= 1e-9]
    bore_cuts = [move for move in cuts if abs(move.end[2] - move.start[2]) > 1e-9]
    assert result.name.startswith("Внутреннее коническое растачивание ID")
    assert result.lane_count == len(radial_entries) == len(bore_cuts) > 1
    assert all(move.start[2] == pytest.approx(stock.model_bounds[4]) for move in radial_entries)
    assert all(move.end[2] - move.start[2] == pytest.approx(30.0) for move in bore_cuts)
    assert all(move.end[0] > move.start[0] for move in bore_cuts)
    assert result.pass_levels_mm[-1] == pytest.approx(6.25)
    assert all(a.end == pytest.approx(b.start) for a,b in zip(result.moves,result.moves[1:]))
    assert any("диагональные XZ-проходы" in warning for warning in result.warnings)


def test_id_taper_boring_finish_pass_uses_both_end_diameters_and_finish_feed():
    result = make_id_boring(
        target_bore_diameter_mm=12.0, target_bore_diameter_rear_mm=13.0,
        radial_depth_per_pass_mm=0.5, finish_allowance_mm=0.25,
        finish_feed_rate_mm_min=90.0,
    )
    cuts = [move for move in result.moves if move.motion == "cut"]
    assert cuts[-2].end[0] == pytest.approx(6.0)
    assert cuts[-1].start[0] == pytest.approx(6.0)
    assert cuts[-1].end[0] == pytest.approx(6.5)
    assert cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert result.pass_levels_mm[-1] == pytest.approx(6.25)


def test_equal_id_endpoint_diameters_preserve_cylindrical_geometry():
    old = make_id_boring(target_bore_diameter_mm=12.0)
    same = make_id_boring(target_bore_diameter_mm=12.0, target_bore_diameter_rear_mm=12.0)
    assert same.moves == old.moves
    assert same.pass_levels_mm == old.pass_levels_mm
    assert same.estimated_time_seconds == pytest.approx(old.estimated_time_seconds)


def test_id_boring_preview_generates_connected_axial_cut_and_safe_approach():
    result = make_id_boring()
    assert result.name.startswith("Внутреннее растачивание ID")
    cuts = [move for move in result.moves if move.motion == "cut"]
    radial_cuts = [move for move in cuts if abs(move.end[0] - move.start[0]) > 1e-9]
    axial_cuts = [move for move in cuts if abs(move.end[0] - move.start[0]) <= 1e-9]
    assert len(cuts) == result.lane_count * 2 == 8
    assert len(radial_cuts) == len(axial_cuts) == result.lane_count
    assert tuple(move.start[0] for move in axial_cuts) == pytest.approx(result.pass_levels_mm)
    assert all(move.end[2] - move.start[2] == pytest.approx(30.0) for move in axial_cuts)
    assert all(move.start[2] == pytest.approx(0.0) for move in radial_cuts)
    assert tuple(sorted(result.pass_levels_mm)) == result.pass_levels_mm
    for previous, current in zip(result.moves, result.moves[1:]):
        assert previous.end == pytest.approx(current.start)
    assert result.moves[0].start[2] < 0 and result.moves[-1].end[2] < 0
    assert result.moves[0].motion == "rapid"
    assert result.moves[0].end[0] == pytest.approx(result.moves[0].start[0])
    assert result.moves[1].motion == "cut"
    assert result.moves[1].start[2] == pytest.approx(0.0)
    assert result.moves[1].end[0] > result.moves[1].start[0]
    assert result.moves[2].motion == "cut"
    # The insert tip and half-width of the boring bar must remain inside the
    # initial bore with a 0.5 mm radial margin during approach/retract.
    start_radius = result.moves[0].start[0] - cylindrical_stock().center[0]
    assert start_radius + 6.0 / 2.0 + 0.5 <= 8.0 / 2.0 + 1e-9



def test_id_boring_preview_adds_separate_finish_radial_and_axial_passes():
    result = make_id_boring(
        finish_allowance_mm=0.25,
        finish_feed_rate_mm_min=90.0,
    )
    cuts = [move for move in result.moves if move.motion == "cut"]
    radial_cuts = [move for move in cuts if abs(move.end[0] - move.start[0]) > 1e-9]
    axial_cuts = [move for move in cuts if abs(move.end[0] - move.start[0]) <= 1e-9]

    assert result.name.startswith("Внутреннее растачивание ID с чистовым проходом")
    assert result.lane_count == 5
    assert result.pass_levels_mm[-1] == pytest.approx(6.0)
    assert radial_cuts[-1].end[0] - radial_cuts[-2].end[0] == pytest.approx(0.25)
    assert radial_cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert axial_cuts[-1].feed_rate_mm_min == pytest.approx(90.0)
    assert axial_cuts[-1].start[0] == pytest.approx(6.0)
    assert axial_cuts[-1].end[2] - axial_cuts[-1].start[2] == pytest.approx(30.0)
    assert all(move.feed_rate_mm_min == pytest.approx(180.0) for move in cuts[:-2])
    assert any("чистовой проход" in warning for warning in result.warnings)
    assert result.estimated_time_seconds > 0


@pytest.mark.parametrize(
    ("finish_allowance_mm", "finish_feed_rate_mm_min", "message"),
    [
        (-0.1, 90.0, "неотрицательным"),
        (2.0, 90.0, "меньше радиальной глубины растачивания на обоих торцах"),
        (0.2, 3001.0, "превышает ограничение станка"),
        (0.2, 0.0, "Подача чистового прохода"),
        (0.2, float("nan"), "конечными числами"),
    ],
)
def test_id_boring_preview_rejects_invalid_finish_pass_parameters(
    finish_allowance_mm, finish_feed_rate_mm_min, message
):
    with pytest.raises(ValueError, match=message):
        make_id_boring(
            finish_allowance_mm=finish_allowance_mm,
            finish_feed_rate_mm_min=finish_feed_rate_mm_min,
        )


def test_id_boring_preview_respects_radial_step_and_caps_pass_count():
    result = make_id_boring(radial_depth_per_pass_mm=1.0)
    assert result.lane_count == 2
    assert result.pass_levels_mm == pytest.approx((5.0, 6.0))
    with pytest.raises(ValueError, match="Слишком много проходов"):
        make_id_boring(radial_depth_per_pass_mm=0.00001)

@pytest.mark.parametrize(("field", "value", "message"), [
    ("initial_bore_diameter_mm", 5.0, "слишком мало"),
    ("target_bore_diameter_mm", 7.0, "больше исходного"),
    ("target_bore_diameter_mm", 30.0, "толщина стенки"),
    ("bore_depth_mm", 50.0, "превышает длину"),
    ("feed_rate_mm_min", 3001.0, "превышает ограничение"),
    ("initial_bore_diameter_mm", math.nan, "конечными числами"),
    ("initial_bore_diameter_mm", 10**400, "конечными числами"),
    ("radial_depth_per_pass_mm", 0.0, "больше нуля"),
    ("radial_depth_per_pass_mm", math.nan, "конечными числами"),
])
def test_id_boring_preview_rejects_unsafe_dimensions_and_limits(field, value, message):
    with pytest.raises(ValueError, match=message):
        make_id_boring(**{field: value})


def make_od_groove(**overrides):
    stock = cylindrical_stock()
    options = dict(
        target_diameter_mm=stock.dimensions[0] - 2.0 * stock.allowance + 1.0,
        groove_start_from_front_mm=5.0,
        groove_width_mm=3.0,
        radial_depth_per_pass_mm=0.75,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    options.update(overrides)
    from zentrix_cam.turning_operations import generate_od_grooving_preview
    return generate_od_grooving_preview(stock, **options)


def test_od_grooving_preview_creates_connected_radial_plunge_passes():
    stock = cylindrical_stock()
    result = make_od_groove()

    assert result.name.startswith("Наружная радиальная канавка")
    assert result.lane_count == len(result.pass_levels_mm) == 2
    stock_radius = stock.dimensions[0] / 2.0
    assert result.pass_levels_mm == pytest.approx((stock_radius - 0.75, stock_radius - 1.5))
    cuts = [move for move in result.moves if move.motion == "cut"]
    assert len(cuts) == 2
    assert all(move.start[0] > move.end[0] for move in cuts)
    groove_center = stock.model_bounds[4] + 5.0 + 1.5
    assert all(move.start[2] == pytest.approx(groove_center) for move in cuts)
    assert all(move.end[2] == pytest.approx(groove_center) for move in cuts)
    assert result.moves[0].start[2] < 0
    assert result.moves[-1].end[2] < 0
    assert result.estimated_time_seconds > 0
    for previous, current in zip(result.moves, result.moves[1:]):
        assert previous.end == pytest.approx(current.start)
    assert any("ширина канавки задаётся вручную" in warning.lower() for warning in result.warnings)
    assert any("может вывести одну наружную канавку циклом G75" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("target_diameter_mm", True, "числовыми значениями"),
        ("groove_start_from_front_mm", -0.1, "не может быть отрицательным"),
        ("groove_width_mm", 0.0, "ширина канавки должна быть положительной"),
        ("groove_width_mm", math.nan, "конечными числами"),
        ("groove_start_from_front_mm", 40.0, "выходит за длину"),
        ("target_diameter_mm", 18.0, "защитную границу"),
        ("feed_rate_mm_min", 3001.0, "превышает ограничение станка"),
        ("radial_depth_per_pass_mm", 0.0, "должны быть больше нуля"),
    ],
)
def test_od_grooving_preview_rejects_invalid_or_unsafe_parameters(field, value, message):
    with pytest.raises(ValueError, match=message):
        make_od_groove(**{field: value})




def test_od_grooving_preview_generates_multiple_separate_axial_positions():
    stock = cylindrical_stock()
    result = make_od_groove(groove_count=3, groove_pitch_mm=9.0)

    cuts = [move for move in result.moves if move.motion == "cut"]
    expected_centres = (
        stock.model_bounds[4] + 6.5,
        stock.model_bounds[4] + 15.5,
        stock.model_bounds[4] + 24.5,
    )
    assert result.name.startswith("Наружные радиальные канавки")
    assert result.lane_count == 6
    assert len(cuts) == 6
    assert sorted({round(move.start[2], 6) for move in cuts}) == pytest.approx(expected_centres)
    assert all(previous.end == pytest.approx(current.start)
               for previous, current in zip(result.moves, result.moves[1:]))
    assert any("канавок: 3" in warning for warning in result.warnings)


def test_od_grooving_preview_rejects_overlapping_or_out_of_length_patterns():
    with pytest.raises(ValueError, match="между центрами канавок"):
        make_od_groove(groove_count=3, groove_pitch_mm=3.0)
    with pytest.raises(ValueError, match="Последняя канавка выходит"):
        make_od_groove(groove_start_from_front_mm=35.0, groove_count=2, groove_pitch_mm=5.0)
    with pytest.raises(ValueError, match="Количество канавок"):
        make_od_groove(groove_count=51)


def test_external_metric_thread_preview_creates_axial_passes_and_validates_geometry():
    stock = threading_stock()
    result = generate_od_threading_preview(
        stock, major_diameter_mm=20.0, thread_pitch_mm=1.5, thread_length_mm=20.0,
        radial_depth_per_pass_mm=0.5, thread_min_cut_depth_mm=0.05, finishing_passes=2,
        feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    cuts = [move for move in result.moves if move.motion == "cut"]
    expected_root = 10.0 - 0.613435 * 1.5
    assert result.name.startswith("Наружная метрическая резьба")
    assert result.lane_count == len(cuts) == 3
    assert cuts[0].start[0] == pytest.approx(10.0)
    assert cuts[1].start[0] == pytest.approx(9.5)
    assert cuts[-1].start[0] == pytest.approx(expected_root)
    assert cuts[0].feed_rate_mm_min == pytest.approx(180.0)
    assert all(move.feed_rate_mm_min == pytest.approx(1350.0) for move in cuts[1:])
    assert result.estimated_time_seconds > 0
    assert any("0.613435" in warning for warning in result.warnings)
    assert any("винтовую траекторию" in warning for warning in result.warnings)
    for before, after in zip(result.moves, result.moves[1:]):
        assert before.end == pytest.approx(after.start)
    for move in result.moves:
        assert sum(abs(move.end[i] - move.start[i]) > 1e-9 for i in range(3)) <= 1


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("major_diameter_mm", 21.0, "совпадать с наружным диаметром CAD"),
        ("thread_pitch_mm", 20.0, "слишком велик"),
        ("thread_length_mm", 41.0, "выходит за осевую длину"),
        ("thread_min_cut_depth_mm", 0.6, "не может превышать первый проход"),
        ("thread_pitch_mm", 4.0, "Подача резьбы"),
    ],
)
def test_external_metric_thread_preview_rejects_invalid_dimensions_and_feeds(field, value, message):
    options = dict(
        major_diameter_mm=20.0, thread_pitch_mm=1.5, thread_length_mm=20.0,
        radial_depth_per_pass_mm=0.5, thread_min_cut_depth_mm=0.05, finishing_passes=2,
        feed_rate_mm_min=180.0, rapid_rate_mm_min=6000.0, safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0, spindle_rpm=900, max_spindle_rpm=4000,
    )
    options[field] = value
    with pytest.raises(ValueError, match=message):
        generate_od_threading_preview(threading_stock(), **options)


def make_od_parting(**overrides):
    options = {
        "parting_start_from_front_mm": 5.0,
        "parting_width_mm": 2.0,
        "radial_depth_per_pass_mm": 2.5,
        "feed_rate_mm_min": 180.0,
        "rapid_rate_mm_min": 6000.0,
        "safe_clearance_mm": 5.0,
        "max_feed_mm_min": 3000.0,
        "spindle_rpm": 900,
        "max_spindle_rpm": 4000,
    }
    options.update(overrides)
    return generate_od_parting_preview(cylindrical_stock(), **options)


def test_od_parting_preview_generates_radial_passes_to_centreline():
    stock = cylindrical_stock()
    result = make_od_parting()
    stock_radius = stock.dimensions[0] / 2.0
    cut_center_z = stock.model_bounds[4] + 6.0
    cuts = [move for move in result.moves if move.motion == "cut"]

    assert result.name.startswith("Наружная отрезка")
    assert result.lane_count == len(result.pass_levels_mm) == len(cuts)
    assert result.pass_levels_mm[-1] == pytest.approx(0.0)
    assert len(cuts) == result.lane_count
    assert all(move.start[0] == pytest.approx(stock.center[0] + stock_radius) for move in cuts)
    assert cuts[-1].end[0] == pytest.approx(stock.center[0])
    assert all(move.start[2] == pytest.approx(cut_center_z) for move in cuts)
    assert all(move.end[2] == pytest.approx(cut_center_z) for move in cuts)
    assert result.moves[0].start[2] < stock.model_bounds[4]
    assert result.moves[-1].end[2] < stock.model_bounds[4]
    assert result.estimated_time_seconds > 0
    assert all(before.end == pytest.approx(after.start) for before, after in zip(result.moves, result.moves[1:]))
    assert any("preview-only" in warning for warning in result.warnings)
    assert any("отдельное тело" in warning for warning in result.warnings)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("parting_start_from_front_mm", -0.1, "не может быть отрицательным"),
        ("parting_width_mm", 0.0, "(?i)ширина отрезного инструмента"),
        ("parting_start_from_front_mm", 39.0, "выходит за длину CAD-модели"),
        ("radial_depth_per_pass_mm", 0.0, "должны быть больше нуля"),
        ("feed_rate_mm_min", 3001.0, "превышает ограничение станка"),
        ("spindle_rpm", 4001, "Обороты превышают ограничение"),
    ],
)
def test_od_parting_preview_rejects_invalid_axial_and_cutting_parameters(field, value, message):
    with pytest.raises(ValueError, match=message):
        make_od_parting(**{field: value})


def test_od_taper_preview_generates_parallel_connected_multi_pass_profiles():
    stock = cylindrical_stock()
    result = generate_od_roughing_preview(
        stock,
        target_diameter_mm=30.0,
        target_diameter_rear_mm=31.0,
        radial_depth_per_pass_mm=0.4,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    cuts = [move for move in result.moves if move.motion == "cut"]
    stock_radius = stock.dimensions[0] / 2.0
    assert result.name.startswith("Наружное коническое точение OD")
    assert result.lane_count == len(cuts) >= 2
    assert result.pass_levels_mm[-1] == pytest.approx(15.25)
    assert all(move.end[0] > move.start[0] for move in cuts)
    assert all(move.end[2] > move.start[2] for move in cuts)
    assert all(move.start[2] == pytest.approx(stock.bounds[4]) for move in cuts)
    assert all(move.end[2] == pytest.approx(stock.bounds[5]) for move in cuts)
    front_depths = [stock_radius - (move.start[0] - stock.center[0]) for move in cuts]
    rear_depths = [stock_radius - (move.end[0] - stock.center[0]) for move in cuts]
    front_increments = [front_depths[0], *(b - a for a, b in zip(front_depths, front_depths[1:]))]
    rear_increments = [rear_depths[0], *(b - a for a, b in zip(rear_depths, rear_depths[1:]))]
    assert all(0 < depth <= 0.4 + 1e-9 for depth in front_increments)
    assert all(0 < depth <= 0.4 + 1e-9 for depth in rear_increments)
    assert any("диагональные XZ" in warning and "NC-экспорт" in warning for warning in result.warnings)
    assert all(a.end == pytest.approx(b.start) for a, b in zip(result.moves, result.moves[1:]))


def test_od_taper_preview_finishing_pass_uses_both_endpoint_diameters_and_finish_feed():
    stock = cylindrical_stock()
    result = generate_od_roughing_preview(
        stock,
        target_diameter_mm=30.0,
        target_diameter_rear_mm=31.0,
        radial_depth_per_pass_mm=0.4,
        finish_allowance_mm=0.2,
        finish_feed_rate_mm_min=90.0,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    cuts = [move for move in result.moves if move.motion == "cut"]
    finish = cuts[-1]
    assert finish.start[0] - stock.center[0] == pytest.approx(15.0)
    assert finish.end[0] - stock.center[0] == pytest.approx(15.5)
    assert finish.feed_rate_mm_min == pytest.approx(90.0)
    assert all(move.feed_rate_mm_min == pytest.approx(180.0) for move in cuts[:-1])
    assert result.pass_levels_mm[-1] == pytest.approx(15.25)
    assert "чистовым проходом" in result.name


def test_od_preview_equal_endpoint_diameters_matches_legacy_straight_geometry():
    stock = cylindrical_stock()
    options = dict(
        target_diameter_mm=30.0,
        radial_depth_per_pass_mm=0.4,
        feed_rate_mm_min=180.0,
        rapid_rate_mm_min=6000.0,
        safe_clearance_mm=5.0,
        max_feed_mm_min=3000.0,
        spindle_rpm=900,
        max_spindle_rpm=4000,
    )
    legacy = generate_od_roughing_preview(stock, **options)
    explicit_straight = generate_od_roughing_preview(
        stock, target_diameter_rear_mm=30.0, **options,
    )
    assert explicit_straight.moves == legacy.moves
    assert explicit_straight.pass_levels_mm == legacy.pass_levels_mm
    assert explicit_straight.estimated_time_seconds == pytest.approx(legacy.estimated_time_seconds)
    assert explicit_straight.lane_count == legacy.lane_count


@pytest.mark.parametrize(
    ("rear_diameter", "message"),
    [
        (True, "числовыми значениями"),
        (float("nan"), "конечными числами"),
        (20.0, "защитной границы"),
        (40.0, "Чистовые диаметры"),
    ],
)
def test_od_taper_preview_rejects_invalid_rear_diameter(rear_diameter, message):
    with pytest.raises(ValueError, match=message):
        make_preview(target_diameter_rear_mm=rear_diameter)
