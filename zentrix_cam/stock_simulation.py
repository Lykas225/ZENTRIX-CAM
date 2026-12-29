"""Height-field preview of material remaining in rectangular 2.5D stock.

This is a discretized visualization of a flat-end mill's swept footprint.
Linear XYZ feed moves are represented by interpolating the cutter-bottom height
along their XY segment. It is not a boundary-representation stock model,
collision check, or machine simulation. Grid cells are only lowered when their
full half-diagonal fits inside the cutter radius, leaving a conservative
residual fringe near the edge of the swept footprint.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math

import numpy as np
import pyvista as pv

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


_TOL = 1e-7


@dataclass(frozen=True)
class StockSimulationResult:
    """Discrete top-surface representation of the remaining stock."""

    surface: pv.StructuredGrid
    x_values_mm: np.ndarray
    y_values_mm: np.ndarray
    height_map_mm: np.ndarray
    grid_spacing_mm: tuple[float, float]
    removed_volume_mm3: float
    removed_node_count: int
    warnings: tuple[str, ...]


def simulate_2p5d_stock_removal(
    stock: StockResult,
    tool: ToolDefinition,
    toolpath: ToolpathResult,
    *,
    resolution_mm: float = 0.5,
    max_grid_cells: int = 250_000,
    initial_height_map: np.ndarray | None = None,
    drill_point_angle_deg: float = 118.0,
) -> StockSimulationResult:
    """Approximate remaining stock from flat-end-mill paths, ramps, or drilled holes."""
    tool.validate()
    if stock.kind != "block":
        raise ValueError("Высотная визуализация первой версии поддерживает только прямоугольную заготовку.")
    if tool.kind not in {"end_mill", "drill"}:
        raise ValueError("Высотная визуализация поддерживает плоскую концевую фрезу или сверло.")
    if isinstance(resolution_mm, bool) or not isinstance(resolution_mm, (int, float)):
        raise ValueError("Шаг высотной сетки должен быть конечным числом больше нуля.")
    try:
        resolution = float(resolution_mm)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Шаг высотной сетки должен быть конечным числом больше нуля.") from None
    if not math.isfinite(resolution) or resolution <= 0:
        raise ValueError("Шаг высотной сетки должен быть конечным числом больше нуля.")
    if isinstance(max_grid_cells, bool) or not isinstance(max_grid_cells, int) or max_grid_cells < 4:
        raise ValueError("Лимит ячеек сетки должен быть целым числом не меньше четырёх.")
    if not toolpath.moves:
        raise ValueError("Для визуализации нужна рассчитанная траектория.")

    try:
        bounds = tuple(float(value) for value in stock.bounds)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Границы заготовки содержат некорректные координаты.") from None
    if len(bounds) != 6 or not all(math.isfinite(value) for value in bounds):
        raise ValueError("Границы заготовки содержат некорректные координаты.")
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    width, height, depth = xmax - xmin, ymax - ymin, zmax - zmin
    if not all(math.isfinite(value) for value in (width, height, depth)):
        raise ValueError("Размеры заготовки должны быть конечными числами.")
    if width <= 0 or height <= 0 or depth <= 0:
        raise ValueError("Размеры прямоугольной заготовки должны быть положительными.")

    nx = max(2, int(math.ceil(width / resolution)) + 1)
    ny = max(2, int(math.ceil(height / resolution)) + 1)
    if (nx - 1) * (ny - 1) > max_grid_cells:
        scale = math.sqrt(((nx - 1) * (ny - 1)) / max_grid_cells)
        resolution *= scale
        nx = max(2, int(math.ceil(width / resolution)) + 1)
        ny = max(2, int(math.ceil(height / resolution)) + 1)
        while (nx - 1) * (ny - 1) > max_grid_cells:
            resolution *= 1.01
            nx = max(2, int(math.ceil(width / resolution)) + 1)
            ny = max(2, int(math.ceil(height / resolution)) + 1)

    x_values = np.linspace(xmin, xmax, nx, dtype=np.float64)
    y_values = np.linspace(ymin, ymax, ny, dtype=np.float64)
    dx = float(x_values[1] - x_values[0])
    dy = float(y_values[1] - y_values[0])
    cell_half_diagonal = math.hypot(dx, dy) / 2.0
    cutter_radius = float(tool.diameter_mm) / 2.0
    conservative_radius = cutter_radius - cell_half_diagonal
    if conservative_radius <= _TOL:
        raise ValueError(
            "Сетка слишком грубая для выбранного диаметра инструмента. "
            "Уменьшите шаг сетки или увеличьте лимит ячеек."
        )
    drill_tan_half_angle = None
    if tool.kind == "drill":
        if isinstance(drill_point_angle_deg, bool) or not isinstance(drill_point_angle_deg, (int, float)):
            raise ValueError("Угол вершины сверла должен быть конечным числом от 0 до 180 градусов.")
        try:
            drill_point_angle = float(drill_point_angle_deg)
        except (OverflowError, TypeError, ValueError):
            raise ValueError("Угол вершины сверла должен быть конечным числом от 0 до 180 градусов.") from None
        if not math.isfinite(drill_point_angle) or not 0.0 < drill_point_angle < 180.0:
            raise ValueError("Угол вершины сверла должен быть конечным числом от 0 до 180 градусов.")
        drill_tan_half_angle = math.tan(math.radians(drill_point_angle / 2.0))

    if initial_height_map is None:
        heights = np.full((ny, nx), zmax, dtype=np.float64)
    else:
        initial = np.asarray(initial_height_map, dtype=np.float64)
        if initial.shape != (ny, nx):
            raise ValueError("Начальная высотная карта не совпадает с размером сетки заготовки.")
        if not np.all(np.isfinite(initial)):
            raise ValueError("Начальная высотная карта содержит неконечные значения.")
        if np.any(initial < zmin - _TOL) or np.any(initial > zmax + _TOL):
            raise ValueError("Начальная высотная карта выходит за границы заготовки.")
        heights = initial.copy()
    initial_heights = heights.copy()
    x_tol = max(dx, 1.0) * 1e-6
    y_tol = max(dy, 1.0) * 1e-6
    cut_segments = 0
    ramp_segment_count = 0
    removed_nodes = 0

    for index, move in enumerate(toolpath.moves, start=1):
        if move.motion != "cut":
            continue
        try:
            start = tuple(float(value) for value in move.start)
            end = tuple(float(value) for value in move.end)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"Движение {index}: координаты не являются числовыми тройками.") from None
        if len(start) != 3 or len(end) != 3:
            raise ValueError(f"Движение {index}: ожидались координаты X, Y, Z.")
        if not all(math.isfinite(value) for value in (*start, *end)):
            raise ValueError(f"Движение {index}: координаты должны быть конечными числами.")

        sx, sy, sz = start
        ex, ey, ez = end
        xy_changed = abs(ex - sx) > _TOL or abs(ey - sy) > _TOL
        z_changed = abs(ez - sz) > _TOL
        if tool.kind == "drill":
            if xy_changed:
                raise ValueError(f"Движение {index}: сверление в высотной модели должно идти строго по Z.")
            if not z_changed or ez >= sz - _TOL:
                raise ValueError(f"Движение {index}: ход сверления должен быть вертикальным и направленным вниз.")
        elif xy_changed and z_changed:
            ramp_segment_count += 1
        if min(sz, ez) < zmin - _TOL:
            raise ValueError(f"Движение {index}: резание уходит ниже нижней границы заготовки.")
        # Vertical approach moves are tagged as cut by the path generators, but
        # the portion above the stock top is air travel and must not be rejected
        # or counted as removed material. Clip only that upper segment.
        if min(sz, ez) > zmax + _TOL:
            continue
        clipped_sz = min(sz, zmax)
        clipped_ez = min(ez, zmax)
        if not (
            xmin + cutter_radius - x_tol <= sx <= xmax - cutter_radius + x_tol and
            xmin + cutter_radius - x_tol <= ex <= xmax - cutter_radius + x_tol and
            ymin + cutter_radius - y_tol <= sy <= ymax - cutter_radius + y_tol and
            ymin + cutter_radius - y_tol <= ey <= ymax - cutter_radius + y_tol
        ):
            raise ValueError(f"Движение {index}: инструмент выходит за боковые границы заготовки.")

        local_x0 = max(0, int(np.searchsorted(x_values, min(sx, ex) - conservative_radius, side="left")))
        local_x1 = min(nx, int(np.searchsorted(x_values, max(sx, ex) + conservative_radius, side="right")))
        local_y0 = max(0, int(np.searchsorted(y_values, min(sy, ey) - conservative_radius, side="left")))
        local_y1 = min(ny, int(np.searchsorted(y_values, max(sy, ey) + conservative_radius, side="right")))
        if local_x0 >= local_x1 or local_y0 >= local_y1:
            continue

        local_x, local_y = np.meshgrid(
            x_values[local_x0:local_x1],
            y_values[local_y0:local_y1],
            indexing="xy",
        )
        vx, vy = ex - sx, ey - sy
        length_squared = vx * vx + vy * vy
        if length_squared <= _TOL * _TOL:
            projection = np.zeros_like(local_x)
            closest_x = np.full_like(local_x, sx)
            closest_y = np.full_like(local_y, sy)
        else:
            projection = np.clip(
                ((local_x - sx) * vx + (local_y - sy) * vy) / length_squared,
                0.0,
                1.0,
            )
            closest_x = sx + projection * vx
            closest_y = sy + projection * vy

        distance_squared = (local_x - closest_x) ** 2 + (local_y - closest_y) ** 2
        mask = distance_squared <= conservative_radius * conservative_radius + _TOL
        ramp_projection = projection
        if xy_changed and z_changed:
            half_chord = np.sqrt(
                np.maximum(
                    0.0,
                    conservative_radius * conservative_radius - distance_squared,
                ) / length_squared
            )
            # Z decreases along a valid ramp, so the furthest covered point
            # along the move is the lowest cutter-bottom position for the node.
            ramp_projection = np.clip(projection + half_chord, 0.0, 1.0)
        local_heights = heights[local_y0:local_y1, local_x0:local_x1]
        before = local_heights.copy()
        if tool.kind == "drill":
            radial_distance = np.sqrt(distance_squared)
            drill_floor = np.minimum(
                clipped_ez + radial_distance / drill_tan_half_angle,
                zmax,
            )
            np.minimum(local_heights, drill_floor, out=local_heights, where=mask)
        else:
            if xy_changed:
                # A ramp lowers the tool bottom linearly along the XY segment.
                # Use the original Z endpoints and clip only against stock top,
                # so any part of the move above the stock removes no material.
                cut_floor = np.minimum(sz + ramp_projection * (ez - sz), zmax)
            else:
                cut_floor = min(clipped_sz, clipped_ez)
            np.minimum(local_heights, cut_floor, out=local_heights, where=mask)
        removed_nodes += int(np.count_nonzero(local_heights < before - _TOL))
        cut_segments += 1

    if cut_segments == 0 or (removed_nodes == 0 and initial_height_map is None):
        raise ValueError("Траектория не удаляет материал в пределах разрешения высотной сетки.")

    grid_x, grid_y = np.meshgrid(x_values, y_values, indexing="xy")
    surface = pv.StructuredGrid(grid_x, grid_y, heights)
    surface.point_data["remaining_height_mm"] = heights.ravel(order="F")

    removed_depth = initial_heights - heights
    weights = np.ones_like(heights)
    weights[[0, -1], :] *= 0.5
    weights[:, [0, -1]] *= 0.5
    with np.errstate(over="ignore", invalid="ignore"):
        removed_volume = float(np.sum(removed_depth * weights) * dx * dy)
    if not math.isfinite(removed_volume):
        raise ValueError("Расчётный объём снятого материала выходит за числовой диапазон.")

    x_values.setflags(write=False)
    y_values.setflags(write=False)
    heights.setflags(write=False)

    return StockSimulationResult(
        surface=surface,
        x_values_mm=x_values,
        y_values_mm=y_values,
        height_map_mm=heights,
        grid_spacing_mm=(dx, dy),
        removed_volume_mm3=removed_volume,
        removed_node_count=removed_nodes,
        warnings=(
            "Дискретная высотная сетка показывает только верхнюю поверхность прямоугольной заготовки.",
            "Ячейки снижаются только там, где их полудиагональ целиком помещается в радиус фрезы; остаток у границы прохода может быть завышен.",
            (
                f"Сверло представлено идеальным конусом вершины с углом {drill_point_angle:g}°; канавки, перемычка и реальная геометрия сверла не моделируются."
                if tool.kind == "drill"
                else "Моделируется только плоская концевая фреза; державка, тиски и столкновения не моделируются."
            ),
        ) + (
            (
                f"Наклонных линейных проходов обработано: {ramp_segment_count}. Высота резания интерполируется вдоль XY-отрезка; это упрощённая 2.5D-аппроксимация.",
            ) if ramp_segment_count else ()
        ) + (
            "CAD-геометрия не вычитается из этой сетки. Это не симуляция полного объёма материала и не проверка безопасности станка.",
        ),
    )



def simulate_2p5d_stock_sequence(
    stock: StockResult,
    steps,
    *,
    resolution_mm: float = 0.5,
    max_grid_cells: int = 250_000,
    drill_point_angle_deg: float = 118.0,
) -> StockSimulationResult:
    """Simulate ordered (tool, toolpath[, drill_point_angle_deg]) steps cumulatively.

    Legacy two-item steps use the function-level default angle (118° by default).
    Three-item steps carry the included drill point angle for that operation.
    """
    sequence = list(steps)
    if not sequence:
        raise ValueError("Для последовательной симуляции нужна хотя бы одна операция.")

    current_height_map = None
    total_removed_volume = 0.0
    total_removed_nodes = 0
    results = []
    for index, step in enumerate(sequence, start=1):
        if not isinstance(step, (tuple, list)) or len(step) not in {2, 3}:
            raise ValueError(
                f"Операция {index}: ожидалась пара (инструмент, траектория) "
                "или тройка с углом вершины сверла."
            )
        tool, toolpath = step[:2]
        step_drill_angle = step[2] if len(step) == 3 else drill_point_angle_deg
        result = simulate_2p5d_stock_removal(
            stock,
            tool,
            toolpath,
            resolution_mm=resolution_mm,
            max_grid_cells=max_grid_cells,
            initial_height_map=current_height_map,
            drill_point_angle_deg=step_drill_angle,
        )
        current_height_map = result.height_map_mm
        total_removed_volume += result.removed_volume_mm3
        total_removed_nodes += result.removed_node_count
        results.append(result)

    final = results[-1]
    warnings = tuple(dict.fromkeys(
        warning for item in results for warning in item.warnings
    )) + ("Объём снятия суммирован по операциям последовательно; модель остаётся дискретной 2.5D-аппроксимацией.",)
    return replace(
        final,
        removed_volume_mm3=total_removed_volume,
        removed_node_count=total_removed_nodes,
        warnings=warnings,
    )
