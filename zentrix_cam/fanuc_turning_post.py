"""Restricted FANUC 2-axis turning NC preview for OD, facing, ID, G75 and generic G76 threading."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FanucTurningPostConfig:
    operation_mode: str = "turning_od"
    program_number: int = 1000
    tool_number: int = 1
    geometry_offset_number: int = 1
    spindle_rpm: int = 1000
    work_offset: str = "G54"
    initial_bore_diameter_mm: float | None = None
    groove_start_from_front_mm: float | None = None
    groove_width_mm: float | None = None
    groove_count: int = 1
    groove_pitch_mm: float | None = None
    grooving_insert_width_mm: float | None = None
    g75_input_increment_mm: float | None = None
    g75_return_mm: float = 0.5
    thread_major_diameter_mm: float | None = None
    thread_pitch_mm: float | None = None
    thread_length_mm: float | None = None
    thread_min_cut_depth_mm: float = 0.05
    g76_input_increment_mm: float | None = None
    thread_finishing_passes: int = 2
    taper_start_diameter_mm: float | None = None
    taper_end_diameter_mm: float | None = None
    parting_position_from_front_mm: float | None = None
    parting_width_mm: float | None = None
    parting_insert_width_mm: float | None = None
    parting_insert_shape: str | None = None


def _fmt(value: float) -> str:
    text = f"{float(value):.3f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _finite_point(point, label: str) -> tuple[float, float, float]:
    try:
        raw_values = tuple(point)
    except (OverflowError, TypeError):
        raise ValueError(f"{label}: координаты должны быть числовыми.") from None
    if len(raw_values) != 3:
        raise ValueError(f"{label}: нужны три конечные координаты X/Y/Z.")
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        for value in raw_values
    ):
        raise ValueError(f"{label}: координаты должны быть числовыми.")
    try:
        values = tuple(float(value) for value in raw_values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label}: координаты должны быть числовыми.") from None
    if not all(math.isfinite(value) for value in values):
        raise ValueError(f"{label}: нужны три конечные координаты X/Y/Z.")
    return values



def _generate_fanuc_threading_preview(toolpath, machine, stock, wcs_origin, config) -> str:
    """Emit a constrained generic two-block G76 preview for an external ISO thread."""
    if getattr(machine, "machine_id", None) != "lathe" or getattr(stock, "kind", None) != "cylinder":
        raise ValueError("Для G76 нужны токарный станок и цилиндрическая заготовка.")
    if not getattr(toolpath, "moves", None):
        raise ValueError("Траектория наружной резьбы пуста.")
    if not 1 <= config.program_number <= 9999 or not 1 <= config.tool_number <= 99 or not 1 <= config.geometry_offset_number <= 99:
        raise ValueError("Номер программы, инструмента или корректора вне диапазона.")
    if not isinstance(config.spindle_rpm, int) or isinstance(config.spindle_rpm, bool) or not 1 <= config.spindle_rpm <= machine.max_spindle_rpm:
        raise ValueError("Обороты G76 превышают ограничение токарного станка.")
    if config.work_offset != "G54":
        raise ValueError("Текущая конфигурация токарного поста поддерживает только G54.")
    raw = (config.thread_major_diameter_mm, config.thread_pitch_mm,
           config.thread_length_mm, config.thread_min_cut_depth_mm,
           config.g76_input_increment_mm)
    if any(v is None or isinstance(v, bool) or not isinstance(v, (int, float)) for v in raw):
        raise ValueError("Для G76 задайте диаметр, шаг, длину, минимальную глубину и шаг ввода CNC.")
    try:
        major, pitch, length, min_depth, increment = (float(v) for v in raw)
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        allowance = float(stock.allowance)
        zmin, zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        origin = _finite_point(wcs_origin, "WCS")
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Не удалось прочитать параметры G76 или геометрию заготовки.") from None
    if not all(math.isfinite(v) for v in (major, pitch, length, min_depth, increment, stock_radius, center_x, center_y, allowance, zmin, zmax)):
        raise ValueError("Параметры G76 должны быть конечными числами.")
    if min(major, pitch, length, min_depth, increment) <= 0 or allowance < 0 or zmax <= zmin:
        raise ValueError("Размеры G76 должны быть положительными.")
    if increment not in (0.001, 0.0001, 0.01):
        raise ValueError("Для G76 выберите шаг ввода CNC: 0.001, 0.0001 или 0.01 мм.")
    if isinstance(config.thread_finishing_passes, bool) or not isinstance(config.thread_finishing_passes, int) or not 0 <= config.thread_finishing_passes <= 9:
        raise ValueError("Число чистовых проходов G76 должно быть целым числом от 0 до 9.")
    if abs(major / 2.0 - (stock_radius - allowance)) > 0.001:
        raise ValueError("Номинальный диаметр резьбы должен совпадать с наружным диаметром CAD-модели.")
    if length > zmax - zmin + 1e-9:
        raise ValueError("Длина G76 выходит за осевую длину CAD-модели.")
    if abs(origin[0] - center_x) > 1e-6 or abs(origin[1] - center_y) > 1e-6:
        raise ValueError("Для G76 X0/Y0 WCS должны совпадать с осью шпинделя.")
    try:
        first_depth = float(toolpath.stepover_mm)
    except (AttributeError, OverflowError, TypeError, ValueError):
        raise ValueError("Не удалось определить первый радиальный проход G76.") from None
    total_depth = 0.613435 * pitch
    root_diameter = major - 2.0 * total_depth
    if root_diameter <= 0 or not math.isfinite(first_depth) or first_depth <= 0 or first_depth > total_depth + 1e-9:
        raise ValueError("Глубина резьбы или первый проход G76 некорректны.")
    if min_depth > first_depth + 1e-9:
        raise ValueError("Минимальная глубина G76 не может превышать первый проход.")
    thread_feed = pitch * config.spindle_rpm
    if thread_feed > machine.max_feed_mm_min:
        raise ValueError("Подача резьбы pitch × RPM превышает ограничение токарного станка.")
    p_value, q_min, q_first = (round(v / increment) for v in (total_depth, min_depth, first_depth))
    if min(p_value, q_min, q_first) < 1 or max(p_value, q_min, q_first) > 999999999:
        raise ValueError("Глубины P/Q G76 не представимы в выбранном шаге ввода CNC.")
    if any(abs(v - q * increment) > increment / 2.0 + 1e-9
           for v, q in ((total_depth, p_value), (min_depth, q_min), (first_depth, q_first))):
        raise ValueError("Глубины G76 не представимы в выбранном шаге ввода CNC.")
    moves = list(toolpath.moves)
    for previous, current in zip(moves, moves[1:]):
        if math.dist(_finite_point(previous.end, "Конец движения"), _finite_point(current.start, "Начало движения")) > 1e-6:
            raise ValueError("Траектория G76 содержит разрыв.")
    cut_moves = [m for m in moves if m.motion == "cut"]
    if len(cut_moves) < 2:
        raise ValueError("В траектории G76 отсутствует предварительный проход или резьбовые проходы.")
    safe_z = float(cut_moves[0].start[2])
    expected_end = zmin + length
    if safe_z >= zmin or any(
        abs(float(m.start[1]) - center_y) > 1e-6
        or abs(float(m.end[1]) - center_y) > 1e-6
        or abs(float(m.start[2]) - safe_z) > 1e-5
        or abs(float(m.end[2]) - expected_end) > 1e-5
        or abs(float(m.start[0]) - float(m.end[0])) > 1e-6
        or float(m.end[2]) <= float(m.start[2])
        for m in cut_moves
    ):
        raise ValueError("Проходы G76 должны быть осевыми и совпадать с заданной длиной резьбы.")
    major_radius = major / 2.0
    if abs(float(cut_moves[0].start[0]) - center_x - major_radius) > 0.001:
        raise ValueError("Первый проход должен подготовить номинальный наружный диаметр резьбы.")
    radii = [float(m.start[0]) - center_x for m in cut_moves]
    if any(radii[i] >= radii[i-1] - 1e-6 for i in range(1, len(radii))):
        raise ValueError("Радиальные уровни резьбы должны последовательно уменьшаться.")
    if abs(radii[-1] - (major_radius - total_depth)) > 0.001:
        raise ValueError("Последний проход траектории не достигает расчётного диаметра впадин.")
    if any(
        not math.isfinite(float(move.feed_rate_mm_min))
        or float(move.feed_rate_mm_min) <= 0
        or float(move.feed_rate_mm_min) > machine.max_feed_mm_min
        for move in cut_moves
    ):
        raise ValueError("Подача прохода резьбы превышает ограничение токарного станка.")
    if any(abs(float(move.feed_rate_mm_min) - thread_feed) > 1e-6 for move in cut_moves[1:]):
        raise ValueError("Осевые проходы резьбы должны использовать подачу pitch × RPM.")
    for m in moves:
        start, end = _finite_point(m.start, "Начало движения"), _finite_point(m.end, "Конец движения")
        if sum(abs(start[i] - end[i]) > 1e-6 for i in range(3)) > 1:
            raise ValueError("Траектория G76 содержит диагональное движение.")
    clearance_diameter = 2.0 * (stock_radius + 5.0)
    entry_z, end_z = safe_z - origin[2], expected_end - origin[2]
    lines = [
        "%", f"O{config.program_number:04d}",
        "(ZENTRIX CAM - GENERIC FANUC TWO-BLOCK G76 THREADING PREVIEW)",
        "(ISO METRIC EXTERNAL THREAD 60 DEG - NOT MACHINE VERIFIED)",
        "(P/Q ASSUME RADIAL INCREMENTS IN THE EXPLICITLY SELECTED INPUT UNIT)",
        "(CHECK G76 FORMAT, P/Q UNITS, LEAD-IN, PULL-OUT AND TOOL ORIENTATION)",
        "G21 G18 G90 G40 G80 G98", config.work_offset,
        f"G50 S{int(machine.max_spindle_rpm)}",
        f"T{config.tool_number:02d}{config.geometry_offset_number:02d}",
        "(VERIFY THREADING INSERT AND GEOMETRY OFFSET BEFORE CONTINUING)",
        "M00", f"G97 S{config.spindle_rpm} M03",
        f"G00 X{_fmt(clearance_diameter)}", f"G00 Z{_fmt(entry_z)}",
        f"G00 X{_fmt(major)}",
        f"G01 Z{_fmt(end_z)} F{_fmt(float(cut_moves[0].feed_rate_mm_min))}",
        f"G00 X{_fmt(clearance_diameter)}", f"G00 Z{_fmt(entry_z)}",
        f"G00 X{_fmt(major)}",
        f"(G76 INPUT UNIT {_fmt(increment)} MM; RADIAL P/Q ASSUMPTION)",
        f"G76 P{config.thread_finishing_passes:02d}0060 Q{q_min} R0",
        f"G76 X{_fmt(root_diameter)} Z{_fmt(end_z)} R0 P{p_value} Q{q_first} F{_fmt(pitch)}",
        f"G00 X{_fmt(clearance_diameter)}", "M05", "M30", "%",
    ]
    return "\n".join(lines) + "\n"


def generate_fanuc_turning_program(
    toolpath,
    machine,
    stock,
    wcs_origin,
    config: FanucTurningPostConfig = FanucTurningPostConfig(),
) -> str:
    """Generate a guarded, generic FANUC lathe preview for one OD operation.

    The neutral preview stores X as radius from the spindle centreline. The post
    converts X to diameter. Only axis-aligned moves and the guarded diagonal
    X/Z taper cut are accepted.
    """
    if getattr(config, "operation_mode", None) == "turning_threading":
        return _generate_fanuc_threading_preview(toolpath, machine, stock, wcs_origin, config)
    if getattr(machine, "machine_id", None) != "lathe":
        raise ValueError("Токарный FANUC preview требует профиль токарного станка.")
    if getattr(stock, "kind", None) != "cylinder":
        raise ValueError("Для токарного FANUC preview нужна цилиндрическая заготовка.")
    if not getattr(toolpath, "moves", None):
        raise ValueError("Траектория точения пуста.")
    if not isinstance(config.operation_mode, str) or config.operation_mode not in {
        "turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_taper", "turning_parting",
    }:
        raise ValueError(
            "Токарный пост поддерживает OD, торцевание, ограниченное ID-растачивание "
            "наружные канавки G75, коническое точение и отрезку до X0."
        )
    initial_bore_radius = None
    taper_start_radius = None
    taper_end_radius = None
    taper_model_zmin = None
    taper_model_zmax = None
    taper_cut_offsets = []
    groove_centers_z = ()
    groove_count = 1
    groove_pitch = None
    g75_p_value = None
    g75_cut_groups = ()
    parting_center_z = None
    if config.operation_mode == "turning_grooving":
        groove_values = (
            config.groove_start_from_front_mm,
            config.groove_width_mm,
            config.grooving_insert_width_mm,
            config.g75_input_increment_mm,
            config.g75_return_mm,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            for value in groove_values
        ):
            raise ValueError(
                "Для G75 задайте отступ, ширину канавки, ширину пластины, "
                "шаг ввода оси CNC для P и отвод R(e)."
            )
        try:
            groove_start, groove_width, insert_width, input_increment, g75_return = (
                float(value) for value in groove_values
            )
        except (OverflowError, TypeError, ValueError):
            raise ValueError("Параметры G75 должны быть конечными числами.") from None
        if not all(math.isfinite(value) for value in (
            groove_start, groove_width, insert_width, input_increment, g75_return,
        )):
            raise ValueError("Параметры G75 должны быть конечными числами.")
        if groove_start < 0 or groove_width <= 0 or insert_width <= 0:
            raise ValueError("Отступ G75 должен быть неотрицательным, ширина канавки и пластины — положительной.")
        if not math.isclose(groove_width, insert_width, rel_tol=0.0, abs_tol=0.001):
            raise ValueError(
                "Ширина канавки не совпадает с режущей шириной выбранной GROOVING-пластины."
            )
        if not any(math.isclose(input_increment, allowed, rel_tol=0.0, abs_tol=1e-12)
                   for allowed in (0.0001, 0.001, 0.01)):
            raise ValueError(
                "Для G75 выберите поддерживаемый шаг ввода X оси CNC: "
                "0.0001, 0.001 или 0.01 мм."
            )
        if not 0 < g75_return <= 10.0:
            raise ValueError("Отвод G75 R(e) должен быть в диапазоне 0–10 мм.")
        groove_count = config.groove_count
        if (
            isinstance(groove_count, bool)
            or not isinstance(groove_count, int)
            or not 1 <= groove_count <= 50
        ):
            raise ValueError("Количество позиций G75 должно быть целым числом от 1 до 50.")
        raw_pitch = config.groove_pitch_mm
        if raw_pitch is None:
            if groove_count > 1:
                raise ValueError("Для нескольких позиций G75 задайте межцентровый шаг.")
            groove_pitch = groove_width
        else:
            if isinstance(raw_pitch, bool) or not isinstance(raw_pitch, (int, float)):
                raise ValueError("Межцентровый шаг G75 должен быть конечным числом.")
            try:
                groove_pitch = float(raw_pitch)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("Межцентровый шаг G75 должен быть конечным числом.") from None
            if not math.isfinite(groove_pitch) or groove_pitch <= 0:
                raise ValueError("Межцентровый шаг G75 должен быть положительным конечным числом.")
        if groove_count > 1 and groove_pitch <= groove_width + 1e-6:
            raise ValueError("Межцентровый шаг G75 должен быть больше ширины канавки.")
    if config.operation_mode == "turning_taper":
        try:
            stock_radius = float(stock.dimensions[0]) / 2.0
        except (OverflowError, TypeError, ValueError, IndexError):
            raise ValueError("Не удалось определить радиус цилиндрической заготовки для конуса.") from None
        if not math.isfinite(stock_radius) or stock_radius <= 0:
            raise ValueError("Радиус цилиндрической заготовки для конуса должен быть положительным.")
        raw_taper = (config.taper_start_diameter_mm, config.taper_end_diameter_mm)
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in raw_taper):
            raise ValueError("Для конического точения задайте начальный и конечный диаметры.")
        try:
            taper_start_diameter, taper_end_diameter = (float(v) for v in raw_taper)
            taper_model_zmin, taper_model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
            allowance = float(stock.allowance)
        except (OverflowError, TypeError, ValueError, IndexError):
            raise ValueError("Параметры конического точения или CAD-границы некорректны.") from None
        if not all(math.isfinite(v) for v in (taper_start_diameter, taper_end_diameter, taper_model_zmin, taper_model_zmax, allowance)):
            raise ValueError("Параметры конического точения должны быть конечными числами.")
        if min(taper_start_diameter, taper_end_diameter) <= 0 or allowance < 0 or taper_model_zmax <= taper_model_zmin:
            raise ValueError("Диаметры конуса и осевая длина CAD-модели должны быть положительными.")
        taper_start_radius = taper_start_diameter / 2.0
        taper_end_radius = taper_end_diameter / 2.0
        protected_radius = stock_radius - allowance + 0.5
        if (
            math.isclose(taper_start_radius, taper_end_radius, rel_tol=0.0, abs_tol=1e-6)
            or min(taper_start_radius, taper_end_radius) < protected_radius - 1e-6
            or max(taper_start_radius, taper_end_radius) >= stock_radius - 1e-6
        ):
            raise ValueError("Диаметры конуса пересекают защитный слой CAD-модели или не снимают материал.")
    if config.operation_mode == "turning_parting":
        parting_values = (
            config.parting_position_from_front_mm,
            config.parting_width_mm,
            config.parting_insert_width_mm,
        )
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in parting_values):
            raise ValueError("Для отрезки задайте положение, ширину прорези и ширину PARTING-пластины.")
        try:
            parting_position, parting_width, parting_insert_width = (float(v) for v in parting_values)
            parting_model_zmin = float(stock.model_bounds[4])
            parting_model_zmax = float(stock.model_bounds[5])
        except (OverflowError, TypeError, ValueError, IndexError):
            raise ValueError("Параметры отрезки или CAD-границы некорректны.") from None
        if config.parting_insert_shape != "PARTING":
            raise ValueError("Для постпроцессора отрезки требуется отдельная пластина PARTING.")
        if not all(math.isfinite(v) for v in (
            parting_position, parting_width, parting_insert_width,
            parting_model_zmin, parting_model_zmax,
        )):
            raise ValueError("Параметры отрезки должны быть конечными числами.")
        if parting_position < 0 or min(parting_width, parting_insert_width) <= 0 or parting_model_zmax <= parting_model_zmin:
            raise ValueError("Положение отрезки и ширина пластины должны быть положительными.")
        if not math.isclose(parting_width, parting_insert_width, rel_tol=0.0, abs_tol=0.001):
            raise ValueError("Ширина прорези не совпадает с режущей шириной PARTING-пластины.")
        if (
            parting_position < parting_width / 2.0 - 1e-9
            or parting_position + parting_width / 2.0 > parting_model_zmax - parting_model_zmin + 1e-9
        ):
            raise ValueError("Полоса отрезки выходит за CAD-торцы.")
        parting_center_z = parting_model_zmin + parting_position
    if config.operation_mode == "turning_id":
        bore_diameter = config.initial_bore_diameter_mm
        if isinstance(bore_diameter, bool) or not isinstance(bore_diameter, (int, float)):
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            )
        try:
            bore_diameter_value = float(bore_diameter)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            ) from None
        if not math.isfinite(bore_diameter_value) or bore_diameter_value <= 0:
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            )
        initial_bore_radius = bore_diameter_value / 2.0
    if config.work_offset != "G54":
        raise ValueError("В первой версии токарного поста разрешена только G54.")

    integer_fields = (
        ("program_number", config.program_number, 1, 9999),
        ("tool_number", config.tool_number, 1, 99),
        ("geometry_offset_number", config.geometry_offset_number, 1, 99),
        ("spindle_rpm", config.spindle_rpm, 1, int(machine.max_spindle_rpm)),
    )
    for name, value, minimum, maximum in integer_fields:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{name}: требуется целое число.")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name}: допустимый диапазон {minimum}–{maximum}.")

    try:
        center_x = float(stock.center[0])
        center_y = float(stock.center[1])
        stock_radius = float(stock.dimensions[0]) / 2.0
        zmin, zmax = float(stock.bounds[4]), float(stock.bounds[5])
        origin = _finite_point(wcs_origin, "WCS")
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Не удалось прочитать геометрию заготовки или WCS.") from None
    if not all(math.isfinite(v) for v in (center_x, center_y, stock_radius, zmin, zmax)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin:
        raise ValueError("Размеры цилиндрической заготовки некорректны.")
    if abs(origin[0] - center_x) > 1e-6 or abs(origin[1] - center_y) > 1e-6:
        raise ValueError("Для токарной программы X0/Y0 WCS должны совпадать с осью шпинделя.")
    if config.operation_mode == "turning_grooving":
        try:
            model_zmin = float(stock.model_bounds[4])
            model_zmax = float(stock.model_bounds[5])
            allowance = float(stock.allowance)
        except (OverflowError, TypeError, ValueError, IndexError):
            raise ValueError("Не удалось прочитать CAD-границы для G75.") from None
        if not all(math.isfinite(value) for value in (model_zmin, model_zmax, allowance)):
            raise ValueError("CAD-границы для G75 содержат некорректные значения.")
        if model_zmax <= model_zmin or allowance < 0:
            raise ValueError("CAD-границы для G75 некорректны.")
        final_groove_end = (
            config.groove_start_from_front_mm
            + config.groove_width_mm
            + (groove_count - 1) * groove_pitch
        )
        if final_groove_end > model_zmax - model_zmin + 1e-9:
            raise ValueError("Одна из полос G75 выходит за осевую длину CAD-модели.")
        groove_centers_z = tuple(
            model_zmin + config.groove_start_from_front_mm
            + index * groove_pitch + config.groove_width_mm / 2.0
            for index in range(groove_count)
        )

    moves = list(toolpath.moves)
    points = []
    for index, move in enumerate(moves, start=1):
        start = _finite_point(move.start, f"Движение {index}, начало")
        end = _finite_point(move.end, f"Движение {index}, конец")
        if index > 1 and math.dist(points[-1], start) > 1e-6:
            raise ValueError(f"Движение {index}: траектория содержит разрыв.")
        if abs(start[1] - center_y) > 1e-6 or abs(end[1] - center_y) > 1e-6:
            raise ValueError("Токарный пост поддерживает только траекторию в плоскости XZ.")
        start_radius, end_radius = start[0] - center_x, end[0] - center_x
        if start_radius < -1e-6 or end_radius < -1e-6:
            raise ValueError("Траектория не должна пересекать ось вращения.")
        if config.operation_mode != "turning_parting" and (start_radius <= 1e-6 or end_radius <= 1e-6):
            raise ValueError("Только отдельная операция отрезки может завершаться на оси X0.")
        dx = abs(end[0] - start[0])
        dy = abs(end[1] - start[1])
        dz = abs(end[2] - start[2])
        if dy > 1e-6 or (
            dx > 1e-6 and dz > 1e-6
            and not (config.operation_mode == "turning_taper" and move.motion == "cut")
        ):
            raise ValueError("Разрешены только отдельные осевые перемещения X или проверенный диагональный рез X/Z для конуса.")
        if move.motion == "rapid":
            if dx <= 1e-6 and dz <= 1e-6:
                raise ValueError(f"Движение {index}: пустой быстрый ход.")
            if config.operation_mode == "turning_od":
                if dx > 1e-6 and not (
                    end[2] <= zmin + 1e-6 or end[2] >= zmax - 1e-6
                ):
                    raise ValueError("OD-быстрый радиальный ход разрешён только за торцами заготовки.")
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("OD-быстрый осевой ход внутри наружного габарита заготовки запрещён.")
            elif config.operation_mode == "turning_facing":
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("Быстрый осевой ход торцевания должен проходить снаружи заготовки.")
            elif config.operation_mode == "turning_taper":
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("Быстрый осевой ход конического точения должен оставаться снаружи заготовки.")
                if dx > 1e-6 and min(
                    abs(start[2] - taper_model_zmin), abs(start[2] - taper_model_zmax),
                    abs(end[2] - taper_model_zmin), abs(end[2] - taper_model_zmax),
                ) > 1e-6:
                    raise ValueError("Радиальный быстрый отвод конуса разрешён только на торцах CAD-модели.")
            elif config.operation_mode == "turning_parting":
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("Быстрый осевой подход отрезки должен идти только снаружи заготовки.")
                if dx > 1e-6:
                    previous_move = moves[index - 2] if index > 1 else None
                    retracts_after_cut = (
                        previous_move is not None
                        and previous_move.motion == "cut"
                        and abs(float(previous_move.start[2]) - parting_center_z) <= 1e-6
                        and abs(float(previous_move.end[2]) - parting_center_z) <= 1e-6
                        and abs(float(previous_move.end[0]) - center_x) <= 1e-6
                        and abs(start[0] - center_x) <= 1e-6
                        and end_radius >= stock_radius - 1e-6
                        and abs(start[2] - parting_center_z) <= 1e-6
                        and abs(end[2] - parting_center_z) <= 1e-6
                    )
                    approaches_stock_surface = (
                        min(start_radius, end_radius) >= stock_radius - 1e-6
                        and abs(start[2] - parting_center_z) <= 1e-6
                        and abs(end[2] - parting_center_z) <= 1e-6
                    )
                    if not (retracts_after_cut or approaches_stock_surface):
                        raise ValueError("Радиальный быстрый ход отрезки разрешён только снаружи заготовки или как отвод по прорези.")
            elif config.operation_mode == "turning_grooving":
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("Быстрый осевой ход G75 должен оставаться снаружи заготовки.")
                if dx > 1e-6:
                    previous_move = moves[index - 2] if index > 1 else None
                    retracts_after_cut = (
                        previous_move is not None
                        and previous_move.motion == "cut"
                        and math.dist(_finite_point(previous_move.end, "Конец предыдущего прохода"), start) <= 1e-6
                        and end_radius > start_radius
                        and end_radius >= stock_radius - 1e-6
                        and any(
                            abs(start[2] - groove_z) <= 1e-6
                            and abs(end[2] - groove_z) <= 1e-6
                            for groove_z in groove_centers_z
                        )
                    )
                    approaches_stock_surface = (
                        min(start_radius, end_radius) >= stock_radius - 1e-6
                        and any(abs(start[2] - groove_z) <= 1e-6 for groove_z in groove_centers_z)
                    )
                    if not (retracts_after_cut or approaches_stock_surface):
                        raise ValueError(
                            "Радиальный быстрый ход G75 разрешён только снаружи заготовки "
                            "или как отвод по уже прорезанной канавке."
                        )
            else:
                initial_radius = initial_bore_radius
                if dz > 1e-6 and max(start_radius, end_radius) > initial_radius + 1e-6:
                    raise ValueError("ID-быстрый осевой ход разрешён только внутри исходного отверстия.")
                if dx > 1e-6:
                    previous_move = moves[index - 2] if index > 1 else None
                    follows_cut = (
                        previous_move is not None
                        and previous_move.motion == "cut"
                        and abs(float(previous_move.start[0]) - float(previous_move.end[0])) <= 1e-6
                        and abs(float(previous_move.end[2]) - start[2]) <= 1e-6
                    )
                    if not follows_cut or end_radius >= initial_radius:
                        raise ValueError("ID-быстрый радиальный отвод разрешён только после осевого резания и внутрь отверстия.")
        elif move.motion == "cut":
            if config.operation_mode == "turning_od":
                if dx > 1e-6 or dz <= 1e-6 or end[2] <= start[2]:
                    raise ValueError("OD-резание должно идти только вдоль +Z при постоянном X.")
                if start[2] > zmin + 1e-6 or end[2] < zmax - 1e-6:
                    raise ValueError("Каждый OD-проход должен полностью пересекать осевую длину заготовки.")
            elif config.operation_mode == "turning_facing":
                if dz > 1e-6 or dx <= 1e-6 or end[0] >= start[0]:
                    raise ValueError("Торцевание должно идти радиально к оси при постоянном Z.")
                face_z = start[2]
                model_zmin = float(stock.model_bounds[4])
                model_zmax = float(stock.model_bounds[5])
                if min(abs(face_z - model_zmin), abs(face_z - model_zmax)) > 1e-6:
                    raise ValueError("Плоскость торцевания должна совпадать с передним или задним торцом CAD-модели.")
                if start_radius <= stock_radius:
                    raise ValueError("Торцевание должно начинаться снаружи радиального габарита заготовки.")
            elif config.operation_mode == "turning_taper":
                if dx <= 1e-6:
                    raise ValueError("Проход конуса должен изменять радиус.")
                if dz <= 1e-6:
                    face_z = (start[2] + end[2]) / 2.0
                    if abs(face_z - taper_model_zmin) <= 1e-6:
                        if start_radius <= stock_radius + 1e-6 or end_radius >= start_radius:
                            raise ValueError("Вход конуса на переднем торце должен быть подачей от внешнего зазора к профилю.")
                    elif abs(face_z - taper_model_zmax) <= 1e-6:
                        if end_radius <= start_radius or end_radius <= stock_radius:
                            raise ValueError("Выход конуса на заднем торце должен быть подачей наружу за диаметр заготовки.")
                    else:
                        raise ValueError("Радиальная подача конуса разрешена только на CAD-торцах.")
                else:
                    if end[2] <= start[2] or abs(start[2] - taper_model_zmin) > 1e-6 or abs(end[2] - taper_model_zmax) > 1e-6:
                        raise ValueError("Каждый диагональный проход конуса должен соединять оба торца CAD-модели.")
                    start_offset = start_radius - taper_start_radius
                    end_offset = end_radius - taper_end_radius
                    if (
                        start_offset < -1e-6
                        or not math.isclose(start_offset, end_offset, rel_tol=0.0, abs_tol=1e-5)
                        or min(start_radius, end_radius) >= stock_radius - 1e-6
                    ):
                        raise ValueError("Проход не совпадает с заданным прямолинейным профилем конуса.")
                    taper_cut_offsets.append(start_offset)
            elif config.operation_mode == "turning_parting":
                if dx <= 1e-6 or dz > 1e-6 or end[0] >= start[0]:
                    raise ValueError("Отрезка должна идти только радиально к оси при постоянном Z.")
                if (
                    abs(start_radius - stock_radius) > 1e-6
                    or abs(end_radius) > 1e-6
                    or abs(start[2] - parting_center_z) > 1e-6
                    or abs(end[2] - parting_center_z) > 1e-6
                ):
                    raise ValueError("Единственный проход отрезки должен идти от наружного радиуса до X0 на заданной осевой позиции.")
            elif config.operation_mode == "turning_grooving":
                if dx <= 1e-6 or dz > 1e-6 or end[0] >= start[0]:
                    raise ValueError("G75 должен выполнять только радиальное врезание при постоянном Z.")
                if not any(
                    abs(start[2] - groove_z) <= 1e-6
                    and abs(end[2] - groove_z) <= 1e-6
                    for groove_z in groove_centers_z
                ):
                    raise ValueError("Резание G75 выходит за центральную плоскость заданной канавки.")
                if abs(start_radius - stock_radius) > 1e-6:
                    raise ValueError("Каждый проход G75 должен начинаться на наружном диаметре заготовки.")
                protected_radius = stock_radius - allowance + 0.5
                if end_radius < protected_radius - 0.001 or end_radius >= stock_radius:
                    raise ValueError("G75 пересекает защитный слой CAD-модели или не снимает материал.")
            else:
                model_zmin, model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
                initial_radius = initial_bore_radius
                if dx > 1e-6:
                    if dz > 1e-6 or abs(start[2]-model_zmin) > 1e-6:
                        raise ValueError("ID-радиальный врез должен выполняться подачей на открытом переднем торце.")
                    if start_radius >= initial_radius or end_radius <= initial_radius or end_radius >= stock_radius:
                        raise ValueError("ID-радиальный врез должен выходить из существующего отверстия и оставаться внутри наружного габарита.")
                else:
                    if dz <= 1e-6 or end[2] <= start[2]:
                        raise ValueError("ID-осевое растачивание должно идти вдоль +Z при постоянном радиусе.")
                    if abs(start[2]-model_zmin) > 1e-6 or end[2] > model_zmax+1e-6:
                        raise ValueError("ID-проход должен начинаться на переднем торце и оставаться в длине CAD-модели.")
                    if start_radius <= initial_radius or start_radius >= stock_radius:
                        raise ValueError("ID-осевой проход должен идти по радиусу, предварительно расширенному радиальным врезом.")
            raw_feed = move.feed_rate_mm_min
            if isinstance(raw_feed, bool) or not isinstance(raw_feed, (int, float)):
                raise ValueError("Подача траектории должна быть конечным числом в пределах токарного станка.")
            try:
                feed = float(raw_feed)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("Подача траектории должна быть конечным числом в пределах токарного станка.") from None
            if not math.isfinite(feed) or feed <= 0 or feed > machine.max_feed_mm_min:
                raise ValueError("Подача траектории превышает ограничение токарного станка.")
        else:
            raise ValueError(f"Движение {index}: неизвестный тип {move.motion!r}.")
        points.append(end)

    if config.operation_mode == "turning_taper":
        expected_depth = max(
            stock_radius - taper_start_radius,
            stock_radius - taper_end_radius,
        )
        expected_pass_count = len(taper_cut_offsets)
        cut_moves = [move for move in moves if move.motion == "cut"]
        if expected_pass_count < 1 or len(cut_moves) != expected_pass_count * 3:
            raise ValueError("Каждый проход конуса должен содержать входную подачу, диагональный рез и выходную подачу.")
        for pass_index in range(expected_pass_count):
            entry, diagonal, exit_move = cut_moves[pass_index * 3:pass_index * 3 + 3]
            if (
                abs(float(entry.start[2]) - taper_model_zmin) > 1e-6
                or abs(float(entry.end[2]) - taper_model_zmin) > 1e-6
                or float(entry.start[0]) - center_x <= stock_radius + 1e-6
                or abs(float(exit_move.start[2]) - taper_model_zmax) > 1e-6
                or abs(float(exit_move.end[2]) - taper_model_zmax) > 1e-6
                or abs(float(entry.end[0]) - float(diagonal.start[0])) > 1e-6
                or abs(float(entry.end[2]) - float(diagonal.start[2])) > 1e-6
                or abs(float(exit_move.start[0]) - float(diagonal.end[0])) > 1e-6
                or abs(float(exit_move.start[2]) - float(diagonal.end[2])) > 1e-6
                or float(exit_move.end[0]) - center_x < stock_radius - 1e-6
            ):
                raise ValueError("Вход или выход диагонального прохода конуса не совпадает с CAD-торцами.")
        try:
            radial_step = float(toolpath.stepover_mm)
        except (AttributeError, OverflowError, TypeError, ValueError):
            raise ValueError("Не удалось определить радиальный шаг конического точения.") from None
        if not math.isfinite(radial_step) or radial_step <= 0:
            raise ValueError("Радиальный шаг конического точения должен быть положительным.")
        expected_step = expected_depth / expected_pass_count
        if not math.isclose(radial_step, expected_step, rel_tol=0.0, abs_tol=1e-5):
            raise ValueError("Радиальный шаг конуса не совпадает с количеством проходов.")
        expected_offsets = [
            expected_depth - expected_step * index
            for index in range(1, expected_pass_count + 1)
        ]
        if any(
            not math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-5)
            for actual, expected in zip(taper_cut_offsets, expected_offsets)
        ):
            raise ValueError("Радиальные смещения проходов конуса имеют неверный порядок или глубину.")
    if config.operation_mode == "turning_parting":
        cut_moves = [move for move in moves if move.motion == "cut"]
        if len(cut_moves) != 1:
            raise ValueError("Операция отрезки должна содержать ровно один радиальный проход до X0.")
    if config.operation_mode == "turning_grooving":
        cut_moves = [move for move in moves if move.motion == "cut"]
        if not cut_moves:
            raise ValueError("В траектории G75 отсутствуют проходы резания.")

        groups = []
        for move in cut_moves:
            groove_z = (float(move.start[2]) + float(move.end[2])) / 2.0
            if not groups or abs(groups[-1][0] - groove_z) > 1e-6:
                groups.append([groove_z, []])
            groups[-1][1].append(move)
        if len(groups) != groove_count:
            raise ValueError(
                "Число осевых групп проходов G75 не совпадает с заданным количеством канавок."
            )
        for expected_z, (actual_z, _group) in zip(groove_centers_z, groups):
            if abs(actual_z - expected_z) > 1e-6:
                raise ValueError("Осевые позиции проходов G75 не совпадают с шаблоном канавок.")

        try:
            radial_step = float(toolpath.stepover_mm)
            input_increment = float(config.g75_input_increment_mm)
        except (AttributeError, OverflowError, TypeError, ValueError):
            raise ValueError("Для G75 не удалось определить глубину прохода или шаг ввода P.") from None
        if not math.isfinite(radial_step) or radial_step <= 0:
            raise ValueError("Глубина прохода G75 должна быть положительным конечным числом.")

        reference_depths = None
        cut_feed = None
        for groove_index, (_groove_z, group) in enumerate(groups, start=1):
            previous_end_radius = stock_radius
            incremental_depths = []
            for move_index, move in enumerate(group, start=1):
                start_radius = float(move.start[0]) - center_x
                end_radius = float(move.end[0]) - center_x
                if abs(start_radius - stock_radius) > 1e-6:
                    raise ValueError(
                        f"Канавка {groove_index}, проход {move_index}: "
                        "каждый проход G75 должен начинаться на наружном радиусе заготовки."
                    )
                incremental_depth = previous_end_radius - end_radius
                if incremental_depth <= 0:
                    raise ValueError("Радиальные уровни G75 должны последовательно углубляться внутри каждой канавки.")
                incremental_depths.append(incremental_depth)
                if cut_feed is None:
                    cut_feed = float(move.feed_rate_mm_min)
                elif not math.isclose(
                    float(move.feed_rate_mm_min), cut_feed, rel_tol=0.0, abs_tol=1e-6
                ):
                    raise ValueError("Все циклы G75 одной операции должны использовать одинаковую подачу.")
                previous_end_radius = end_radius

            if any(
                not math.isclose(depth, radial_step, rel_tol=0.0, abs_tol=1e-6)
                for depth in incremental_depths
            ):
                raise ValueError("Радиальные приращения G75 не соответствуют единой глубине P.")
            if reference_depths is None:
                reference_depths = tuple(incremental_depths)
            elif len(incremental_depths) != len(reference_depths) or any(
                not math.isclose(left, right, rel_tol=0.0, abs_tol=1e-6)
                for left, right in zip(incremental_depths, reference_depths)
            ):
                raise ValueError("Все канавки G75 должны иметь одинаковые радиальные уровни.")

        p_exact = radial_step / input_increment
        p_rounded = round(p_exact)
        if p_rounded < 1 or p_rounded > 999999999 or not math.isclose(
            p_exact, p_rounded, rel_tol=0.0, abs_tol=1e-6,
        ):
            raise ValueError(
                "Глубина прохода не кратна выбранному шагу ввода CNC. "
                "Измените глубину за проход или выберите правильный шаг ввода."
            )
        g75_p_value = int(p_rounded)
        g75_cut_groups = tuple(tuple(group) for _z, group in groups)

    first = _finite_point(moves[0].start, "Начальная точка")
    last = _finite_point(moves[-1].end, "Конечная точка")
    if config.operation_mode == "turning_od":
        outside_stock = (
            first[0] - center_x > stock_radius and first[2] < zmin
            and last[0] - center_x > stock_radius and last[2] < zmin
        )
    elif config.operation_mode == "turning_facing":
        cut_faces = [float(move.start[2]) for move in moves if move.motion == "cut"]
        face_z = cut_faces[0] if cut_faces else math.nan
        same_face = bool(cut_faces) and all(abs(value - face_z) <= 1e-6 for value in cut_faces)
        outside_stock = (
            same_face
            and
            first[0] - center_x > stock_radius
            and last[0] - center_x > stock_radius
            and abs(first[2] - face_z) > 1e-6
            and abs(last[2] - face_z) > 1e-6
        )
    elif config.operation_mode == "turning_taper":
        outside_stock = (
            first[0] - center_x > stock_radius and first[2] < zmin
            and last[0] - center_x > stock_radius and last[2] < zmin
        )
    elif config.operation_mode == "turning_parting":
        outside_stock = (
            first[0] - center_x > stock_radius and first[2] < zmin
            and last[0] - center_x > stock_radius and last[2] < zmin
        )
    elif config.operation_mode == "turning_grooving":
        outside_stock = (
            first[0] - center_x > stock_radius and first[2] < zmin
            and last[0] - center_x > stock_radius and last[2] < zmin
        )
    else:
        model_zmin = float(stock.model_bounds[4])
        initial_radius = initial_bore_radius
        outside_stock = (
            first[0]-center_x < initial_radius and last[0]-center_x < initial_radius
            and first[2] < model_zmin-1e-6 and last[2] < model_zmin-1e-6
        )
    if not outside_stock:
        raise ValueError("Траектория должна начинаться и завершаться вне цилиндрической заготовки.")
    if not any(move.motion == "cut" for move in moves):
        raise ValueError("В траектории нет движений резания.")

    def x_diameter(point) -> float:
        return 2.0 * (float(point[0]) - center_x)

    def z_work(point) -> float:
        return float(point[2]) - origin[2]

    lines = [
        "%",
        f"O{config.program_number:04d}",
        "(ZENTRIX CAM - FANUC 2-AXIS TURNING PREVIEW)",
        "(GENERIC DIALECT - NOT VERIFIED FOR A SPECIFIC MACHINE)",
        "(X OUTPUT IS DIAMETER; Z IS RELATIVE TO G54)",
        "(VERIFY CHUCK, JAWS, TOOL HAND, T/OFFSET AND SPINDLE DIRECTION)",
        *(
            ["(PARTING PREVIEW - SINGLE RADIAL G01 PLUNGE TO X0; PART CATCHING NOT MODELLED)"]
            if config.operation_mode == "turning_parting" else []
        ),
        *(
            ["(EXTERNAL OD TAPER - DIAGONAL G01 X/Z PASSES OVER FULL CAD LENGTH)"]
            if config.operation_mode == "turning_taper" else []
        ),
        *(
            [
                (
                    "(MULTI-POSITION OD GROOVING - SEPARATE FANUC G75 CYCLES)"
                    if groove_count > 1
                    else "(SINGLE-POSITION OD GROOVING WITH FANUC G75)"
                ),
                f"(G75 P RADIAL INCREMENT; SELECTED INPUT UNIT { _fmt(config.g75_input_increment_mm) } MM)",
                "(A SEPARATE G75 CYCLE IS EMITTED AT EACH CONFIGURED Z POSITION; Z/Q OMITTED)",
            ] if config.operation_mode == "turning_grooving" else []
        ),
        "G21 G18 G90 G40 G80 G98",
        config.work_offset,
        f"G50 S{int(machine.max_spindle_rpm)}",
        f"T{config.tool_number:02d}{config.geometry_offset_number:02d}",
        "(VERIFY TOOL AND GEOMETRY OFFSET BEFORE CONTINUING)",
        "M00",
        f"G97 S{config.spindle_rpm} M03",
        f"G00 X{_fmt(x_diameter(first))}",
        f"G00 Z{_fmt(z_work(first))}",
    ]

    if config.operation_mode == "turning_grooving":
        clearance_diameter = 2.0 * (first[0] - center_x)
        stock_diameter = 2.0 * stock_radius
        feed = float(g75_cut_groups[0][0].feed_rate_mm_min)
        for groove_z, group in zip(groove_centers_z, g75_cut_groups):
            final_diameter = x_diameter(group[-1].end)
            lines.extend([
                f"G00 Z{_fmt(z_work((center_x + stock_radius, center_y, groove_z)))}",
                f"G00 X{_fmt(stock_diameter)}",
                f"G75 R{_fmt(config.g75_return_mm)}",
                f"G75 X{_fmt(final_diameter)} P{g75_p_value} F{_fmt(feed)}",
                f"G00 X{_fmt(clearance_diameter)}",
            ])
        lines.append(f"G00 Z{_fmt(z_work(last))}")
    else:
        for move in moves:
            start = _finite_point(move.start, "Начало движения")
            end = _finite_point(move.end, "Конец движения")
            dx = abs(end[0] - start[0])
            dz = abs(end[2] - start[2])
            if move.motion == "rapid":
                if dx > 1e-6:
                    lines.append(f"G00 X{_fmt(x_diameter(end))}")
                if dz > 1e-6:
                    lines.append(f"G00 Z{_fmt(z_work(end))}")
            elif config.operation_mode == "turning_taper":
                if dz > 1e-6:
                    lines.append(
                        f"G01 X{_fmt(x_diameter(end))} Z{_fmt(z_work(end))} F{_fmt(move.feed_rate_mm_min)}"
                    )
                else:
                    lines.append(f"G01 X{_fmt(x_diameter(end))} F{_fmt(move.feed_rate_mm_min)}")
            elif config.operation_mode in {"turning_facing", "turning_parting"} or (
                config.operation_mode == "turning_id" and dx > 1e-6
            ):
                lines.append(f"G01 X{_fmt(x_diameter(end))} F{_fmt(move.feed_rate_mm_min)}")
            else:
                lines.append(f"G01 Z{_fmt(z_work(end))} F{_fmt(move.feed_rate_mm_min)}")

    lines.extend(["M05", "M30", "%"])
    return "\n".join(lines) + "\n"


def generate_fanuc_turning_sequence_program(
    steps,
    machine,
    stock,
    wcs_origin,
) -> str:
    """Combine ordered turning previews using one shared physical tool/offset.

    Each item is (toolpath, FanucTurningPostConfig). Individual paths are fully
    validated by the single-operation post before the sequence is assembled.
    Between operations the tool retracts axially beyond the front CAD face,
    moves radially outside the stock envelope, and only then travels to the
    next operation's approach point. Chuck, jaws, turret and machine travel
    are not modelled; this remains a generic preview, not machine-ready NC.
    """
    sequence = list(steps)
    if not sequence:
        raise ValueError("Для токарной последовательности нужна хотя бы одна операция.")
    if any(getattr(step[1], "operation_mode", None) in {"turning_threading", "turning_parting"}
           for step in sequence if isinstance(step, (tuple, list)) and len(step) == 2):
        if len(sequence) != 1:
            raise ValueError("Операцию G76 или отрезку до X0 следует экспортировать отдельно от остальных токарных циклов.")
        path, config = sequence[0]
        return generate_fanuc_turning_program(path, machine, stock, wcs_origin, config)

    configs = []
    validated_programs = []
    for index, step in enumerate(sequence, start=1):
        if not isinstance(step, (tuple, list)) or len(step) != 2:
            raise ValueError(f"Операция {index}: ожидалась пара (траектория, конфигурация).")
        toolpath, config = step
        if not isinstance(config, FanucTurningPostConfig):
            raise ValueError(f"Операция {index}: некорректная конфигурация токарного поста.")
        configs.append(config)
        validated_programs.append(
            generate_fanuc_turning_program(
                toolpath, machine, stock, wcs_origin, config,
            )
        )

    reference = configs[0]
    shared_fields = (
        "program_number", "tool_number", "geometry_offset_number", "work_offset",
    )
    for index, config in enumerate(configs[1:], start=2):
        for field in shared_fields:
            if getattr(config, field) != getattr(reference, field):
                raise ValueError(
                    f"Операция {index}: последовательность поддерживает один "
                    f"общий {field} для всех операций."
                )
    grooving_increments = {
        config.g75_input_increment_mm
        for config in configs if config.operation_mode == "turning_grooving"
    }
    if len(grooving_increments) > 1:
        raise ValueError(
            "Все G75-операции одной программы должны использовать одинаковый шаг ввода CNC."
        )

    try:
        center_x = float(stock.center[0])
        stock_radius = float(stock.dimensions[0]) / 2.0
        stock_zmin = float(stock.bounds[4])
        origin_z = float(_finite_point(wcs_origin, "WCS")[2])
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Не удалось прочитать геометрию заготовки для переходов последовательности.") from None
    if not all(math.isfinite(value) for value in (center_x, stock_radius, stock_zmin, origin_z)):
        raise ValueError("Геометрия заготовки для переходов содержит некорректные значения.")
    if stock_radius <= 0:
        raise ValueError("Радиус заготовки для переходов должен быть положительным.")

    first_lines = validated_programs[0].splitlines()
    tool_line_index = next(
        (index for index, line in enumerate(first_lines) if line.startswith("T") and len(line) == 5 and line[1:].isdigit()),
        None,
    )
    if tool_line_index is None:
        raise ValueError("Не удалось выделить заголовок токарной NC-программы.")
    output = first_lines[:tool_line_index]
    output.append("(ORDERED TURNING PREVIEWS - ONE SHARED TOOL AND OFFSET)")
    output.append("(STOCK-ENVELOPE RETRACTS ONLY; VERIFY CHUCK, JAWS AND MACHINE TRAVEL)")
    output.append("(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)")
    output.append("(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)")

    for index, ((toolpath, _config), program) in enumerate(zip(sequence, validated_programs)):
        lines = program.splitlines()
        block_start = next(
            (line_index for line_index, line in enumerate(lines) if line.startswith("T") and len(line) == 5 and line[1:].isdigit()),
            None,
        )
        if block_start is None or lines[-3:] != ["M05", "M30", "%"]:
            raise ValueError(f"Операция {index + 1}: повреждена структура проверенной NC-программы.")
        if index:
            previous_path = sequence[index - 1][0]
            previous_end = _finite_point(previous_path.moves[-1].end, "Конец предыдущей операции")
            next_start = _finite_point(toolpath.moves[0].start, "Начало следующей операции")
            safe_z = min(stock_zmin, previous_end[2], next_start[2]) - 5.0
            safe_radius = stock_radius + 5.0
            spindle_index = next(
                (line_index for line_index in range(block_start, len(lines)) if lines[line_index].startswith("G97 ")),
                None,
            )
            if spindle_index is None:
                raise ValueError(f"Операция {index + 1}: не найдена команда запуска шпинделя.")
            rapid_x_index = next(
                (line_index for line_index in range(spindle_index + 1, len(lines)) if lines[line_index].startswith("G00 X")),
                None,
            )
            rapid_z_index = next(
                (line_index for line_index in range(spindle_index + 1, len(lines)) if lines[line_index].startswith("G00 Z")),
                None,
            )
            if rapid_x_index is None or rapid_z_index is None or rapid_x_index >= rapid_z_index:
                raise ValueError(f"Операция {index + 1}: не удалось выделить безопасный подход.")
            # Retract and change/check the shared tool while clear of the stock.
            # Only then approach the next operation from outside the envelope.
            output.extend([
                "M05",
                f"G00 Z{_fmt(safe_z - origin_z)}",
                f"G00 X{_fmt(2.0 * safe_radius)}",
            ])
            output.extend(lines[block_start:rapid_x_index])
            output.extend([
                f"G00 Z{_fmt(next_start[2] - origin_z)}",
                f"G00 X{_fmt(2.0 * (next_start[0] - center_x))}",
            ])
            output.extend(lines[rapid_z_index + 1:-3])
        else:
            output.extend(lines[block_start:-3])

    output.extend(["M05", "M30", "%"])
    return "\n".join(output) + "\n"
