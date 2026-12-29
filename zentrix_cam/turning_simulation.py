"""Axisymmetric remaining-stock profile preview for basic lathe operations.

This is a discretized radial/axial approximation. It is not a B-rep stock
model, cutter-envelope simulation, collision check or machine simulation.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
import pyvista as pv

from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


_TOL = 1e-7
_SUPPORTED = {"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}


@dataclass(frozen=True)
class TurningSimulationResult:
    """Axisymmetric radial profile of the remaining cylindrical stock."""

    mesh: pv.PolyData
    z_values_mm: np.ndarray
    outer_radius_mm: np.ndarray
    inner_radius_mm: np.ndarray
    initial_volume_mm3: float
    remaining_volume_mm3: float
    removed_volume_mm3: float
    warnings: tuple[str, ...]
    parting_gap_bands_mm: tuple[tuple[float, float], ...] = ()
    mesh_component_count: int = 1


def simulate_turning_stock_sequence(
    stock: StockResult,
    steps,
    *,
    resolution_mm: float = 0.5,
    max_z_samples: int = 4000,
    angular_segments: int = 48,
) -> TurningSimulationResult:
    """Simulate ordered (toolpath, operation_type, parameters) lathe previews."""
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Профильная симуляция точения поддерживает только цилиндрическую заготовку.")
    sequence = list(steps)
    if not sequence:
        raise ValueError("Для симуляции точения нужна хотя бы одна операция.")

    if isinstance(resolution_mm, bool) or not isinstance(resolution_mm, (int, float)):
        raise ValueError("Шаг осевой сетки должен быть конечным числом больше нуля.")
    try:
        resolution = float(resolution_mm)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Шаг осевой сетки должен быть конечным числом больше нуля.") from None
    if not math.isfinite(resolution) or resolution <= 0:
        raise ValueError("Шаг осевой сетки должен быть конечным числом больше нуля.")
    if isinstance(max_z_samples, bool) or not isinstance(max_z_samples, int) or max_z_samples < 2:
        raise ValueError("Лимит осевой сетки должен быть целым числом не меньше двух.")
    if isinstance(angular_segments, bool) or not isinstance(angular_segments, int) or angular_segments < 8:
        raise ValueError("Для вращательной сетки требуется не менее восьми угловых сегментов.")

    try:
        bounds = tuple(float(value) for value in stock.bounds)
        model_bounds = tuple(float(value) for value in stock.model_bounds)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Границы заготовки или CAD-модели содержат некорректные координаты.") from None
    if len(bounds) != 6 or len(model_bounds) != 6 or not all(
        math.isfinite(value) for value in (*bounds, *model_bounds)
    ):
        raise ValueError("Границы заготовки или CAD-модели содержат некорректные координаты.")
    stock_zmin, stock_zmax = bounds[4], bounds[5]
    model_zmin, model_zmax = model_bounds[4], model_bounds[5]
    try:
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        stock_radius = float(stock.dimensions[0]) / 2.0
    except (IndexError, OverflowError, TypeError, ValueError):
        raise ValueError("Центр или радиус заготовки содержит некорректные значения.") from None
    axial_spans = (stock_zmax - stock_zmin, model_zmax - model_zmin)
    if not all(math.isfinite(value) for value in axial_spans):
        raise ValueError("Размеры заготовки и CAD-модели должны быть конечными числами.")
    if stock_zmax <= stock_zmin or model_zmax <= model_zmin or stock_radius <= 0:
        raise ValueError("Размеры цилиндрической заготовки должны быть положительными.")
    if not all(math.isfinite(value) for value in (center_x, center_y, stock_radius)):
        raise ValueError("Центр или радиус заготовки содержит некорректные значения.")

    normalized_steps = []
    for index, step in enumerate(sequence, start=1):
        if not isinstance(step, (tuple, list)) or len(step) != 3:
            raise ValueError(
                f"Операция {index}: ожидалась тройка (траектория, тип, параметры)."
            )
        toolpath, operation_type, parameters = step
        if operation_type not in _SUPPORTED:
            raise ValueError(f"Операция {index}: неподдерживаемая стратегия точения.")
        if not isinstance(toolpath, ToolpathResult) or not toolpath.moves:
            raise ValueError(f"Операция {index}: отсутствует рассчитанная траектория.")
        if not isinstance(parameters, dict):
            raise ValueError(f"Операция {index}: параметры должны быть словарём.")
        normalized_steps.append((toolpath, operation_type, parameters))

    # Add exact cutoff-band boundaries before sampling so the mesh can split
    # at physical band edges instead of leaving a numerical bridge.
    raw_parting_bands: list[tuple[float, float]] = []
    for index, (_toolpath, operation_type, parameters) in enumerate(normalized_steps, start=1):
        if operation_type != "turning_parting":
            continue
        raw_start = parameters.get("parting_start_from_front_mm")
        raw_width = parameters.get("parting_width_mm")
        if (
            isinstance(raw_start, bool) or not isinstance(raw_start, (int, float))
            or isinstance(raw_width, bool) or not isinstance(raw_width, (int, float))
        ):
            raise ValueError(
                f"Операция {index}: для отрезки задайте осевой отступ и ширину инструмента."
            )
        try:
            parting_start = float(raw_start)
            parting_width = float(raw_width)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"Операция {index}: параметры отрезки некорректны.") from None
        if (
            not math.isfinite(parting_start) or not math.isfinite(parting_width)
            or parting_start < 0 or parting_width <= 0
            or parting_start + parting_width > model_zmax - model_zmin + _TOL
        ):
            raise ValueError(
                f"Операция {index}: отрезная полоса выходит за осевую длину CAD-модели."
            )
        band_low = model_zmin + parting_start
        band_high = band_low + parting_width
        if band_low < stock_zmin - _TOL or band_high > stock_zmax + _TOL:
            raise ValueError(
                f"Операция {index}: отрезная полоса выходит за границы цилиндрической заготовки."
            )
        raw_parting_bands.append((band_low, band_high))

    merged_parting_bands: list[tuple[float, float]] = []
    for band_low, band_high in sorted(raw_parting_bands):
        if merged_parting_bands and band_low <= merged_parting_bands[-1][1] + _TOL:
            previous_low, previous_high = merged_parting_bands[-1]
            merged_parting_bands[-1] = (previous_low, max(previous_high, band_high))
        else:
            merged_parting_bands.append((band_low, band_high))

    extra_z_values: list[float] = []
    for band_low, band_high in merged_parting_bands:
        if band_low > stock_zmin:
            extra_z_values.append(float(np.nextafter(band_low, -math.inf)))
        extra_z_values.append(band_low)
        extra_z_values.append(band_high)
        if band_high < stock_zmax:
            extra_z_values.append(float(np.nextafter(band_high, math.inf)))
    extra_z = np.unique(np.asarray(extra_z_values, dtype=np.float64))
    base_budget = max_z_samples - len(extra_z)
    if base_budget < 2:
        raise ValueError(
            "Лимит осевой сетки слишком мал для точного отображения границ отрезки."
        )
    sample_count = max(2, int(math.ceil((stock_zmax - stock_zmin) / resolution)) + 1)
    sample_count = min(sample_count, base_budget)
    base_z = np.linspace(stock_zmin, stock_zmax, sample_count, dtype=np.float64)
    z_values = np.unique(np.concatenate((base_z, extra_z)))
    if z_values.size > max_z_samples:
        raise ValueError("Отрезные зазоры превышают лимит осевой сетки.")
    outer = np.full(z_values.size, stock_radius, dtype=np.float64)
    inner = np.zeros(z_values.size, dtype=np.float64)
    parting_gap_mask = np.zeros(z_values.size, dtype=bool)
    for band_low, band_high in merged_parting_bands:
        parting_gap_mask |= (z_values >= band_low) & (z_values <= band_high)

    # The pre-bored hole is a user-supplied assumption, not CAD recognition.
    for index, (_toolpath, operation_type, parameters) in enumerate(normalized_steps, start=1):
        if operation_type != "turning_id":
            continue
        try:
            raw_diameter = parameters["initial_bore_diameter_mm"]
            raw_depth = parameters["bore_depth_mm"]
            if (
                isinstance(raw_diameter, bool) or not isinstance(raw_diameter, (int, float))
                or isinstance(raw_depth, bool) or not isinstance(raw_depth, (int, float))
            ):
                raise ValueError
            bore_diameter = float(raw_diameter)
            bore_depth = float(raw_depth)
        except (KeyError, OverflowError, TypeError, ValueError):
            raise ValueError(
                f"Операция {index}: для ID-расточки задайте исходный диаметр и глубину отверстия."
            ) from None
        if (
            not math.isfinite(bore_diameter) or not math.isfinite(bore_depth)
            or bore_diameter <= 0 or bore_diameter >= 2.0 * stock_radius
            or bore_depth <= 0 or bore_depth > model_zmax - model_zmin + _TOL
        ):
            raise ValueError(f"Операция {index}: исходное отверстие выходит за пределы заготовки.")
        hole_end = min(model_zmin + bore_depth, model_zmax)
        hole_mask = (z_values >= model_zmin - _TOL) & (z_values <= hole_end + _TOL)
        if not np.any(hole_mask):
            nearest = int(np.argmin(np.abs(z_values - (model_zmin + hole_end) / 2.0)))
            hole_mask[nearest] = True
        inner[hole_mask] = np.maximum(inner[hole_mask], bore_diameter / 2.0)

    initial_area = math.pi * (outer * outer - inner * inner)
    with np.errstate(over="ignore", invalid="ignore"):
        initial_volume = float(np.trapezoid(initial_area, z_values))
    if not math.isfinite(initial_volume):
        raise ValueError("Расчётный объём заготовки выходит за числовой диапазон.")
    current_zmin, current_zmax = stock_zmin, stock_zmax
    cut_count = 0

    for operation_index, (toolpath, operation_type, operation_parameters) in enumerate(
        normalized_steps, start=1
    ):
        for move_index, move in enumerate(toolpath.moves, start=1):
            if move.motion != "cut":
                continue
            try:
                start = tuple(float(value) for value in move.start)
                end = tuple(float(value) for value in move.end)
            except (OverflowError, TypeError, ValueError):
                raise ValueError(
                    f"Операция {operation_index}, движение {move_index}: координаты некорректны."
                ) from None
            if len(start) != 3 or len(end) != 3 or not all(
                math.isfinite(value) for value in (*start, *end)
            ):
                raise ValueError(
                    f"Операция {operation_index}, движение {move_index}: ожидались конечные XYZ-координаты."
                )
            sx, sy, sz = start
            ex, ey, ez = end
            if abs(sy - center_y) > _TOL or abs(ey - center_y) > _TOL:
                raise ValueError("Профильная симуляция поддерживает только ось вращения XZ.")
            dx, dz = ex - sx, ez - sz

            if operation_type == "turning_facing":
                if abs(dz) > _TOL or abs(dx) <= _TOL:
                    continue
                face_z = (sz + ez) / 2.0
                if abs(face_z - model_zmin) <= 1e-5:
                    current_zmin = max(current_zmin, face_z)
                elif abs(face_z - model_zmax) <= 1e-5:
                    current_zmax = min(current_zmax, face_z)
                else:
                    raise ValueError("Торцевание должно совпадать с передним или задним торцом CAD-модели.")
                cut_count += 1
                continue

            if operation_type == "turning_grooving":
                raw_start = operation_parameters.get("groove_start_from_front_mm")
                raw_width = operation_parameters.get("groove_width_mm")
                raw_count = operation_parameters.get("groove_count", 1)
                raw_pitch = operation_parameters.get("groove_pitch_mm")
                if (
                    isinstance(raw_start, bool) or not isinstance(raw_start, (int, float))
                    or isinstance(raw_width, bool) or not isinstance(raw_width, (int, float))
                    or isinstance(raw_count, bool) or not isinstance(raw_count, int)
                    or not 1 <= raw_count <= 50
                ):
                    raise ValueError(
                        f"Операция {operation_index}: для канавок нужны отступ, ширина и количество от 1 до 50."
                    )
                if raw_count > 1 and (
                    isinstance(raw_pitch, bool) or not isinstance(raw_pitch, (int, float))
                ):
                    raise ValueError(
                        f"Операция {operation_index}: для нескольких канавок нужен числовой межцентровый шаг."
                    )
                if raw_pitch is None:
                    raw_pitch = raw_width
                try:
                    groove_start = float(raw_start)
                    groove_width = float(raw_width)
                    groove_pitch = float(raw_pitch)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError(f"Операция {operation_index}: параметры канавки некорректны.") from None
                if (
                    not math.isfinite(groove_start)
                    or not math.isfinite(groove_width)
                    or not math.isfinite(groove_pitch)
                    or groove_start < 0 or groove_width <= 0 or groove_pitch <= 0
                    or (raw_count > 1 and groove_pitch <= groove_width + 1e-6)
                    or groove_start + groove_width + (raw_count - 1) * groove_pitch
                    > model_zmax - model_zmin + _TOL
                ):
                    raise ValueError(
                        f"Операция {operation_index}: позиции канавок пересекаются или выходят за длину CAD-модели."
                    )
                groove_bands = tuple(
                    (
                        model_zmin + groove_start + groove_index * groove_pitch,
                        model_zmin + groove_start + groove_index * groove_pitch + groove_width,
                        model_zmin + groove_start + groove_index * groove_pitch + groove_width / 2.0,
                    )
                    for groove_index in range(raw_count)
                )
                start_radius = sx - center_x
                end_radius = ex - center_x
                groove_index, (groove_low, groove_high, groove_center) = min(
                    enumerate(groove_bands),
                    key=lambda item: abs((sz + ez) / 2.0 - item[1][2]),
                )
                if (
                    abs(dz) > _TOL or dx >= -_TOL
                    or abs((sz + ez) / 2.0 - groove_center) > 1e-5
                    or abs(start_radius - stock_radius) > 1e-5
                    or end_radius <= 0 or end_radius >= stock_radius
                ):
                    raise ValueError(
                        f"Операция {operation_index}, движение {move_index}: "
                        "канавка должна быть радиальным plunge-проходом на одной из заданных осевых позиций."
                    )
                groove_mask = (
                    (z_values >= groove_low - _TOL)
                    & (z_values <= groove_high + _TOL)
                )
                if not np.any(groove_mask):
                    groove_mask[int(np.argmin(np.abs(z_values - groove_center)))] = True
                raw_allowance = getattr(stock, "allowance", 0.0)
                try:
                    allowance = float(raw_allowance)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError("Защитный припуск заготовки некорректен.") from None
                protected_radius = stock_radius - allowance + 0.5
                if (
                    not math.isfinite(allowance) or allowance < 0
                    or end_radius < protected_radius - max(_TOL, 0.001)
                ):
                    raise ValueError("Канавка пересекает защитную границу CAD-модели.")
                outer[groove_mask] = np.minimum(outer[groove_mask], end_radius)
                cut_count += 1
                continue

            if operation_type == "turning_threading":
                raw_major = operation_parameters.get("target_diameter_mm")
                raw_pitch = operation_parameters.get("thread_pitch_mm")
                raw_length = operation_parameters.get("thread_length_mm")
                if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (raw_major, raw_pitch, raw_length)):
                    raise ValueError(f"Операция {operation_index}: для резьбы задайте диаметр, шаг и длину.")
                try:
                    major, pitch, length = float(raw_major), float(raw_pitch), float(raw_length)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError(f"Операция {operation_index}: параметры резьбы некорректны.") from None
                if not all(math.isfinite(v) for v in (major, pitch, length)) or min(major, pitch, length) <= 0 or length > model_zmax - model_zmin + _TOL:
                    raise ValueError(f"Операция {operation_index}: параметры резьбы выходят за CAD-границы.")
                major_radius = major / 2.0
                expected_major = stock_radius - float(getattr(stock, "allowance", 0.0))
                root_radius = major_radius - 0.613435 * pitch
                if abs(major_radius - expected_major) > 0.001 or root_radius <= 0:
                    raise ValueError(f"Операция {operation_index}: номинальный диаметр или корень резьбы некорректны.")
                expected_end = model_zmin + length
                if abs(dx) > _TOL or abs(dz) <= _TOL or abs(sz - (model_zmin - float(operation_parameters.get("safe_clearance_mm", 5.0)))) > 1e-5 or abs(ez - expected_end) > 1e-5 or ez <= sz:
                    raise ValueError(f"Операция {operation_index}, движение {move_index}: осевой проход резьбы не совпадает с заданной длиной.")
                radius = (sx + ex) / 2.0 - center_x
                if radius < root_radius - 0.001 or radius > major_radius + 0.001:
                    raise ValueError(f"Операция {operation_index}: радиус прохода выходит за профиль резьбы.")
                mask = (z_values >= model_zmin - _TOL) & (z_values <= expected_end + _TOL)
                if np.any(mask):
                    outer[mask] = np.minimum(outer[mask], root_radius)
                    cut_count += 1
                continue

            if operation_type == "turning_parting":
                raw_start = operation_parameters.get("parting_start_from_front_mm")
                raw_width = operation_parameters.get("parting_width_mm")
                if (
                    isinstance(raw_start, bool) or not isinstance(raw_start, (int, float))
                    or isinstance(raw_width, bool) or not isinstance(raw_width, (int, float))
                ):
                    raise ValueError(
                        f"Операция {operation_index}: для отрезки задайте осевой отступ и ширину инструмента."
                    )
                try:
                    parting_start = float(raw_start)
                    parting_width = float(raw_width)
                except (OverflowError, TypeError, ValueError):
                    raise ValueError(f"Операция {operation_index}: параметры отрезки некорректны.") from None
                if (
                    not math.isfinite(parting_start) or not math.isfinite(parting_width)
                    or parting_start < 0 or parting_width <= 0
                    or parting_start + parting_width > model_zmax - model_zmin + _TOL
                ):
                    raise ValueError(
                        f"Операция {operation_index}: отрезная полоса выходит за осевую длину CAD-модели."
                    )
                band_low = model_zmin + parting_start
                band_high = band_low + parting_width
                band_center = (band_low + band_high) / 2.0
                parting_mask = (z_values >= band_low) & (z_values <= band_high)
                if not np.any(parting_mask):
                    raise ValueError(
                        f"Операция {operation_index}: осевая сетка не содержит заданную полосу отрезки."
                    )
                start_radius = sx - center_x
                end_radius = ex - center_x
                if (
                    abs(dz) > _TOL or dx >= -_TOL
                    or abs((sz + ez) / 2.0 - band_center) > 1e-5
                    or abs(start_radius - stock_radius) > 1e-5
                    or end_radius < -_TOL or end_radius >= stock_radius
                ):
                    raise ValueError(
                        f"Операция {operation_index}, движение {move_index}: "
                        "отрезка должна быть радиальным проходом от наружного диаметра к осевой линии на заданной позиции."
                    )
                # A complete cutoff removes the cross-section for this axial band.
                outer[parting_mask] = 0.0
                inner[parting_mask] = 0.0
                cut_count += 1
                continue

            if operation_type == "turning_od":
                if abs(dz) <= _TOL:
                    continue
                low = max(stock_zmin, min(sz, ez))
                high = min(stock_zmax, max(sz, ez))
                mask = (z_values >= low - _TOL) & (z_values <= high + _TOL)
                if np.any(mask):
                    radii = sx + dx * (z_values[mask] - sz) / dz - center_x
                    if (
                        not np.isfinite(radii).all()
                        or np.any(radii <= 0)
                        or np.any(radii > stock_radius + _TOL)
                    ):
                        raise ValueError(
                            "OD-проход выходит за радиальные границы цилиндрической заготовки."
                        )
                    outer[mask] = np.minimum(outer[mask], radii)
                    cut_count += 1
                continue

            # ID radial entry is at the front face; the axial feed establishes
            # the enlarged bore radius along the specified depth.
            if abs(dz) <= _TOL:
                if abs(dx) > _TOL:
                    face_z = (sz + ez) / 2.0
                    if abs(face_z - model_zmin) > 1e-5:
                        raise ValueError("ID-расточка поддерживает вход через передний торец.")
                    cut_count += 1
                continue
            low = max(model_zmin, min(sz, ez))
            high = min(model_zmax, max(sz, ez))
            mask = (z_values >= low - _TOL) & (z_values <= high + _TOL)
            if np.any(mask):
                radii = sx + dx * (z_values[mask] - sz) / dz - center_x
                if (
                    not np.isfinite(radii).all()
                    or np.any(radii <= 0)
                    or np.any(radii >= stock_radius)
                ):
                    raise ValueError(
                        "ID-проход выходит за радиальные границы цилиндрической заготовки."
                    )
                inner[mask] = np.maximum(inner[mask], radii)
                cut_count += 1

    if cut_count == 0:
        raise ValueError("В выбранных траекториях нет поддерживаемых движений резания.")
    if current_zmax <= current_zmin:
        raise ValueError("После торцевания длина остаточной заготовки стала неположительной.")

    active = (z_values >= current_zmin - _TOL) & (z_values <= current_zmax + _TOL)
    if np.count_nonzero(active) < 2:
        raise ValueError("Осевая сетка слишком грубая для отображения остаточной заготовки.")
    remaining_material = active & ~parting_gap_mask
    if np.any(inner[remaining_material] >= outer[remaining_material] - _TOL):
        raise ValueError("ID/OD траектории пересекают друг друга: остаточная стенка неположительна.")

    outer[~active] = 0.0
    inner[~active] = 0.0
    remaining_area = math.pi * (outer * outer - inner * inner)
    with np.errstate(over="ignore", invalid="ignore"):
        remaining_volume = float(np.trapezoid(remaining_area, z_values))
        removed_volume = max(0.0, initial_volume - remaining_volume)
    if not all(math.isfinite(value) for value in (remaining_volume, removed_volume)):
        raise ValueError("Расчётный объём снятого материала выходит за числовой диапазон.")
    if removed_volume <= _TOL:
        raise ValueError("При заданном разрешении сетки снятие материала не обнаружено.")

    render_z = z_values[active]
    render_outer = outer[active]
    render_inner = inner[active]
    render_gap_mask = parting_gap_mask[active]
    theta = np.linspace(0.0, 2.0 * math.pi, angular_segments, endpoint=False)
    valid_indices = np.flatnonzero(~render_gap_mask)
    if valid_indices.size < 2:
        raise ValueError("После отрезки в осевой сетке не осталось отображаемой части заготовки.")
    split_points = np.flatnonzero(np.diff(valid_indices) > 1) + 1
    axial_segments = np.split(valid_indices, split_points)
    mesh_parts = []
    for segment_indices in axial_segments:
        if segment_indices.size < 2:
            raise ValueError(
                "Остаточная часть короче разрешения осевой сетки; уменьшите шаг сетки."
            )
        segment_z = render_z[segment_indices]
        segment_outer = render_outer[segment_indices]
        segment_inner = render_inner[segment_indices]
        outer_grid = np.repeat(segment_outer[:, None], angular_segments, axis=1)
        inner_grid = np.repeat(np.maximum(segment_inner[:, None], 1e-4), angular_segments, axis=1)
        radii = np.stack((outer_grid, inner_grid), axis=-1)
        theta_grid = np.broadcast_to(theta[None, :, None], radii.shape)
        z_grid = np.broadcast_to(segment_z[:, None, None], radii.shape)
        x_grid = center_x + radii * np.cos(theta_grid)
        y_grid = center_y + radii * np.sin(theta_grid)
        segment_mesh = (
            pv.StructuredGrid(x_grid, y_grid, z_grid)
            .extract_surface()
            .triangulate()
            .clean()
        )
        if segment_mesh.n_cells:
            mesh_parts.append(segment_mesh)
    if not mesh_parts:
        raise ValueError("Не удалось построить mesh остаточной заготовки.")
    mesh = (
        mesh_parts[0]
        if len(mesh_parts) == 1
        else pv.merge(mesh_parts, merge_points=False)
    )
    connectivity = mesh.connectivity()
    mesh_component_count = len(np.unique(connectivity.cell_data["RegionId"]))

    for values in (render_z, render_outer, render_inner):
        values.setflags(write=False)
    return TurningSimulationResult(
        mesh=mesh,
        z_values_mm=render_z,
        outer_radius_mm=render_outer,
        inner_radius_mm=render_inner,
        initial_volume_mm3=initial_volume,
        remaining_volume_mm3=remaining_volume,
        removed_volume_mm3=removed_volume,
        warnings=(
            "Показан осесимметричный профиль остатка, построенный по дискретной осевой сетке.",
            "Исходное отверстие для ID-расточки берётся из введённых пользователем параметров; CAD-отверстия автоматически не распознаются.",
            "Не моделируются радиус вершины пластины, державка, револьвер, патрон, кулачки, задняя бабка и кинематика станка.",
            "Ширина наружной канавки берётся из ручного параметра; режущая кромка не моделируется.",
            "Резьба показывается осесимметрично по диаметру впадин; винтовая поверхность и шаг витка геометрически не моделируются.",
            (
                f"Отрезные зазоры: {len(merged_parting_bands)}; остаток показан как "
                f"{mesh_component_count} отдельных связных оболочек mesh. Это не B-rep сборка "
                "и не моделирование удержания/падения отделённой детали."
                if merged_parting_bands
                else "Операции отрезки в последовательности нет."
            ),
            "Это визуализация снятия материала, а не непрерывная проверка столкновений или безопасный машинный симулятор.",
        ),
        parting_gap_bands_mm=tuple(merged_parting_bands),
        mesh_component_count=mesh_component_count,
    )
