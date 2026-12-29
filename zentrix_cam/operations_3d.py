"""Preview-only 3-axis Z-level roughing from a closed triangle mesh."""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
import pyvista as pv

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


_TOL = 1e-8
_MAX_GRID_CELLS = 250_000
_MAX_DEPTH_PASSES = 10_000
_MAX_TOOLPATH_MOVES = 200_000
_PLUNGE_FEED_FACTOR = 0.2


@dataclass(frozen=True)
class SurfaceHeightField:
    x_values_mm: np.ndarray
    y_values_mm: np.ndarray
    height_map_mm: np.ndarray
    grid_spacing_mm: tuple[float, float]
    covered_node_count: int
    warnings: tuple[str, ...]


def _finite_number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: требуется числовое значение.")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label}: требуется конечное число.") from None
    if not math.isfinite(result):
        raise ValueError(f"{label}: требуется конечное число.")
    return result


def _validated_surface(mesh: pv.DataSet, stock: StockResult) -> tuple[pv.PolyData, np.ndarray]:
    if mesh is None or getattr(mesh, "n_points", 0) < 4 or getattr(mesh, "n_cells", 0) < 4:
        raise ValueError("Для 3D Z-level требуется замкнутая CAD-поверхность.")
    surface = mesh.extract_surface().triangulate().clean()
    points = np.asarray(surface.points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or len(points) < 4 or not np.isfinite(points).all():
        raise ValueError("CAD-поверхность содержит некорректные XYZ-координаты.")
    raw_faces = np.asarray(surface.faces, dtype=np.int64)
    if raw_faces.size == 0 or raw_faces.size % 4:
        raise ValueError("CAD-поверхность должна состоять из треугольных граней.")
    faces = raw_faces.reshape((-1, 4))
    if not np.all(faces[:, 0] == 3):
        raise ValueError("Не удалось триангулировать CAD-поверхность.")
    triangles = faces[:, 1:]
    if np.any(triangles < 0) or np.any(triangles >= len(points)):
        raise ValueError("CAD-поверхность содержит некорректные индексы граней.")

    edges = np.concatenate(
        (triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]),
        axis=0,
    )
    edges.sort(axis=1)
    _unique_edges, edge_counts = np.unique(edges, axis=0, return_counts=True)
    if edge_counts.size == 0 or np.any(edge_counts != 2):
        raise ValueError(
            "Для 3D Z-level требуется замкнутая manifold-сетка без открытых и неманифолдных рёбер."
        )

    stock_bounds = tuple(_finite_number(v, "Граница заготовки") for v in stock.bounds)
    model_bounds = tuple(_finite_number(v, "Граница CAD-модели") for v in stock.model_bounds)
    if len(stock_bounds) != 6 or len(model_bounds) != 6:
        raise ValueError("Границы CAD-модели или заготовки заданы некорректно.")
    xmin, xmax, ymin, ymax, zmin, zmax = stock_bounds
    model_xmin, model_xmax, model_ymin, model_ymax, model_zmin, model_zmax = model_bounds
    tolerance = max(xmax - xmin, ymax - ymin, zmax - zmin, 1.0) * 1e-6
    sb = tuple(float(v) for v in surface.bounds)
    if len(sb) != 6 or not all(math.isfinite(v) for v in sb):
        raise ValueError("CAD-поверхность содержит некорректные габариты.")
    sxmin, sxmax, symin, symax, szmin, szmax = sb
    if (
        sxmin < model_xmin - tolerance or sxmax > model_xmax + tolerance
        or symin < model_ymin - tolerance or symax > model_ymax + tolerance
        or szmin < model_zmin - tolerance or szmax > model_zmax + tolerance
    ):
        raise ValueError("CAD-поверхность не совпадает с границами исходной модели заготовки.")
    if (
        sxmin < xmin - tolerance or sxmax > xmax + tolerance
        or symin < ymin - tolerance or symax > ymax + tolerance
        or szmin < zmin - tolerance or szmax > zmax + tolerance
    ):
        raise ValueError("CAD-поверхность выходит за границы заготовки.")
    tri_points = points[triangles]
    with np.errstate(over="ignore", invalid="ignore"):
        area2 = np.linalg.norm(np.cross(
            tri_points[:, 1] - tri_points[:, 0],
            tri_points[:, 2] - tri_points[:, 0],
        ), axis=1)
    if not np.isfinite(area2).all() or np.any(area2 <= tolerance * tolerance * 1e-12):
        raise ValueError("CAD-поверхность содержит вырожденные треугольники.")
    return surface, triangles


