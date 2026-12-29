"""Geometric and motion-safety checks for preview toolpaths.

This validates the neutral 3-axis move representation. It is not collision
detection, stock simulation, machine kinematics validation, or NC certification.
"""
from __future__ import annotations

import math

from zentrix_cam.cam_library import MachinePreset, ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


_TOL = 1e-7
_MAX_RAMP_ANGLE_DEG = 3.0


def _finite_number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: требуется числовое значение.")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label}: требуется конечное число.") from None
    if not math.isfinite(number):
        raise ValueError(f"{label}: требуется конечное число.")
    return number


def validate_toolpath_result(
    toolpath: ToolpathResult,
    stock: StockResult,
    tool: ToolDefinition,
    machine: MachinePreset,
    *,
    safe_clearance_mm: float,
    spindle_rpm: float | None = None,
) -> None:
    """Reject malformed, disconnected, out-of-stock, or unsafe preview moves."""
    tool.validate()
    clearance = _finite_number(safe_clearance_mm, "Безопасный зазор")
    if clearance <= 0:
        raise ValueError("Безопасный зазор должен быть конечным числом больше нуля.")

    machine_values = (
        _finite_number(machine.max_feed_mm_min, "Максимальная подача станка"),
        _finite_number(machine.rapid_rate_mm_min, "Скорость быстрого хода станка"),
    )
    if not all(value > 0 for value in machine_values):
        raise ValueError("Ограничения подачи и быстрого хода станка должны быть положительными.")
    machine_rpm_limit = _finite_number(machine.max_spindle_rpm, "Предел оборотов станка")
    if machine_rpm_limit < 1:
        raise ValueError("Предел оборотов станка должен быть положительным.")
    if spindle_rpm is not None:
        rpm = _finite_number(spindle_rpm, "Обороты шпинделя")
        rpm_limit = min(_finite_number(tool.max_rpm, "Предел оборотов инструмента"), machine_rpm_limit)
        if rpm < 1:
            raise ValueError("Обороты шпинделя должны быть конечным положительным числом.")
        if rpm > rpm_limit:
            raise ValueError(
                f"Обороты шпинделя превышают предел инструмента или станка ({rpm_limit:.0f} об/мин)."
            )

    if not toolpath.moves:
        raise ValueError("Траектория пуста.")
    estimated_time = _finite_number(toolpath.estimated_time_seconds, "Оценка времени траектории")
    if estimated_time < 0:
        raise ValueError("Оценка времени траектории некорректна.")

    try:
        bounds = tuple(_finite_number(value, "Граница заготовки") for value in stock.bounds)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Границы заготовки содержат некорректные координаты.") from None
    if len(bounds) != 6:
        raise ValueError("Границы заготовки содержат некорректные координаты.")
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    radius = _finite_number(tool.diameter_mm, "Диаметр инструмента") / 2.0
    xlo, xhi = xmin + radius, xmax - radius
    ylo, yhi = ymin + radius, ymax - radius
    if stock.kind == "block":
        if xlo > xhi or ylo > yhi:
            raise ValueError("Инструмент не помещается внутри габаритов заготовки.")
        def point_fits_stock(x: float, y: float) -> bool:
            return (
                xlo - _TOL <= x <= xhi + _TOL
                and ylo - _TOL <= y <= yhi + _TOL
            )
    elif stock.kind == "cylinder":
        try:
            stock_radius = _finite_number(stock.dimensions[0], "Диаметр цилиндрической заготовки") / 2.0
            center_x = _finite_number(stock.center[0], "Центр цилиндрической заготовки X")
            center_y = _finite_number(stock.center[1], "Центр цилиндрической заготовки Y")
        except (IndexError, TypeError, ValueError):
            raise ValueError("Не удалось определить геометрию цилиндрической заготовки.") from None
        if (
            not math.isfinite(stock_radius)
            or stock_radius <= radius
            or not math.isfinite(center_x)
            or not math.isfinite(center_y)
        ):
            raise ValueError("Инструмент не помещается внутри цилиндрической заготовки.")
        usable_radius = stock_radius - radius
        def point_fits_stock(x: float, y: float) -> bool:
            return math.hypot(x - center_x, y - center_y) <= usable_radius + _TOL
    else:
        raise ValueError(f"Неподдерживаемый тип заготовки: {stock.kind!r}.")
    safe_z = zmax + clearance
    if not math.isfinite(safe_z):
        raise ValueError("Безопасная высота выходит за числовой диапазон.")
    feed_limit = min(
        _finite_number(tool.max_feed_mm_min, "Предел подачи инструмента"),
        machine_values[0],
    )

    previous_end = None
    cut_count = 0
    for index, move in enumerate(toolpath.moves, start=1):
        try:
            start = tuple(_finite_number(value, "Координата движения") for value in move.start)
            end = tuple(_finite_number(value, "Координата движения") for value in move.end)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"Движение {index}: координаты должны быть тройками чисел.") from None
        if len(start) != 3 or len(end) != 3:
            raise ValueError(f"Движение {index}: ожидались координаты X, Y, Z.")
        if not all(math.isfinite(value) for value in (*start, *end)):
            raise ValueError(f"Движение {index}: координаты должны быть конечными числами.")

        if previous_end is not None and math.dist(previous_end, start) > 1e-6:
            raise ValueError(f"Траектория разорвана перед движением {index}.")

        dx, dy, dz = (end[axis] - start[axis] for axis in range(3))
        changed_xy = abs(dx) > _TOL or abs(dy) > _TOL
        changed_z = abs(dz) > _TOL
        for point in (start, end):
            if not point_fits_stock(point[0], point[1]):
                raise ValueError(
                    f"Движение {index}: центр инструмента выходит за безопасную "
                    "границу заготовки с учётом её формы и радиуса инструмента."
                )

        if move.motion == "rapid":
            if changed_xy and changed_z:
                raise ValueError(
                    f"Быстрое движение {index} одновременно меняет Z и X/Y."
                )
            if changed_xy and (
                abs(start[2] - end[2]) > _TOL or
                start[2] < safe_z - _TOL
            ):
                raise ValueError(
                    f"Быстрое перемещение XY в движении {index} должно проходить "
                    "на безопасной высоте над заготовкой."
                )
            if not changed_xy and changed_z and dz < -_TOL:
                raise ValueError(
                    f"Быстрое движение {index} направлено вниз; вертикальное врезание должно быть подачей."
                )
        elif move.motion == "cut":
            cut_count += 1
            feed = _finite_number(move.feed_rate_mm_min, "Подача движения резания")
            if feed <= 0:
                raise ValueError(f"Движение резания {index}: подача должна быть положительной.")
            if feed > feed_limit + _TOL:
                raise ValueError(
                    f"Подача в движении {index} превышает предел инструмента или станка ({feed_limit:.1f} мм/мин)."
                )
            # Linear feed interpolation in X/Y/Z is supported for shallow ramp entry.
            # Upward Z cutting remains prohibited by the check below.
            if not changed_xy and not changed_z:
                raise ValueError(f"Движение резания {index} имеет нулевую длину.")
            if changed_z:
                if dz >= -_TOL:
                    raise ValueError(f"Врезание в движении {index} должно идти вниз по Z.")
                if not zmin - _TOL <= end[2] <= zmax + _TOL:
                    raise ValueError(f"Глубина резания в движении {index} выходит за границы заготовки.")
                if changed_xy:
                    horizontal_length = math.hypot(dx, dy)
                    ramp_angle_deg = math.degrees(
                        math.atan2(-dz, horizontal_length)
                    )
                    if ramp_angle_deg > _MAX_RAMP_ANGLE_DEG + 1e-9:
                        raise ValueError(
                            f"Угол рампового движения {index} составляет "
                            f"{ramp_angle_deg:.3f}° и превышает лимит "
                            f"{_MAX_RAMP_ANGLE_DEG:.1f}°."
                        )
            elif not zmin - _TOL <= start[2] <= zmax + _TOL:
                raise ValueError(f"Плоскость резания в движении {index} находится вне заготовки.")
        else:
            raise ValueError(f"Движение {index}: неизвестный тип перемещения.")

        previous_end = end

    if cut_count == 0:
        raise ValueError("Траектория не содержит движений резания.")

    for level in toolpath.pass_levels_mm:
        level = _finite_number(level, "Уровень обработки")
        if not zmin - _TOL <= level <= zmax + _TOL:
            raise ValueError("Уровень обработки выходит за границы заготовки.")
