"""Conservative 2.5D milling previews for explicitly dimensioned features.

These routines operate inside a user-defined rectangular stock envelope. They do
not infer feature boundaries from the CAD solid and are not production toolpaths.
"""
from __future__ import annotations

import math

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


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
) -> tuple[float, ...]:
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Операции 2.5D первой версии поддерживают прямоугольную заготовку.")
    if tool.kind != "end_mill":
        raise ValueError("Для кармана и паза первой версии требуется концевая фреза.")
    if not tool.center_cutting:
        raise ValueError("Для вертикального врезания требуется фреза с подтверждённой осевой режущей способностью.")
    values = (total_depth_mm, depth_per_pass_mm, feed_rate_mm_min,
              rapid_rate_mm_min, safe_clearance_mm, minimum_skin_mm)
    if not all(math.isfinite(float(value)) for value in values):
        raise ValueError("Параметры операции должны быть конечными числами.")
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
    count = max(1, int(math.ceil(depth / stepdown)))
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
) -> ToolpathResult:
    """Raster-clear a user-dimensioned rectangular pocket; no CAD recognition."""
    bounds = _validate_common(
        stock, tool, total_depth_mm=total_depth_mm,
        depth_per_pass_mm=depth_per_pass_mm, feed_rate_mm_min=feed_rate_mm_min,
        rapid_rate_mm_min=rapid_rate_mm_min, safe_clearance_mm=safe_clearance_mm,
        minimum_skin_mm=minimum_skin_mm,
    )
    extra = (center_x_mm, center_y_mm, width_mm, height_mm, stepover_percent)
    if not all(math.isfinite(float(v)) for v in extra):
        raise ValueError("Размеры и координаты кармана должны быть конечными числами.")
    if width_mm <= tool.diameter_mm or height_mm <= tool.diameter_mm:
        raise ValueError("Размеры кармана должны быть больше диаметра фрезы.")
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
    lanes = max(1, int(math.ceil((y1 - y0) / step)))
    actual_step = (y1 - y0) / lanes if lanes else 0.0
    ys = [y0 + actual_step * i for i in range(lanes + 1)]
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
    safe_z = stock_top + safe_clearance_mm
    current = (x0, y0, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for z in levels:
        for i, y in enumerate(ys):
            xa, xb = (x0, x1) if i % 2 == 0 else (x1, x0)
            add((xa, y, safe_z), "rapid")
            add((xa, y, z), "cut", feed_rate_mm_min * 0.25)
            add((xb, y, z), "cut", feed_rate_mm_min)
            add((xb, y, safe_z), "rapid")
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
            "Заход выполняется вертикальным врезанием; спиральный или рамповый заход пока отсутствует.",
            "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
            "Траектория является предварительным preview и не допущена к производственному использованию.",
        ),
    )


def generate_linear_slot_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    start_x_mm: float = -10.0,
    start_y_mm: float = 0.0,
    end_x_mm: float = 10.0,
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
    if not all(math.isfinite(float(v)) for v in values):
        raise ValueError("Координаты паза должны быть конечными числами.")
    xmin, xmax, ymin, ymax, _zmin, stock_top = bounds
    radius = tool.diameter_mm / 2.0
    if math.dist((start_x_mm, start_y_mm), (end_x_mm, end_y_mm)) <= 1e-9:
        raise ValueError("Начало и конец паза не должны совпадать.")
    for x, y in ((start_x_mm, start_y_mm), (end_x_mm, end_y_mm)):
        if not (xmin + radius <= x <= xmax - radius and ymin + radius <= y <= ymax - radius):
            raise ValueError("Паз с учётом радиуса фрезы выходит за границы заготовки.")
    levels = _levels(stock_top, total_depth_mm, depth_per_pass_mm)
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
    feed_rate_mm_min: float = 120.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Drill an explicit rectangular hole pattern; no CAD hole recognition."""
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Сверление первой версии поддерживает прямоугольную заготовку.")
    if tool.kind != "drill":
        raise ValueError("Для стратегии сверления выберите сверло.")
    numeric = (start_x_mm, start_y_mm, spacing_x_mm, spacing_y_mm,
               total_depth_mm, feed_rate_mm_min, rapid_rate_mm_min,
               safe_clearance_mm, minimum_skin_mm)
    if not all(math.isfinite(float(value)) for value in numeric):
        raise ValueError("Параметры сверления должны быть конечными числами.")
    if not isinstance(columns, int) or not isinstance(rows, int) or not (1 <= columns <= 50 and 1 <= rows <= 50):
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

    xmin, xmax, ymin, ymax, _zmin, stock_top = stock.bounds
    radius = tool.diameter_mm / 2.0
    holes = [
        (start_x_mm + col * spacing_x_mm, start_y_mm + row * spacing_y_mm)
        for row in range(rows) for col in range(columns)
    ]
    for x, y in holes:
        if not (xmin + radius <= x <= xmax - radius and ymin + radius <= y <= ymax - radius):
            raise ValueError("Отверстие с учётом радиуса сверла выходит за границы заготовки.")

    safe_z = stock_top + safe_clearance_mm
    target_z = stock_top - total_depth_mm
    current = (holes[0][0], holes[0][1], safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for x, y in holes:
        add((x, y, safe_z), "rapid")
        add((x, y, target_z), "cut", feed_rate_mm_min)
        add((x, y, safe_z), "rapid")

    return _finish(
        "Сверление — прямоугольный массив отверстий",
        moves,
        (target_z,),
        len(holes),
        0.0,
        feed_rate_mm_min,
        rapid_rate_mm_min,
        warnings=(
            "Координаты отверстий заданы прямоугольным массивом вручную; распознавание отверстий CAD не выполняется.",
            "Используется прямое сверление без цикла глубокого сверления и вывода стружки.",
            "Не проверяются пересечения с деталью, зажимами, державкой и кинематикой станка.",
            "Траектория является предварительным preview и требует независимой симуляции.",
        ),
    )