def sample_top_height_field(
    mesh: pv.DataSet,
    stock: StockResult,
    *,
    resolution_mm: float = 0.5,
    max_grid_cells: int = _MAX_GRID_CELLS,
) -> SurfaceHeightField:
    """Sample the highest triangle surface at each XY node; not exact B-rep data."""
    if stock.kind != "block":
        raise ValueError("3D Z-level preview первой версии поддерживает только прямоугольную заготовку.")
    resolution = _finite_number(resolution_mm, "Шаг 3D-сетки")
    if resolution <= 0:
        raise ValueError("Шаг 3D-сетки должен быть больше нуля.")
    if isinstance(max_grid_cells, bool) or not isinstance(max_grid_cells, int) or max_grid_cells < 4:
        raise ValueError("Лимит ячеек 3D-сетки должен быть целым числом не меньше четырёх.")

    surface, triangles = _validated_surface(mesh, stock)
    xmin, xmax, ymin, ymax, zmin, zmax = (
        _finite_number(v, "Граница заготовки") for v in stock.bounds
    )
    width, height = xmax - xmin, ymax - ymin
    if width <= 0 or height <= 0:
        raise ValueError("Габариты заготовки в XY должны быть положительными.")
    nx = max(2, int(math.ceil(width / resolution)) + 1)
    ny = max(2, int(math.ceil(height / resolution)) + 1)
    if (nx - 1) * (ny - 1) > max_grid_cells:
        raise ValueError(
            f"3D-сетка требует {(nx - 1) * (ny - 1):,} ячеек; лимит {max_grid_cells:,}. "
            "Увеличьте шаг сетки или уменьшите размер заготовки."
        )

    xs = np.linspace(xmin, xmax, nx, dtype=np.float64)
    ys = np.linspace(ymin, ymax, ny, dtype=np.float64)
    dx, dy = float(xs[1] - xs[0]), float(ys[1] - ys[0])
    heights = np.full((ny, nx), -np.inf, dtype=np.float64)
    covered = np.zeros((ny, nx), dtype=bool)
    points = np.asarray(surface.points, dtype=np.float64)
    det_tol = max(width, height, 1.0) ** 2 * 1e-14

    for indices in triangles:
        p0, p1, p2 = points[indices]
        x0, y0, z0 = p0
        x1, y1, z1 = p1
        x2, y2, z2 = p2
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) <= det_tol:  # vertical faces do not define a top XY envelope
            continue
        ix0 = max(0, int(np.searchsorted(xs, min(x0, x1, x2), side="left")) - 1)
        ix1 = min(nx, int(np.searchsorted(xs, max(x0, x1, x2), side="right")) + 1)
        iy0 = max(0, int(np.searchsorted(ys, min(y0, y1, y2), side="left")) - 1)
        iy1 = min(ny, int(np.searchsorted(ys, max(y0, y1, y2), side="right")) + 1)
        if ix0 >= ix1 or iy0 >= iy1:
            continue
        gx, gy = np.meshgrid(xs[ix0:ix1], ys[iy0:iy1], indexing="xy")
        rx, ry = gx - x0, gy - y0
        w1 = (rx * (y2 - y0) - ry * (x2 - x0)) / det
        w2 = ((x1 - x0) * ry - (y1 - y0) * rx) / det
        w0 = 1.0 - w1 - w2
        inside = (
            (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
            & (w0 <= 1.0 + 1e-9) & (w1 <= 1.0 + 1e-9) & (w2 <= 1.0 + 1e-9)
        )
        if not np.any(inside):
            continue
        z = w0 * z0 + w1 * z1 + w2 * z2
        local_h = heights[iy0:iy1, ix0:ix1]
        local_c = covered[iy0:iy1, ix0:ix1]
        np.maximum(local_h, z, out=local_h, where=inside)
        np.logical_or(local_c, inside, out=local_c)

    covered_count = int(np.count_nonzero(covered))
    if covered_count < 4:
        raise ValueError("Не удалось получить достаточное число узлов верхней поверхности.")
    heights[~covered] = zmin
    if not np.isfinite(heights).all() or np.any(heights < zmin - _TOL) or np.any(heights > zmax + _TOL):
        raise ValueError("Верхняя высотная сетка выходит за границы заготовки.")
    xs.setflags(write=False)
    ys.setflags(write=False)
    heights.setflags(write=False)
    return SurfaceHeightField(
        xs, ys, heights, (dx, dy), covered_count,
        (
            "Верхняя поверхность получена дискретной проекцией треугольной CAD-сетки на XY.",
            "Вертикальные стенки, поднутрения и обратные уклоны не представлены как отдельные 3D-грани.",
            "Сетка не является точной B-rep геометрией и может не обнаружить локальные пики между узлами.",
        ),
    )


def _square_max_filter(
    values: np.ndarray, *, radius_x: int, radius_y: int, boundary_value: float
) -> np.ndarray:
    """Square-neighbourhood maximum without an extra SciPy dependency."""
    ny, nx = values.shape
    padded = np.pad(
        values,
        ((radius_y, radius_y), (radius_x, radius_x)),
        mode="constant",
        constant_values=boundary_value,
    )
    horizontal = np.full((ny + 2 * radius_y, nx), -np.inf, dtype=np.float64)
    for offset in range(2 * radius_x + 1):
        np.maximum(horizontal, padded[:, offset:offset + nx], out=horizontal)
    result = np.full((ny, nx), -np.inf, dtype=np.float64)
    for offset in range(2 * radius_y + 1):
        np.maximum(result, horizontal[offset:offset + ny, :], out=result)
    return result


def generate_3d_roughing_toolpath(
    mesh: pv.DataSet,
    stock: StockResult,
    tool: ToolDefinition,
    *,
    stepover_percent: float = 40.0,
    depth_per_pass_mm: float = 1.0,
    feed_rate_mm_min: float = 500.0,
    rapid_rate_mm_min: float = 6000.0,
    safe_clearance_mm: float = 5.0,
    resolution_mm: float = 0.5,
    stock_to_leave_mm: float = 0.3,
    max_grid_cells: int = _MAX_GRID_CELLS,
    max_moves: int = _MAX_TOOLPATH_MOVES,
) -> ToolpathResult:
    """Generate a preview-only 3-axis Z-level raster on a sampled top envelope."""
    tool.validate()
    if tool.kind != "end_mill":
        raise ValueError("Для 3D Z-level требуется концевая фреза.")
    if not tool.center_cutting:
        raise ValueError("Для 3D Z-level требуется фреза с подтверждённым осевым врезанием.")
    if stock.kind != "block":
        raise ValueError("3D Z-level preview первой версии поддерживает только прямоугольную заготовку.")

    stepover = _finite_number(stepover_percent, "Перекрытие")
    stepdown = _finite_number(depth_per_pass_mm, "Глубина за проход")
    feed = _finite_number(feed_rate_mm_min, "Рабочая подача")
    rapid = _finite_number(rapid_rate_mm_min, "Скорость быстрого хода")
    clearance = _finite_number(safe_clearance_mm, "Безопасный зазор")
    leave = _finite_number(stock_to_leave_mm, "Припуск на чистовую")
    allowance = _finite_number(stock.allowance, "Припуск заготовки")
    if not 10.0 <= stepover <= 80.0:
        raise ValueError("Перекрытие 3D Z-level должно находиться в диапазоне 10–80%.")
    if stepdown <= 0 or feed <= 0 or rapid <= 0 or clearance <= 0:
        raise ValueError("Глубина за проход, подачи и безопасный зазор должны быть больше нуля.")
    if leave < 0 or leave > allowance + _TOL:
        raise ValueError("Припуск на чистовую должен быть от 0 до припуска заготовки.")
    if isinstance(max_moves, bool) or not isinstance(max_moves, int) or max_moves < 4:
        raise ValueError("Лимит перемещений должен быть целым числом не меньше четырёх.")

    field = sample_top_height_field(mesh, stock, resolution_mm=resolution_mm, max_grid_cells=max_grid_cells)
    xs, ys, heights = field.x_values_mm, field.y_values_mm, field.height_map_mm
    dx, dy = field.grid_spacing_mm
    xmin, xmax, ymin, ymax, zmin, zmax = (
        _finite_number(v, "Граница заготовки") for v in stock.bounds
    )
    radius = _finite_number(tool.diameter_mm, "Диаметр инструмента") / 2.0
    effective_radius = radius + math.hypot(dx, dy) / 2.0
    if (
        2.0 * effective_radius >= (xmax - xmin) - _TOL
        or 2.0 * effective_radius >= (ymax - ymin) - _TOL
    ):
        raise ValueError(
            "Консервативная XY-огибающая фрезы не помещается внутри прямоугольной заготовки. "
            "Выберите фрезу меньшего диаметра или увеличьте размер заготовки."
        )
    radius_x = max(1, int(math.ceil(effective_radius / dx)))
    radius_y = max(1, int(math.ceil(effective_radius / dy)))
    if radius_x >= len(xs) or radius_y >= len(ys):
        raise ValueError(
            "Консервативная XY-огибающая фрезы не помещается в дискретную сетку заготовки."
        )
    envelope = _square_max_filter(
        heights,
        radius_x=radius_x,
        radius_y=radius_y,
        boundary_value=zmax,
    ) + leave
    if not np.isfinite(envelope).all():
        raise ValueError("Не удалось построить конечную огибающую 3D Z-level.")
    minimum_floor = float(np.min(envelope))
    if not math.isfinite(minimum_floor) or minimum_floor < zmin - _TOL:
        raise ValueError("Нижняя граница 3D-огибающей выходит за заготовку.")
    if minimum_floor >= zmax + leave - _TOL:
        raise ValueError("Инструмент не помещается в рабочую область или не найден доступный участок.")

    pass_count = max(1, int(math.ceil((zmax - minimum_floor) / stepdown)))
    if pass_count > _MAX_DEPTH_PASSES:
        raise ValueError(f"Требуется {pass_count} Z-уровней; лимит {_MAX_DEPTH_PASSES}.")
    levels = []
    level = zmax - stepdown
    while level > minimum_floor + _TOL:
        levels.append(level)
        if len(levels) >= _MAX_DEPTH_PASSES:
            raise ValueError("Количество Z-уровней превышает безопасный предел.")
        level -= stepdown
    levels.append(minimum_floor)

    target_stepover = tool.diameter_mm * stepover / 100.0
    row_stride = max(1, int(math.floor(target_stepover / dy)))
    row_indices = list(range(0, len(ys), row_stride))
    if row_indices[-1] != len(ys) - 1:
        row_indices.append(len(ys) - 1)

    # Count candidate cutting lanes before allocating ToolpathMove objects.
    # Each lane can require at most four moves: approach, plunge, feed, retract.
    # Reject an over-budget plan before entering the nested level/row generation loop.
    planned_lanes = 0
    for z_level in levels:
        for row in row_indices:
            valid_columns = np.flatnonzero(envelope[row, :] <= z_level + _TOL)
            if valid_columns.size < 2:
                continue
            breaks = np.flatnonzero(np.diff(valid_columns) > 1) + 1
            starts = np.concatenate(([0], breaks))
            ends = np.concatenate((breaks - 1, [len(valid_columns) - 1]))
            planned_lanes += sum(
                int(last > first)
                for first, last in zip(
                    (int(valid_columns[index]) for index in starts),
                    (int(valid_columns[index]) for index in ends),
                )
            )
            if planned_lanes * 4 > max_moves:
                raise ValueError(
                    f"План 3D Z-level может потребовать до {planned_lanes * 4:,} "
                    f"перемещений; лимит {max_moves:,}. Увеличьте шаг сетки/перекрытия "
                    "или уменьшите глубину обработки."
                )
    if planned_lanes == 0:
        raise ValueError("Не найдено доступных участков для 3D Z-level обработки.")

    safe_z = zmax + clearance
    if not math.isfinite(safe_z):
        raise ValueError("Безопасная высота 3D Z-level выходит за числовой диапазон.")
    plunge_feed = feed * _PLUNGE_FEED_FACTOR
    if not math.isfinite(plunge_feed) or plunge_feed <= 0:
        raise ValueError("Подача вертикального врезания должна быть положительной.")

    moves: list[ToolpathMove] = []
    used_levels: list[float] = []
    lane_count = 0
    current_position: tuple[float, float, float] | None = None

    def append_move(start, end, motion: str, move_feed: float = 0.0) -> None:
        if len(moves) >= max_moves:
            raise ValueError(
                f"Расчёт превышает лимит {max_moves:,} перемещений. "
                "Увеличьте шаг сетки/перекрытия или уменьшите глубину."
            )
        moves.append(ToolpathMove(
            tuple(float(v) for v in start),
            tuple(float(v) for v in end),
            motion,
            float(move_feed),
        ))

    for z_level in levels:
        this_level_lanes = 0
        for row_number, row in enumerate(row_indices):
            valid_columns = np.flatnonzero(envelope[row, :] <= z_level + _TOL)
            if valid_columns.size < 2:
                continue
            breaks = np.flatnonzero(np.diff(valid_columns) > 1) + 1
            starts = np.concatenate(([0], breaks))
            ends = np.concatenate((breaks - 1, [len(valid_columns) - 1]))
            runs = []
            for run_start, run_end in zip(starts, ends):
                first = int(valid_columns[run_start])
                last = int(valid_columns[run_end])
                if last > first:
                    runs.append((first, last))
            if row_number % 2:
                runs.reverse()
                runs = [(last, first) for first, last in runs]

            for first, last in runs:
                y = float(ys[row])
                safe_start = (float(xs[first]), y, safe_z)
                cutting_start = (float(xs[first]), y, float(z_level))
                cutting_end = (float(xs[last]), y, float(z_level))
                safe_end = (float(xs[last]), y, safe_z)
                if current_position is not None and math.dist(current_position, safe_start) > _TOL:
                    append_move(current_position, safe_start, "rapid")
                if math.dist(safe_start, cutting_start) > _TOL:
                    append_move(safe_start, cutting_start, "cut", plunge_feed)
                if math.dist(cutting_start, cutting_end) > _TOL:
                    append_move(cutting_start, cutting_end, "cut", feed)
                if math.dist(cutting_end, safe_end) > _TOL:
                    append_move(cutting_end, safe_end, "rapid")
                current_position = safe_end
                this_level_lanes += 1
        if this_level_lanes:
            used_levels.append(float(z_level))
            lane_count += this_level_lanes

    if not moves or not used_levels:
        raise ValueError("Не удалось построить 3D Z-level проходы. Проверьте размер фрезы и заготовку.")
    cut_seconds = sum(
        math.dist(m.start, m.end) / m.feed_rate_mm_min * 60.0
        for m in moves if m.motion == "cut"
    )
    rapid_seconds = sum(
        math.dist(m.start, m.end) / rapid * 60.0
        for m in moves if m.motion == "rapid"
    )
    estimate = cut_seconds + rapid_seconds
    if not math.isfinite(estimate):
        raise ValueError("Оценка времени 3D Z-level выходит за числовой диапазон.")

    return ToolpathResult(
        name="3D Z-level черновая обработка · preview",
        moves=tuple(moves),
        pass_levels_mm=tuple(used_levels),
        lane_count=lane_count,
        stepover_mm=target_stepover,
        estimated_time_seconds=estimate,
        warnings=(
            "3-осевая траектория построена по дискретной верхней огибающей треугольной CAD-сетки.",
            "Квадратная максимальная огибающая вокруг фрезы может оставлять дополнительный материал у кромок.",
            "Поднутрения, обратные уклоны, скрытые полости и нижние поверхности не обрабатываются.",
            "Державка, шпиндель, зажимы, кинематика и непрерывная огибающая инструмента не моделируются.",
            "Траектория доступна только для просмотра: FANUC и Autodesk NC-экспорт заблокированы.",
        ) + field.warnings,
    )
