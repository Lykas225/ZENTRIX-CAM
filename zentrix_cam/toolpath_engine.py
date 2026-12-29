from dataclasses import dataclass
import math
from typing import Literal

import numpy as np
import pyvista as pv

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult


Motion = Literal["rapid", "cut"]

_MAX_TOOLPATH_MOVES = 200_000
_MAX_DEPTH_PASSES = 10_000
_MAX_RAMP_ANGLE_DEG = 3.0


@dataclass(frozen=True)
class ToolpathMove:
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    motion: Motion
    feed_rate_mm_min: float = 0.0


@dataclass(frozen=True)
class ToolpathResult:
    name: str
    moves: tuple[ToolpathMove, ...]
    pass_levels_mm: tuple[float, ...]
    lane_count: int
    stepover_mm: float
    estimated_time_seconds: float
    warnings: tuple[str, ...]


def generate_facing_toolpath(
    stock: StockResult,
    tool: ToolDefinition,
    *,
    stepover_percent: float = 40.0,
    total_depth_mm: float = 0.5,
    depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float = 500.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    spindle_rpm: int = 1000,
    minimum_skin_mm: float = 0.5,
    entry_mode: str = "vertical",
) -> ToolpathResult:
    """
    Generate a 3-axis face-raster preview with vertical or shallow-ramp entry.

    The final Z remains above the part's highest bounding-box point by
    minimum_skin_mm. This is a geometry preview, not production NC code.
    """
    tool.validate()
    if tool.kind not in ("end_mill", "face_mill"):
        raise ValueError("Для торцевания выберите концевую или торцевую фрезу.")
    if not isinstance(entry_mode, str) or entry_mode not in {"vertical", "ramp"}:
        raise ValueError("Режим захода при торцевании должен быть vertical или ramp.")
    if not tool.center_cutting and entry_mode != "ramp":
        raise ValueError(
            "Для вертикального врезания требуется инструмент с подтверждённой возможностью осевого врезания. "
            "Для инструмента без неё выберите рамповый заход."
        )
    if stock.kind != "block":
        raise ValueError("Первая версия торцевания поддерживает прямоугольную заготовку.")
    numeric_values = (
        stepover_percent, total_depth_mm, depth_per_pass_mm,
        feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm,
        minimum_skin_mm,
    )
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in numeric_values):
        raise ValueError("Параметры траектории должны быть конечными числами.")
    try:
        finite_values = tuple(float(value) for value in numeric_values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры траектории должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError("Параметры траектории должны быть конечными числами.")
    if isinstance(spindle_rpm, bool) or not isinstance(spindle_rpm, int):
        raise ValueError("Обороты шпинделя должны быть целым числом.")
    if not 10.0 <= stepover_percent <= 80.0:
        raise ValueError("Перекрытие должно находиться в диапазоне 10–80%.")
    if total_depth_mm <= 0 or depth_per_pass_mm <= 0:
        raise ValueError("Глубина и глубина за проход должны быть больше нуля.")
    if feed_rate_mm_min <= 0 or rapid_rate_mm_min <= 0 or spindle_rpm <= 0:
        raise ValueError("Подача, быстрый ход и обороты должны быть больше нуля.")
    if safe_clearance_mm <= 0 or minimum_skin_mm < 0:
        raise ValueError("Безопасный зазор должен быть больше нуля, остаточный слой неотрицателен.")

    allowance = float(stock.allowance)
    available_depth = allowance - minimum_skin_mm
    if available_depth <= 0 or total_depth_mm > available_depth + 1e-9:
        raise ValueError(
            f"Глубина ограничена припуском. Доступно не более "
            f"{max(0.0, available_depth):.3f} мм при остаточном слое "
            f"{minimum_skin_mm:.3f} мм."
        )

    xmin, xmax, ymin, ymax, _zmin, stock_top = stock.bounds
    model_top = float(stock.model_bounds[5])
    x0, x1 = xmin + tool.diameter_mm / 2, xmax - tool.diameter_mm / 2
    y0, y1 = ymin + tool.diameter_mm / 2, ymax - tool.diameter_mm / 2

    if x1 <= x0 or y1 <= y0:
        raise ValueError("Заготовка слишком мала для выбранного диаметра инструмента.")

    target_z = stock_top - total_depth_mm
    if target_z < model_top + minimum_skin_mm - 1e-9:
        raise ValueError("Траектория пересекает защитный слой над моделью.")

    stepover_mm = tool.diameter_mm * stepover_percent / 100.0
    y_span = y1 - y0
    x_span = x1 - x0
    try:
        lane_ratio = y_span / stepover_mm
        pass_ratio = total_depth_mm / depth_per_pass_mm
        if not math.isfinite(lane_ratio) or not math.isfinite(pass_ratio):
            raise ValueError
        lane_intervals = max(1, int(math.ceil(lane_ratio)))
        pass_count = max(1, int(math.ceil(pass_ratio)))
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Количество проходов торцевания выходит за допустимые пределы.") from None
    if pass_count > _MAX_DEPTH_PASSES:
        raise ValueError(
            f"Требуется {pass_count} проходов по глубине; лимит составляет {_MAX_DEPTH_PASSES}."
        )
    actual_stepover = y_span / lane_intervals
    estimated_moves = (lane_intervals + 1) * pass_count * (5 if entry_mode == "ramp" else 4) + 1
    if estimated_moves > _MAX_TOOLPATH_MOVES:
        raise ValueError(
            f"Расчёт требует около {estimated_moves} перемещений; лимит составляет "
            f"{_MAX_TOOLPATH_MOVES}. Увеличьте шаг или уменьшите глубину обработки."
        )
    lane_positions = tuple(y0 + actual_stepover * index for index in range(lane_intervals + 1))
    if entry_mode == "ramp":
        maximum_pass_drop = total_depth_mm / pass_count
        required_ramp_length = maximum_pass_drop / math.tan(math.radians(_MAX_RAMP_ANGLE_DEG))
        if required_ramp_length > x_span + 1e-9:
            raise ValueError(
                "Для рампового захода недостаточна длина прохода при ограничении 3°; "
                "уменьшите глубину за проход или используйте вертикальный заход."
            )
    pass_levels = tuple(
        stock_top - total_depth_mm * index / pass_count
        for index in range(1, pass_count + 1)
    )
    safe_z = stock_top + safe_clearance_mm

    moves: list[ToolpathMove] = []
    current = (x0, y0, safe_z)

    def add_move(end, motion, feed=0.0):
        nonlocal current
        end_point = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, end_point, motion, float(feed)))
        current = end_point

    previous_z = stock_top
    for level_index, z_level in enumerate(pass_levels):
        for lane_index, y in enumerate(lane_positions):
            forward = lane_index % 2 == 0
            start_x, end_x = (x0, x1) if forward else (x1, x0)
            add_move((start_x, y, safe_z), "rapid")
            if entry_mode == "ramp":
                # The previous level has already cleared this lane. Ramp to the
                # new depth, then reverse at constant Z to finish the full lane.
                add_move((start_x, y, previous_z), "cut", feed_rate_mm_min * 0.25)
                add_move((end_x, y, z_level), "cut", feed_rate_mm_min * 0.25)
                add_move((start_x, y, z_level), "cut", feed_rate_mm_min)
                add_move((start_x, y, safe_z), "rapid")
            else:
                add_move((start_x, y, z_level), "cut", feed_rate_mm_min * 0.25)
                add_move((end_x, y, z_level), "cut", feed_rate_mm_min)
                add_move((end_x, y, safe_z), "rapid")
        previous_z = z_level

    add_move((current[0], current[1], safe_z), "rapid")

    feed_seconds = 0.0
    rapid_length = 0.0
    for move in moves:
        length = math.dist(move.start, move.end)
        if move.motion == "cut":
            move_feed = move.feed_rate_mm_min or feed_rate_mm_min
            feed_seconds += length / move_feed * 60.0
        else:
            rapid_length += length

    estimated_seconds = (
        feed_seconds
        + rapid_length / rapid_rate_mm_min * 60.0
    )
    warnings = (
        "Траектория рассчитана по прямоугольной границе заготовки.",
        "Не учитываются тиски, прижимы, державка и кинематика станка.",
        "Подача и обороты являются расчётной оценкой и требуют проверки технологом.",
        (
            "Рамповый заход по каждой дорожке: линейное понижение не более 3° и "
            "обратный проход на конечной глубине. Проверьте допустимый угол, подачу "
            "и направление нагрузки по документации инструмента."
            if entry_mode == "ramp" else
            "Вертикальное врезание требует подтверждённой осевой режущей способности инструмента."
        ),
        "Это визуализация траектории, а не готовая программа ЧПУ.",
    )

    return ToolpathResult(
        name="Торцевание — растровая стратегия",
        moves=tuple(moves),
        pass_levels_mm=pass_levels,
        lane_count=len(lane_positions),
        stepover_mm=actual_stepover,
        estimated_time_seconds=estimated_seconds,
        warnings=warnings,
    )


def path_polydata(result: ToolpathResult, motion: Motion) -> pv.PolyData | None:
    """Convert selected movement segments into a PyVista line dataset."""
    points = []
    cells = []
    for move in result.moves:
        if move.motion != motion:
            continue
        index = len(points)
        points.extend((move.start, move.end))
        cells.extend((2, index, index + 1))

    if not cells:
        return None

    return pv.PolyData(
        np.asarray(points, dtype=float),
        lines=np.asarray(cells, dtype=np.int64),
    )
