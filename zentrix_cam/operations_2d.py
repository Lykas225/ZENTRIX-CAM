"""Conservative 2.5D milling previews for explicitly dimensioned features.

These routines operate inside a user-defined rectangular stock envelope. They do
not infer feature boundaries from the CAD solid and are not production toolpaths.
"""
from __future__ import annotations

import math

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


_MAX_TOOLPATH_MOVES = 200_000
_MAX_DEPTH_PASSES = 10_000
_MAX_CURVE_SEGMENTS = 10_000
_MAX_RAMP_ANGLE_DEG = 3.0


def _bounded_ceil_ratio(numerator: float, denominator: float, label: str) -> int:
    try:
        ratio = numerator / denominator
        if not math.isfinite(ratio):
            raise ValueError
        return max(1, int(math.ceil(ratio)))
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"Количество {label} выходит за допустимые пределы.") from None


def _check_move_budget(estimated_moves: int) -> None:
    if estimated_moves > _MAX_TOOLPATH_MOVES:
        raise ValueError(
            f"Расчёт требует около {estimated_moves} перемещений; "
            f"безопасный лимит составляет {_MAX_TOOLPATH_MOVES}. "
            "Увеличьте шаг обработки или уменьшите глубину/размер операции."
        )


def _validate_numeric_values(values, message: str) -> None:
    """Reject booleans, non-numeric inputs and values outside finite float range."""
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        raise ValueError(message)
    try:
        finite_values = tuple(float(value) for value in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(message) from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError(message)


def _validate_common(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    total_depth_mm: float,
    depth_per_pass_mm: float,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float,
    safe_clearance_mm: float,
    minimum_skin_mm: float,
    require_center_cutting: bool = True,
) -> tuple[float, ...]:
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Операции 2.5D первой версии поддерживают прямоугольную заготовку.")
    if tool.kind != "end_mill":
        raise ValueError("Для кармана и паза первой версии требуется концевая фреза.")
    if require_center_cutting and not tool.center_cutting:
        raise ValueError("Для вертикального врезания требуется фреза с подтверждённой осевой режущей способностью.")
    values = (total_depth_mm, depth_per_pass_mm, feed_rate_mm_min,
              rapid_rate_mm_min, safe_clearance_mm, minimum_skin_mm)
    _validate_numeric_values(values, "Параметры операции должны быть конечными числами.")
    if total_depth_mm <= 0 or depth_per_pass_mm <= 0:
        raise ValueError("Глубина и глубина за проход должны быть больше нуля.")
    if feed_rate_mm_min <= 0 or rapid_rate_mm_min <= 0 or safe_clearance_mm <= 0:
        raise ValueError("Подача, быстрый ход и безопасный зазор должны быть больше нуля.")
    if minimum_skin_mm < 0:
        raise ValueError("Защитный слой не может быть отрицательным.")
    available = stock.allowance - minimum_skin_mm
    if available <= 0 or total_depth_mm > available + 1e-9:
        raise ValueError(
            f"Глубина ограничена припуском. Доступно не более {max(0.0, available):.3f} мм."
        )
    return stock.bounds


def _levels(stock_top: float, depth: float, stepdown: float) -> tuple[float, ...]:
    try:
        ratio = depth / stepdown
        if not math.isfinite(ratio):
            raise ValueError
        count = max(1, int(math.ceil(ratio)))
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Количество проходов по глубине выходит за допустимые пределы.") from None
    if count > _MAX_DEPTH_PASSES:
        raise ValueError(
            f"Требуется {count} проходов по глубине; лимит составляет {_MAX_DEPTH_PASSES}. "
            "Увеличьте глубину за проход."
        )
    return tuple(stock_top - depth * i / count for i in range(1, count + 1))


def _finish(
    name: str,
    moves: list[ToolpathMove],
    levels: tuple[float, ...],
    lane_count: int,
    stepover: float,
    feed: float,
    rapid: float,
    warnings: tuple[str, ...] | None = None,
) -> ToolpathResult:
    feed_seconds = sum(
        math.dist(m.start, m.end) / m.feed_rate_mm_min * 60.0
        for m in moves if m.motion == "cut"
    )
    rapid_seconds = sum(
        math.dist(m.start, m.end) / rapid * 60.0
        for m in moves if m.motion == "rapid"
    )
    return ToolpathResult(
        name=name,
        moves=tuple(moves),
        pass_levels_mm=levels,
        lane_count=lane_count,
        stepover_mm=stepover,
        estimated_time_seconds=feed_seconds + rapid_seconds,
        warnings=warnings or (
            "Геометрия операции задана размерами, а не распознана из CAD-модели.",
            "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
            "Вертикальное врезание допустимо только при подтверждённой режущей способности инструмента.",
            "Траектория является предварительным 2.5D preview и требует независимой симуляции.",
        ),
    )


def generate_rectangular_pocket_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    center_x_mm: float = 0.0,
    center_y_mm: float = 0.0,
    width_mm: float = 30.0,
    height_mm: float = 20.0,
    stepover_percent: float = 40.0,
    total_depth_mm: float = 1.0,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 400.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
    entry_mode: str = "vertical",
) -> ToolpathResult:
    """Raster-clear a rectangular pocket with validated vertical or shallow-ramp entry."""
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
    )
    extra = (center_x_mm, center_y_mm, width_mm, height_mm, stepover_percent)
    _validate_numeric_values(extra, "Размеры и координаты кармана должны быть конечными числами.")
    if width_mm <= tool.diameter_mm or height_mm <= tool.diameter_mm:
        raise ValueError("Размеры кармана должны быть больше диаметра фрезы.")
    if not isinstance(entry_mode, str) or entry_mode not in {"vertical", "ramp"}:
        raise ValueError("Режим захода должен быть vertical или ramp.")
    if not 10.0 <= stepover_percent <= 80.0:
        raise ValueError("Перекрытие должно находиться в диапазоне 10–80%.")
    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    radius = tool.diameter_mm / 2.0
    x0, x1 = center_x_mm - width_mm / 2 + radius, center_x_mm + width_mm / 2 - radius
    y0, y1 = center_y_mm - height_mm / 2 + radius, center_y_mm + height_mm / 2 - radius
    # Check the swept cutter envelope, not only the tool-centre path.
    if (
        x0 - radius < xmin - 1e-9 or x1 + radius > xmax + 1e-9 or
        y0 - radius < ymin - 1e-9 or y1 + radius > ymax + 1e-9
    ):
        raise ValueError("Карман с учётом полного радиуса фрезы выходит за границы заготовки.")
    step = tool.diameter_mm * stepover_percent / 100.0
    lanes = _bounded_ceil_ratio(y1 - y0, step, "растровых проходов")
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    _check_move_budget((lanes + 1) * len(levels) * 4)
    actual_step = (y1 - y0) / lanes
    ys = [y0 + actual_step * i for i in range(lanes + 1)]
    ramp_angle_deg = 3.0
    if entry_mode == "ramp":
        previous_z = stock_top
        for target_z in levels:
            ramp_drop = previous_z - target_z
            required_ramp_length = ramp_drop / math.tan(math.radians(ramp_angle_deg))
            if required_ramp_length > (x1 - x0) + 1e-9:
                raise ValueError(
                    "Для рампового захода недостаточна длина кармана при угле 3°; "
                    "уменьшите глубину за проход или используйте вертикальный заход."
                )
            previous_z = target_z
    safe_z = stock_top + safe_clearance_mm
    current = (x0, y0, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    previous_z = stock_top
    for z in levels:
        for i, y in enumerate(ys):
            xa, xb = (x0, x1) if i % 2 == 0 else (x1, x0)
            add((xa, y, safe_z), "rapid")
            if entry_mode == "ramp" and i == 0:
                add((xa, y, previous_z), "cut", feed_rate_mm_min * 0.25)
                add((xb, y, z), "cut", feed_rate_mm_min * 0.25)
            else:
                add((xa, y, z), "cut", feed_rate_mm_min * 0.25)
                add((xb, y, z), "cut", feed_rate_mm_min)
            add((xb, y, safe_z), "rapid")
        previous_z = z
    return _finish(
        "Прямоугольный карман — растровая 2.5D стратегия",
        moves,
        levels,
        len(ys),
        actual_step,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=(
            "Размеры кармана заданы вручную; распознавание границ и глубины по CAD-модели не выполняется.",
            "Растровые проходы не очищают внутренние углы полностью: для меньшего радиуса нужен отдельный инструмент и чистовая стратегия.",
            ("Рамповый заход: линейный уклон не более 3° по первой растровой дорожке; "
             "перед применением требуется проверить геометрию, зажимы и допустимый "
             "угол для конкретного инструмента.") if entry_mode == "ramp"
            else "Заход выполняется вертикальным врезанием; рамповый режим можно выбрать для длинных карманов.",
            "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
            "Траектория является предварительным preview и не допущена к производственному использованию.",
        ),
    )


def generate_linear_slot_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    start_x_mm: float = -5.0,
    start_y_mm: float = 0.0,
    end_x_mm: float = 5.0,
    end_y_mm: float = 0.0,
    total_depth_mm: float = 1.0,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 300.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Generate a straight, tool-width slot using centreline passes."""
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
    )
    values = (start_x_mm, start_y_mm, end_x_mm, end_y_mm)
    _validate_numeric_values(values, "Координаты паза должны быть конечными числами.")
    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    radius = tool.diameter_mm / 2.0
    if math.dist((start_x_mm, start_y_mm), (end_x_mm, end_y_mm)) <= 1e-9:
        raise ValueError("Начало и конец паза не должны совпадать.")
    for x, y in ((start_x_mm, start_y_mm), (end_x_mm, end_y_mm)):
        if not (xmin + radius <= x <= xmax - radius and ymin + radius <= y <= ymax - radius):
            raise ValueError("Паз с учётом радиуса фрезы выходит за границы заготовки.")
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    _check_move_budget(len(levels) * 4)
    safe_z = stock_top + safe_clearance_mm
    current = (start_x_mm, start_y_mm, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for index, z in enumerate(levels):
        a, b = ((start_x_mm, start_y_mm), (end_x_mm, end_y_mm))
        if index % 2:
            a, b = b, a
        add((a[0], a[1], safe_z), "rapid")
        add((a[0], a[1], z), "cut", feed_rate_mm_min * 0.25)
        add((b[0], b[1], z), "cut", feed_rate_mm_min)
        add((b[0], b[1], safe_z), "rapid")
    return _finish("Прямолинейный паз — 2.5D стратегия",
                   moves, levels, 1, tool.diameter_mm,
                   feed_rate_mm_min, rapid_rate_mm_min)





def generate_circular_pocket_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    center_x_mm: float = 0.0,
    center_y_mm: float = 0.0,
    diameter_mm: float = 20.0,
    stepover_percent: float = 40.0,
    total_depth_mm: float = 1.0,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 400.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
    chord_tolerance_mm: float = 0.05,
    max_segments_per_circle: int = 720,
    entry_mode: str = "vertical",
) -> ToolpathResult:
    """Generate concentric-ring clearing with optional one-turn helical entry."""
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
    )
    values = (center_x_mm, center_y_mm, diameter_mm, stepover_percent, chord_tolerance_mm)
    _validate_numeric_values(values, "Размеры и координаты круглого кармана должны быть конечными числами.")
    if diameter_mm <= tool.diameter_mm:
        raise ValueError("Диаметр круглого кармана должен быть больше диаметра фрезы.")
    if not isinstance(entry_mode, str) or entry_mode not in {"vertical", "helix"}:
        raise ValueError("Режим захода круглого кармана должен быть vertical или helix.")
    if not 10.0 <= stepover_percent <= 80.0:
        raise ValueError("Перекрытие должно находиться в диапазоне 10–80%.")
    if chord_tolerance_mm <= 0:
        raise ValueError("Допуск линеаризации окружности должен быть больше нуля.")
    if (isinstance(max_segments_per_circle, bool) or not isinstance(max_segments_per_circle, int) or
            not 24 <= max_segments_per_circle <= _MAX_CURVE_SEGMENTS):
        raise ValueError(f"Лимит сегментов окружности должен быть целым числом от 24 до {_MAX_CURVE_SEGMENTS}.")

    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    pocket_radius = diameter_mm / 2.0
    tool_radius = tool.diameter_mm / 2.0
    centerline_radius = pocket_radius - tool_radius
    if (
        center_x_mm - pocket_radius < xmin - 1e-9 or
        center_x_mm + pocket_radius > xmax + 1e-9 or
        center_y_mm - pocket_radius < ymin - 1e-9 or
        center_y_mm + pocket_radius > ymax + 1e-9
    ):
        raise ValueError("Круглый карман с учётом полного радиуса фрезы выходит за границы заготовки.")

    max_angle = 2.0 * math.acos(
        max(-1.0, min(1.0, 1.0 - chord_tolerance_mm / centerline_radius))
    )
    if max_angle <= 0:
        raise ValueError("Не удалось рассчитать шаг линеаризации окружности.")
    segment_count = max(24, int(math.ceil(2.0 * math.pi / max_angle)))
    if segment_count > max_segments_per_circle:
        raise ValueError(
            f"Для заданного диаметра и допуска требуется {segment_count} сегментов окружности; "
            f"лимит составляет {max_segments_per_circle}. Увеличьте допуск или лимит."
        )

    radial_step = tool.diameter_mm * stepover_percent / 100.0
    if not math.isfinite(radial_step) or radial_step <= 0:
        raise ValueError("Радиальный шаг обработки слишком мал для расчёта.")
    ring_count = _bounded_ceil_ratio(centerline_radius, radial_step, "концентрических колец")
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    helix_radius = min(
        centerline_radius,
        max(tool.diameter_mm * 0.25, radial_step * 0.5),
    )
    if entry_mode == "helix":
        # Measure the actual polygonal path used by the helical G1 moves.
        ramp_length_mm = (
            segment_count * 2.0 * helix_radius * math.sin(math.pi / segment_count)
        )
        previous_z = stock_top
        for z_level in levels:
            ramp_drop_mm = previous_z - z_level
            ramp_angle_deg = math.degrees(
                math.atan2(ramp_drop_mm, ramp_length_mm)
            )
            if ramp_angle_deg > _MAX_RAMP_ANGLE_DEG + 1e-9:
                raise ValueError(
                    f"Угол спирального захода составляет {ramp_angle_deg:.3f}° "
                    f"и превышает лимит {_MAX_RAMP_ANGLE_DEG:.1f}°. "
                    "Уменьшите глубину за проход или измените геометрию кармана."
                )
            previous_z = z_level
    helix_move_overhead = segment_count + 1 if entry_mode == "helix" else 0
    _check_move_budget(
        len(levels) * (
            3 + ring_count * (segment_count + 1) + helix_move_overhead
        )
    )
    ring_radii = tuple(
        centerline_radius * index / ring_count
        for index in range(1, ring_count + 1)
    )
    safe_z = stock_top + safe_clearance_mm
    current = (center_x_mm, center_y_mm, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    previous_z = stock_top
    for z_level in levels:
        add((center_x_mm, center_y_mm, safe_z), "rapid")
        if entry_mode == "helix":
            add((center_x_mm + helix_radius, center_y_mm, safe_z), "rapid")
            add((center_x_mm + helix_radius, center_y_mm, previous_z), "cut", feed_rate_mm_min * 0.25)
            for segment in range(1, segment_count + 1):
                angle = 2.0 * math.pi * segment / segment_count
                fraction = segment / segment_count
                helix_z = previous_z + (z_level - previous_z) * fraction
                add((
                    center_x_mm + helix_radius * math.cos(angle),
                    center_y_mm + helix_radius * math.sin(angle),
                    helix_z,
                ), "cut", feed_rate_mm_min * 0.25)
        else:
            add((center_x_mm, center_y_mm, z_level), "cut", feed_rate_mm_min * 0.25)
        for radius in ring_radii:
            add((center_x_mm + radius, center_y_mm, z_level), "cut", feed_rate_mm_min)
            for segment in range(1, segment_count + 1):
                angle = 2.0 * math.pi * segment / segment_count
                add((
                    center_x_mm + radius * math.cos(angle),
                    center_y_mm + radius * math.sin(angle),
                    z_level,
                ), "cut", feed_rate_mm_min)
        add((current[0], current[1], safe_z), "rapid")
        previous_z = z_level

    return _finish(
        "Круговой карман — концентрическая 2.5D стратегия",
        moves,
        levels,
        ring_count,
        radial_step,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=(
            "Диаметр и центр круглого кармана заданы вручную; распознавание CAD-геометрии не выполняется.",
            "Окружности аппроксимированы линейными сегментами с заданным допуском хорды.",
            (f"Спиральный заход: один винтовой оборот на каждый проход; расчётный угол линейных сегментов ограничен {_MAX_RAMP_ANGLE_DEG:.1f}°. Возможность рамповой обработки должна быть подтверждена по данным конкретной фрезы." if entry_mode == "helix" else "Заход выполняется вертикальным врезанием; спиральный заход можно выбрать отдельно."),
            "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
            "Траектория является предварительным preview и не допущена к производственному использованию.",
        ),
    )



def generate_rectangular_contour_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    center_x_mm: float = 0.0,
    center_y_mm: float = 0.0,
    width_mm: float = 30.0,
    height_mm: float = 20.0,
    corner_radius_mm: float = 3.0,
    contour_mode: str = "external",
    total_depth_mm: float = 1.0,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 400.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
    chord_tolerance_mm: float = 0.05,
    max_segments_per_corner: int = 180,
) -> ToolpathResult:
    """Linearized rounded-rectangle contour with software cutter-radius offset."""
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
    )
    values = (center_x_mm, center_y_mm, width_mm, height_mm,
              corner_radius_mm, chord_tolerance_mm)
    _validate_numeric_values(values, "Размеры и координаты контура должны быть конечными числами.")
    if contour_mode not in ("external", "internal"):
        raise ValueError("Режим контура должен быть external или internal.")
    if width_mm <= 0 or height_mm <= 0:
        raise ValueError("Ширина и высота контура должны быть больше нуля.")
    if corner_radius_mm < 0 or corner_radius_mm > min(width_mm, height_mm) / 2:
        raise ValueError("Радиус угла должен быть от нуля до половины меньшего размера.")
    if chord_tolerance_mm <= 0:
        raise ValueError("Допуск линеаризации контура должен быть больше нуля.")
    if (isinstance(max_segments_per_corner, bool) or not isinstance(max_segments_per_corner, int) or
            not 2 <= max_segments_per_corner <= _MAX_CURVE_SEGMENTS):
        raise ValueError(f"Лимит сегментов угла должен быть целым числом от 2 до {_MAX_CURVE_SEGMENTS}.")

    tool_radius = tool.diameter_mm / 2.0
    if contour_mode == "external":
        path_width = width_mm + 2.0 * tool_radius
        path_height = height_mm + 2.0 * tool_radius
        path_radius = corner_radius_mm + tool_radius
    else:
        if width_mm <= 2.0 * tool_radius or height_mm <= 2.0 * tool_radius:
            raise ValueError("Внутренний контур должен быть больше диаметра фрезы по обеим осям.")
        if corner_radius_mm + 1e-9 < tool_radius:
            raise ValueError("Для внутреннего контура радиус угла детали должен быть не меньше радиуса фрезы.")
        path_width = width_mm - 2.0 * tool_radius
        path_height = height_mm - 2.0 * tool_radius
        path_radius = corner_radius_mm - tool_radius

    half_w, half_h = path_width / 2.0, path_height / 2.0
    x0, x1 = center_x_mm - half_w, center_x_mm + half_w
    y0, y1 = center_y_mm - half_h, center_y_mm + half_h
    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    if contour_mode == "external":
        if (x0 - tool_radius < xmin - 1e-9 or x1 + tool_radius > xmax + 1e-9 or
                y0 - tool_radius < ymin - 1e-9 or y1 + tool_radius > ymax + 1e-9):
            raise ValueError("Внешний контур с полным радиусом фрезы выходит за границы заготовки.")
    else:
        if (x0 < center_x_mm - width_mm / 2 - 1e-9 or
                x1 > center_x_mm + width_mm / 2 + 1e-9 or
                y0 < center_y_mm - height_mm / 2 - 1e-9 or
                y1 > center_y_mm + height_mm / 2 + 1e-9):
            raise ValueError("Внутренний контур выходит за заданную границу детали.")

    if path_radius > 0:
        max_angle = 2.0 * math.acos(
            max(-1.0, min(1.0, 1.0 - chord_tolerance_mm / path_radius))
        )
        if max_angle <= 0:
            raise ValueError("Не удалось рассчитать шаг линеаризации угла.")
        segments_per_corner = max(2, int(math.ceil((math.pi / 2.0) / max_angle)))
    else:
        segments_per_corner = 1
    if segments_per_corner > max_segments_per_corner:
        raise ValueError(
            f"Для заданного радиуса и допуска требуется {segments_per_corner} сегментов на угол; "
            f"лимит составляет {max_segments_per_corner}."
        )

    def rounded_rectangle_points():
        if path_radius <= 1e-12:
            return [(x1, y0), (x1, y1), (x0, y1), (x0, y0), (x1, y0)]
        corners = (
            (x1 - path_radius, y0 + path_radius, -math.pi / 2),
            (x1 - path_radius, y1 - path_radius, 0.0),
            (x0 + path_radius, y1 - path_radius, math.pi / 2),
            (x0 + path_radius, y0 + path_radius, math.pi),
        )
        points = []
        for cx, cy, start_angle in corners:
            for segment in range(segments_per_corner + 1):
                angle = start_angle + (math.pi / 2.0) * segment / segments_per_corner
                point = (cx + path_radius * math.cos(angle),
                         cy + path_radius * math.sin(angle))
                if not points or math.dist(points[-1], point) > 1e-10:
                    points.append(point)
        if math.dist(points[-1], points[0]) > 1e-10:
            points.append(points[0])
        return points

    contour_points = rounded_rectangle_points()
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    _check_move_budget(len(levels) * (len(contour_points) + 2))
    safe_z = stock_top + safe_clearance_mm
    current = (contour_points[0][0], contour_points[0][1], safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for z_level in levels:
        add((contour_points[0][0], contour_points[0][1], safe_z), "rapid")
        add((contour_points[0][0], contour_points[0][1], z_level),
            "cut", feed_rate_mm_min * 0.25)
        for x, y in contour_points[1:]:
            add((x, y, z_level), "cut", feed_rate_mm_min)
        add((current[0], current[1], safe_z), "rapid")

    return _finish(
        "Внешний контур — скруглённый прямоугольник" if contour_mode == "external"
        else "Внутренний контур — скруглённый прямоугольник",
        moves, levels, len(contour_points) - 1, 0.0,
        feed_rate_mm_min, rapid_rate_mm_min,
        warnings=(
            "Контур задан вручную как скруглённый прямоугольник; автоматическое распознавание CAD-профиля отсутствует.",
            "Радиус фрезы компенсирован программно смещением траектории; G41/G42 не используются.",
            "Дуги аппроксимированы линейными G1-сегментами с заданным допуском хорды.",
            "Заход вертикальный; не выполняются проверка безопасного подвода и поиск свободной зоны входа.",
            "Не проверяются столкновения с зажимами, державкой, деталью и кинематикой станка. Это предварительный preview.",
        ),
    )



def generate_circular_contour_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    center_x_mm: float = 0.0,
    center_y_mm: float = 0.0,
    diameter_mm: float = 30.0,
    contour_mode: str = "external",
    total_depth_mm: float = 1.0,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 400.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
    chord_tolerance_mm: float = 0.05,
    max_segments_per_circle: int = 720,
    entry_mode: str = "vertical",
) -> ToolpathResult:
    """Generate an external or internal circular profile with vertical or helical entry."""
    if not isinstance(entry_mode, str) or entry_mode not in {"vertical", "helix"}:
        raise ValueError("Режим захода кругового контура должен быть vertical или helix.")
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
        require_center_cutting=(entry_mode == "vertical"),
    )
    values = (center_x_mm, center_y_mm, diameter_mm, chord_tolerance_mm)
    _validate_numeric_values(
        values,
        "Размеры и координаты кругового контура должны быть конечными числами.",
    )
    if not isinstance(contour_mode, str) or contour_mode not in {"external", "internal"}:
        raise ValueError("Режим кругового контура должен быть external или internal.")
    if diameter_mm <= 0:
        raise ValueError("Диаметр кругового контура должен быть больше нуля.")
    if chord_tolerance_mm <= 0:
        raise ValueError("Допуск линеаризации окружности должен быть больше нуля.")
    if (
        isinstance(max_segments_per_circle, bool)
        or not isinstance(max_segments_per_circle, int)
        or not 24 <= max_segments_per_circle <= _MAX_CURVE_SEGMENTS
    ):
        raise ValueError(
            f"Лимит сегментов окружности должен быть целым числом от 24 до {_MAX_CURVE_SEGMENTS}."
        )

    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    part_radius = diameter_mm / 2.0
    tool_radius = tool.diameter_mm / 2.0
    if contour_mode == "external":
        path_radius = part_radius + tool_radius
        full_tool_envelope = path_radius + tool_radius
        if (
            center_x_mm - full_tool_envelope < xmin - 1e-9
            or center_x_mm + full_tool_envelope > xmax + 1e-9
            or center_y_mm - full_tool_envelope < ymin - 1e-9
            or center_y_mm + full_tool_envelope > ymax + 1e-9
        ):
            raise ValueError(
                "Внешний круговой контур с полным радиусом фрезы выходит за границы заготовки."
            )
    else:
        if part_radius <= tool_radius + 1e-9:
            raise ValueError(
                "Диаметр внутреннего кругового контура должен быть больше диаметра фрезы."
            )
        path_radius = part_radius - tool_radius
        if (
            center_x_mm - part_radius < xmin - 1e-9
            or center_x_mm + part_radius > xmax + 1e-9
            or center_y_mm - part_radius < ymin - 1e-9
            or center_y_mm + part_radius > ymax + 1e-9
        ):
            raise ValueError(
                "Внутренний круговой контур выходит за заданные границы заготовки."
            )

    max_angle = 2.0 * math.acos(
        max(-1.0, min(1.0, 1.0 - chord_tolerance_mm / path_radius))
    )
    if max_angle <= 0:
        raise ValueError("Не удалось рассчитать шаг линеаризации окружности.")
    segment_count = max(24, int(math.ceil(2.0 * math.pi / max_angle)))
    if segment_count > max_segments_per_circle:
        raise ValueError(
            f"Для заданного диаметра и допуска требуется {segment_count} сегментов окружности; "
            f"лимит составляет {max_segments_per_circle}. Увеличьте допуск или лимит."
        )

    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    if entry_mode == "helix":
        # Use the actual linearized circumference, not the ideal arc length,
        # so the ramp-angle check is conservative for the generated G1 path.
        ramp_length_mm = (
            segment_count * 2.0 * path_radius * math.sin(math.pi / segment_count)
        )
        previous_z = stock_top
        for target_z in levels:
            ramp_drop_mm = previous_z - target_z
            ramp_angle_deg = math.degrees(math.atan2(ramp_drop_mm, ramp_length_mm))
            if ramp_angle_deg > 3.0 + 1e-9:
                raise ValueError(
                    "Глубина за проход слишком велика для спирального захода с углом до 3°. "
                    "Уменьшите глубину за проход или используйте вертикальный заход."
                )
            previous_z = target_z
    moves_per_level = (
        2 * segment_count + 3 if entry_mode == "helix" else segment_count + 3
    )
    _check_move_budget(len(levels) * moves_per_level)
    safe_z = stock_top + safe_clearance_mm
    start_xy = (center_x_mm + path_radius, center_y_mm)
    current = (start_xy[0], start_xy[1], safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    if entry_mode == "helix":
        # Enter at the stock-top plane once, then stay on the cut path while
        # descending one turn per level. This avoids fixed-XY plunges between
        # depth levels; retract only after the final full-depth lap.
        add((start_xy[0], start_xy[1], safe_z), "rapid")
        add((start_xy[0], start_xy[1], stock_top), "cut", feed_rate_mm_min * 0.25)
        previous_z = stock_top
        for z_level in levels:
            for segment in range(1, segment_count + 1):
                angle = 2.0 * math.pi * segment / segment_count
                fraction = segment / segment_count
                helix_z = previous_z + (z_level - previous_z) * fraction
                add((
                    center_x_mm + path_radius * math.cos(angle),
                    center_y_mm + path_radius * math.sin(angle),
                    helix_z,
                ), "cut", feed_rate_mm_min * 0.25)
            # A separate full-depth lap follows the ramp on every level.
            for segment in range(1, segment_count + 1):
                angle = 2.0 * math.pi * segment / segment_count
                add((
                    center_x_mm + path_radius * math.cos(angle),
                    center_y_mm + path_radius * math.sin(angle),
                    z_level,
                ), "cut", feed_rate_mm_min)
            previous_z = z_level
        add((current[0], current[1], safe_z), "rapid")
    else:
        for z_level in levels:
            add((start_xy[0], start_xy[1], safe_z), "rapid")
            add((start_xy[0], start_xy[1], z_level), "cut", feed_rate_mm_min * 0.25)
            for segment in range(1, segment_count + 1):
                angle = 2.0 * math.pi * segment / segment_count
                add((
                    center_x_mm + path_radius * math.cos(angle),
                    center_y_mm + path_radius * math.sin(angle),
                    z_level,
                ), "cut", feed_rate_mm_min)
            add((current[0], current[1], safe_z), "rapid")

    return _finish(
        "Внешний круговой контур" if contour_mode == "external"
        else "Внутренний круговой контур",
        moves,
        levels,
        segment_count,
        0.0,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=(
            "Диаметр и центр кругового профиля заданы вручную; распознавание CAD-границы не выполняется.",
            "Радиус фрезы компенсирован программным смещением центра инструмента; G41/G42 не используются.",
            f"Окружность аппроксимирована {segment_count} линейными сегментами с допуском хорды {chord_tolerance_mm:.3f} мм.",
            (
                "Спиральный заход: один оборот по компенсированной окружности на каждый проход, затем отдельный полный контур на глубине; расчётный угол спуска ограничен 3°. Возможность рамповой обработки должна быть подтверждена по данным конкретной фрезы."
                if entry_mode == "helix"
                else (
                    "Внутренний профиль предполагает заранее созданную полость/отверстие для безопасного входа; автоматический заходной карман не строится."
                    if contour_mode == "internal"
                    else "Внешний профиль начинается вертикальным врезанием в материал; требуется подтверждённая осевая режущая способность фрезы."
                )
            ),
            "Не проверяются столкновения с зажимами, державкой, шпинделем и кинематикой станка.",
            "Это предварительный 2.5D preview; линейный FANUC NC preview не является машинно-верифицированной программой.",
        ),
    )


def generate_drilling_pattern_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    start_x_mm: float = -10.0,
    start_y_mm: float = -10.0,
    columns: int = 2,
    rows: int = 2,
    spacing_x_mm: float = 20.0,
    spacing_y_mm: float = 20.0,
    total_depth_mm: float = 5.0,
    peck_depth_mm: float | None = None,
    feed_rate_mm_min: float = 120.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Drill an explicit rectangular pattern, optionally using full-retract pecks."""
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Сверление первой версии поддерживает прямоугольную заготовку.")
    if tool.kind != "drill":
        raise ValueError("Для стратегии сверления выберите сверло.")
    numeric = (start_x_mm, start_y_mm, spacing_x_mm, spacing_y_mm,
               total_depth_mm, feed_rate_mm_min, rapid_rate_mm_min,
               safe_clearance_mm, minimum_skin_mm)
    _validate_numeric_values(numeric, "Параметры сверления должны быть конечными числами.")
    if (isinstance(columns, bool) or isinstance(rows, bool) or
            not isinstance(columns, int) or not isinstance(rows, int) or
            not (1 <= columns <= 50 and 1 <= rows <= 50)):
        raise ValueError("Количество отверстий по каждой оси должно быть от 1 до 50.")
    if columns * rows > 500:
        raise ValueError("В одной операции допускается не более 500 отверстий.")
    if spacing_x_mm < 0 or spacing_y_mm < 0:
        raise ValueError("Шаг между отверстиями не может быть отрицательным.")
    if total_depth_mm <= 0 or feed_rate_mm_min <= 0 or rapid_rate_mm_min <= 0 or safe_clearance_mm <= 0:
        raise ValueError("Глубина, подача и безопасные перемещения должны быть больше нуля.")
    if minimum_skin_mm < 0:
        raise ValueError("Защитный слой не может быть отрицательным.")
    available = stock.allowance - minimum_skin_mm
    if available <= 0 or total_depth_mm > available + 1e-9:
        raise ValueError(f"Глубина ограничена припуском. Доступно не более {max(0.0, available):.3f} мм.")

    if peck_depth_mm is None:
        peck_depths = (total_depth_mm,)
    else:
        _validate_numeric_values(
            (peck_depth_mm,),
            "Глубина peck-прохода должна быть конечным числом больше нуля.",
        )
        if peck_depth_mm <= 0:
            raise ValueError("Глубина peck-прохода должна быть больше нуля.")
        peck_count = _bounded_ceil_ratio(
            total_depth_mm, peck_depth_mm, "peck-проходов"
        )
        if peck_count > _MAX_DEPTH_PASSES:
            raise ValueError(
                f"Требуется {peck_count} peck-проходов; лимит составляет {_MAX_DEPTH_PASSES}. "
                "Увеличьте глубину одного peck-прохода."
            )
        peck_depths = tuple(
            min(total_depth_mm, peck_depth_mm * index)
            for index in range(1, peck_count + 1)
        )

    xmin, xmax, ymin, ymax, _zmin, stock_top = stock.bounds
    radius = tool.diameter_mm / 2.0
    holes = [
        (start_x_mm + col * spacing_x_mm, start_y_mm + row * spacing_y_mm)
        for row in range(rows) for col in range(columns)
    ]
    for x, y in holes:
        if not (xmin + radius <= x <= xmax - radius and ymin + radius <= y <= ymax - radius):
            raise ValueError("Отверстие с учётом радиуса сверла выходит за границы заготовки.")

    _check_move_budget(len(holes) * (1 + 2 * len(peck_depths)))
    safe_z = stock_top + safe_clearance_mm
    depth_levels = tuple(stock_top - depth for depth in peck_depths)
    current = (holes[0][0], holes[0][1], safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for x, y in holes:
        add((x, y, safe_z), "rapid")
        for target_z in depth_levels:
            add((x, y, target_z), "cut", feed_rate_mm_min)
            add((x, y, safe_z), "rapid")

    warnings = [
        "Координаты отверстий заданы прямоугольным массивом вручную; распознавание отверстий CAD не выполняется.",
        (
            "Используется peck-сверление с полным отводом сверла выше поверхности после каждого шага."
            if peck_depth_mm is not None
            else "Используется прямое сверление без цикла глубокого сверления и вывода стружки."
        ),
        (
            "Peck-траектория экспортируется линейными движениями G0/G1; цикл G83 не формируется."
            if peck_depth_mm is not None
            else "NC-предпросмотр использует линейные движения G0/G1, а не цикл G81/G83."
        ),
        "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
        "Траектория является предварительным preview и требует независимой симуляции.",
    ]
    return _finish(
        (
            "Сверление с полным отводом — прямоугольный массив отверстий"
            if peck_depth_mm is not None
            else "Сверление — прямоугольный массив отверстий"
        ),
        moves,
        depth_levels,
        len(holes),
        0.0,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=tuple(warnings),
    )


def generate_circular_drilling_pattern_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    center_x_mm: float = 0.0,
    center_y_mm: float = 0.0,
    circle_diameter_mm: float = 18.0,
    hole_count: int = 4,
    start_angle_deg: float = 0.0,
    total_depth_mm: float = 5.0,
    peck_depth_mm: float | None = None,
    feed_rate_mm_min: float = 120.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Drill a bolt-circle / PCD pattern, optionally using full-retract pecks.

    The first hole is placed at start_angle_deg from +X; subsequent holes are
    distributed counterclockwise in the XY plane at equal angular intervals.
    """
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Круговое сверление первой версии поддерживает прямоугольную заготовку.")
    if tool.kind != "drill":
        raise ValueError("Для стратегии сверления выберите сверло.")
    numeric = (
        center_x_mm, center_y_mm, circle_diameter_mm, start_angle_deg,
        total_depth_mm, feed_rate_mm_min, rapid_rate_mm_min,
        safe_clearance_mm, minimum_skin_mm,
    )
    _validate_numeric_values(
        numeric,
        "Параметры кругового сверления должны быть конечными числами.",
    )
    if circle_diameter_mm <= 0:
        raise ValueError("Делительный диаметр PCD должен быть больше нуля.")
    if abs(start_angle_deg) > 3600.0:
        raise ValueError("Начальный угол должен находиться в диапазоне от −3600° до 3600°.")
    if (
        isinstance(hole_count, bool)
        or not isinstance(hole_count, int)
        or not 2 <= hole_count <= 500
    ):
        raise ValueError("Количество отверстий на окружности должно быть целым числом от 2 до 500.")
    if (
        total_depth_mm <= 0 or feed_rate_mm_min <= 0
        or rapid_rate_mm_min <= 0 or safe_clearance_mm <= 0
    ):
        raise ValueError("Глубина, подача и безопасные перемещения должны быть больше нуля.")
    if minimum_skin_mm < 0:
        raise ValueError("Защитный слой не может быть отрицательным.")
    available = stock.allowance - minimum_skin_mm
    if available <= 0 or total_depth_mm > available + 1e-9:
        raise ValueError(
            f"Глубина ограничена припуском. Доступно не более {max(0.0, available):.3f} мм."
        )

    if peck_depth_mm is None:
        peck_depths = (total_depth_mm,)
    else:
        _validate_numeric_values(
            (peck_depth_mm,),
            "Глубина peck-прохода должна быть конечным числом больше нуля.",
        )
        if peck_depth_mm <= 0:
            raise ValueError("Глубина peck-прохода должна быть больше нуля.")
        peck_count = _bounded_ceil_ratio(
            total_depth_mm, peck_depth_mm, "peck-проходов"
        )
        if peck_count > _MAX_DEPTH_PASSES:
            raise ValueError(
                f"Требуется {peck_count} peck-проходов; лимит составляет {_MAX_DEPTH_PASSES}. "
                "Увеличьте глубину одного peck-прохода."
            )
        peck_depths = tuple(
            min(total_depth_mm, peck_depth_mm * index)
            for index in range(1, peck_count + 1)
        )

    minimum_chord_spacing = circle_diameter_mm * math.sin(math.pi / hole_count)
    if minimum_chord_spacing < float(tool.diameter_mm) - 1e-8:
        raise ValueError(
            "Шаг между соседними отверстиями PCD меньше диаметра сверла; "
            "увеличьте PCD или уменьшите число отверстий."
        )

    xmin, xmax, ymin, ymax, _zmin, stock_top = stock.bounds
    drill_radius = float(tool.diameter_mm) / 2.0
    pitch_radius = float(circle_diameter_mm) / 2.0
    holes = tuple(
        (
            float(center_x_mm) + pitch_radius * math.cos(
                math.radians(float(start_angle_deg) + 360.0 * index / hole_count)
            ),
            float(center_y_mm) + pitch_radius * math.sin(
                math.radians(float(start_angle_deg) + 360.0 * index / hole_count)
            ),
        )
        for index in range(hole_count)
    )
    for x, y in holes:
        if not (
            xmin + drill_radius <= x <= xmax - drill_radius
            and ymin + drill_radius <= y <= ymax - drill_radius
        ):
            raise ValueError(
                "Отверстие PCD с учётом радиуса сверла выходит за границы заготовки."
            )

    _check_move_budget(len(holes) * (1 + 2 * len(peck_depths)))
    safe_z = stock_top + safe_clearance_mm
    depth_levels = tuple(stock_top - depth for depth in peck_depths)
    current = (holes[0][0], holes[0][1], safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for x, y in holes:
        add((x, y, safe_z), "rapid")
        for target_z in depth_levels:
            add((x, y, target_z), "cut", feed_rate_mm_min)
            add((x, y, safe_z), "rapid")

    warnings = (
        "Отверстия размещены вручную по делительной окружности PCD; распознавание отверстий CAD не выполняется.",
        "Начальный угол отсчитывается от +X; положительное направление — против часовой стрелки в плоскости XY.",
        (
            "Используется peck-сверление с полным отводом сверла выше поверхности после каждого шага."
            if peck_depth_mm is not None
            else "Используется прямое сверление без цикла глубокого сверления и вывода стружки."
        ),
        "Геометрия сверла приближена; реальное сверло, стружкоотвод, державка и зажимы не моделируются.",
        "Траектория является предварительным preview и требует независимой симуляции.",
    )
    return _finish(
        (
            "Сверление PCD с полным отводом — круговой массив отверстий"
            if peck_depth_mm is not None
            else "Сверление PCD — круговой массив отверстий"
        ),
        moves,
        depth_levels,
        len(holes),
        0.0,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=warnings,
    )
