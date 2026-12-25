from dataclasses import dataclass
import math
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


def create_stock(
    model: pv.DataSet,
    kind: StockKind = "block",
    allowance: float = 2.0,
) -> StockResult:
    """
    Build a display-only stock envelope around an imported 3D model.

    All geometry is normalized to millimetres before it reaches this function.
    """
    if model is None or model.n_points == 0:
        raise ValueError("Сначала загрузите CAD-модель.")

    allowance = float(allowance)
    if not math.isfinite(allowance) or allowance < 0:
        raise ValueError("Припуск должен быть конечным неотрицательным числом.")

    raw = tuple(float(value) for value in model.bounds)
    if len(raw) != 6 or not all(math.isfinite(value) for value in raw):
        raise ValueError("Не удалось определить габариты модели.")

    xmin, xmax, ymin, ymax, zmin, zmax = raw
    sx, sy, sz = xmax - xmin, ymax - ymin, zmax - zmin
    scale = max(sx, sy, sz, 1.0)
    if min(sx, sy, sz) <= 1e-9 * scale:
        raise ValueError(
            "У модели нулевая толщина по одной из осей. "
            "Для заготовки нужна объёмная 3D-модель."
        )

    cx, cy, cz = (xmin + xmax) / 2, (ymin + ymax) / 2, (zmin + zmax) / 2

    if kind == "cylinder":
        points = getattr(model, "points", None)
        if points is None:
            model_radius = math.hypot(sx / 2, sy / 2)
        else:
            model_radius = max(
                math.hypot(float(point[0]) - cx, float(point[1]) - cy)
                for point in points
            )
        radius = model_radius + allowance
        height = sz + 2 * allowance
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
            (bounds[0] + bounds[1]) / 2,
            (bounds[2] + bounds[3]) / 2,
            (bounds[4] + bounds[5]) / 2,
        )
        geometry = pv.Cube(
            center=center,
            x_length=dimensions[0],
            y_length=dimensions[1],
            z_length=dimensions[2],
        )
    else:
        raise ValueError(f"Неизвестный тип заготовки: {kind}")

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
    xmin, xmax, ymin, ymax, zmin, zmax = stock.bounds
    cx, cy, cz = stock.center

    if mode == "bottom_center":
        return cx, cy, zmin
    if mode == "top_center":
        return cx, cy, zmax
    if mode == "stock_center":
        return cx, cy, cz
    if mode == "lower_corner":
        return xmin, ymin, zmin

    raise ValueError(f"Неизвестное положение нуля: {mode}")
