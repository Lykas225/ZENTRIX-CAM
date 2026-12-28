from dataclasses import dataclass
import math
from numbers import Real
from typing import Literal

import pyvista as pv


StockKind = Literal["block", "cylinder"]
WCSMode = Literal["bottom_center", "top_center", "stock_center", "lower_corner"]


@dataclass(frozen=True)
class StockResult:
    geometry: pv.PolyData
    bounds: tuple[float, float, float, float, float, float]
    dimensions: tuple[float, float, float]
    center: tuple[float, float, float]
    kind: StockKind
    allowance: float
    model_bounds: tuple[float, float, float, float, float, float]


def _finite_number(value, message: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(message)
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(message) from None
    if not math.isfinite(result):
        raise ValueError(message)
    return result


def _finite_tuple(values, expected_length: int, message: str) -> tuple[float, ...]:
    try:
        raw_values = tuple(values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(message) from None
    if len(raw_values) != expected_length:
        raise ValueError(message)
    return tuple(_finite_number(value, message) for value in raw_values)


def create_stock(
    model: pv.DataSet,
    kind: StockKind = "block",
    allowance: float = 2.0,
) -> StockResult:
    """
    Build a display-only stock envelope around an imported 3D model.

    All geometry is normalized to millimetres before it reaches this function.
    """
    if kind not in ("block", "cylinder"):
        raise ValueError(f"Неизвестный тип заготовки: {kind}")
    if model is None or model.n_points == 0:
        raise ValueError("Сначала загрузите CAD-модель.")

    allowance = _finite_number(
        allowance, "Припуск должен быть конечным неотрицательным числом."
    )
    if allowance < 0:
        raise ValueError("Припуск должен быть конечным неотрицательным числом.")

    raw = _finite_tuple(
        model.bounds, 6, "Не удалось определить габариты модели."
    )
    xmin, xmax, ymin, ymax, zmin, zmax = raw
    sx, sy, sz = xmax - xmin, ymax - ymin, zmax - zmin
    if not all(math.isfinite(value) for value in (sx, sy, sz)):
        raise ValueError("Габариты модели выходят за допустимый числовой диапазон.")
    scale = max(sx, sy, sz, 1.0)
    if min(sx, sy, sz) <= 1e-9 * scale:
        raise ValueError(
            "У модели нулевая толщина по одной из осей. "
            "Для заготовки нужна объёмная 3D-модель."
        )

    # Halving before addition avoids overflowing the midpoint of large finite bounds.
    cx, cy, cz = (
        xmin / 2 + xmax / 2,
        ymin / 2 + ymax / 2,
        zmin / 2 + zmax / 2,
    )

    if kind == "cylinder":
        points = getattr(model, "points", None)
        if points is None:
            model_radius = math.hypot(sx / 2, sy / 2)
        else:
            try:
                radii = (
                    math.hypot(
                        _finite_number(point[0], "Координаты CAD-модели некорректны.") - cx,
                        _finite_number(point[1], "Координаты CAD-модели некорректны.") - cy,
                    )
                    for point in points
                )
                model_radius = max(radii)
            except (IndexError, OverflowError, TypeError, ValueError):
                raise ValueError("Координаты CAD-модели некорректны.") from None
        radius = model_radius + allowance
        height = sz + 2 * allowance
        if not all(math.isfinite(value) and value > 0 for value in (radius, height)):
            raise ValueError("Размеры цилиндрической заготовки выходят за допустимый диапазон.")
        geometry = pv.Cylinder(
            center=(cx, cy, cz),
            direction=(0.0, 0.0, 1.0),
            radius=radius,
            height=height,
            resolution=96,
            capping=True,
        )
        bounds = (
            cx - radius, cx + radius,
            cy - radius, cy + radius,
            zmin - allowance, zmax + allowance,
        )
        dimensions = (2 * radius, 2 * radius, height)
    elif kind == "block":
        bounds = (
            xmin - allowance, xmax + allowance,
            ymin - allowance, ymax + allowance,
            zmin - allowance, zmax + allowance,
        )
        dimensions = (
            sx + 2 * allowance,
            sy + 2 * allowance,
            sz + 2 * allowance,
        )
        center = (
            bounds[0] / 2 + bounds[1] / 2,
            bounds[2] / 2 + bounds[3] / 2,
            bounds[4] / 2 + bounds[5] / 2,
        )
        geometry = pv.Cube(
            center=center,
            x_length=dimensions[0],
            y_length=dimensions[1],
            z_length=dimensions[2],
        )
    if not all(math.isfinite(value) for value in (*bounds, *dimensions, cx, cy, cz)):
        raise ValueError("Размеры заготовки выходят за допустимый числовой диапазон.")
    if not all(value > 0 for value in dimensions):
        raise ValueError("Размеры заготовки должны быть больше нуля.")

    return StockResult(
        geometry=geometry,
        bounds=tuple(float(v) for v in bounds),
        dimensions=tuple(float(v) for v in dimensions),
        center=(float(cx), float(cy), float(cz)),
        kind=kind,
        allowance=allowance,
        model_bounds=raw,
    )


def get_wcs_origin(
    stock: StockResult,
    mode: WCSMode = "bottom_center",
) -> tuple[float, float, float]:
    """Return a display WCS origin on the calculated stock envelope."""
    if mode not in ("bottom_center", "top_center", "stock_center", "lower_corner"):
        raise ValueError(f"Неизвестное положение нуля: {mode}")
    bounds = _finite_tuple(
        stock.bounds, 6, "Габариты заготовки повреждены или некорректны."
    )
    center = _finite_tuple(
        stock.center, 3, "Центр заготовки повреждён или некорректен."
    )
    xmin, xmax, ymin, ymax, zmin, zmax = bounds
    cx, cy, cz = center

    if mode == "bottom_center":
        return cx, cy, zmin
    if mode == "top_center":
        return cx, cy, zmax
    if mode == "stock_center":
        return cx, cy, cz
    if mode == "lower_corner":
        return xmin, ymin, zmin

    raise ValueError(f"Неизвестное положение нуля: {mode}")
