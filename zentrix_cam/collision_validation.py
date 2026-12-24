"""Conservative 3-axis swept-envelope checks against axis-aligned fixtures.

This is not solid-model collision detection or machine-kinematics simulation.
The cutter and holder are represented by vertical cylinders swept along each
linear toolpath move; fixture geometry is represented by axis-aligned boxes.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

from zentrix_cam.cam_library import ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


_TOL = 1e-7


@dataclass(frozen=True)
class FixtureBox:
    """Axis-aligned clamp/fixture box in the same XYZ millimetre frame as CAM."""

    fixture_id: str
    name: str
    bounds: tuple[float, float, float, float, float, float]

    def validate(self) -> None:
        if not self.fixture_id.strip() or not self.name.strip():
            raise ValueError("Зажим должен иметь ID и название.")
        if len(self.bounds) != 6:
            raise ValueError(f"Зажим «{self.name}»: ожидались шесть границ.")
        values = tuple(float(v) for v in self.bounds)
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f"Зажим «{self.name}»: границы должны быть конечными.")
        if not (values[0] < values[1] and values[2] < values[3] and values[4] < values[5]):
            raise ValueError(f"Зажим «{self.name}»: размеры должны быть положительными.")


@dataclass(frozen=True)
class CollisionIssue:
    move_index: int
    component: str
    fixture_id: str
    fixture_name: str
    message: str


@dataclass(frozen=True)
class CollisionReport:
    checked_moves: int
    issues: tuple[CollisionIssue, ...]
    warnings: tuple[str, ...]

    @property
    def is_clear(self) -> bool:
        return not self.issues


def _point_rect_distance(x: float, y: float, rect: tuple[float, float, float, float]) -> float:
    x0, x1, y0, y1 = rect
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return math.hypot(dx, dy)


def _orientation(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_intersect(a, b, c, d) -> bool:
    o1, o2 = _orientation(a, b, c), _orientation(a, b, d)
    o3, o4 = _orientation(c, d, a), _orientation(c, d, b)
    if ((o1 > _TOL and o2 < -_TOL) or (o1 < -_TOL and o2 > _TOL)) and (
        (o3 > _TOL and o4 < -_TOL) or (o3 < -_TOL and o4 > _TOL)
    ):
        return True
    def on_segment(p, q, r):
        return (
            min(p[0], r[0]) - _TOL <= q[0] <= max(p[0], r[0]) + _TOL
            and min(p[1], r[1]) - _TOL <= q[1] <= max(p[1], r[1]) + _TOL
            and abs(_orientation(p, r, q)) <= _TOL
        )
    return (
        (abs(o1) <= _TOL and on_segment(a, c, b))
        or (abs(o2) <= _TOL and on_segment(a, d, b))
        or (abs(o3) <= _TOL and on_segment(c, a, d))
        or (abs(o4) <= _TOL and on_segment(c, b, d))
    )


def _segment_rect_distance(
    start: tuple[float, float],
    end: tuple[float, float],
    rect: tuple[float, float, float, float],
) -> float:
    x0, x1, y0, y1 = rect
    corners = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    edges = tuple((corners[i], corners[(i + 1) % 4]) for i in range(4))
    if _point_rect_distance(*start, rect) <= _TOL or _point_rect_distance(*end, rect) <= _TOL:
        return 0.0
    if any(_segments_intersect(start, end, a, b) for a, b in edges):
        return 0.0

    def point_segment_distance(p, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]
        denom = vx * vx + vy * vy
        if denom <= _TOL * _TOL:
            return math.dist(p, a)
        t = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / denom))
        return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))

    return min(
        *(_point_rect_distance(*start, rect), _point_rect_distance(*end, rect)),
        *(point_segment_distance(corner, start, end) for corner in corners),
    )


def check_fixture_collisions(
    toolpath: ToolpathResult,
    tool: ToolDefinition,
    stock: StockResult,
    fixtures: Sequence[FixtureBox],
    *,
    holder_diameter_mm: float,
    holder_length_mm: float,
    clearance_mm: float = 0.0,
) -> CollisionReport:
    """Check a conservative swept cutter/holder envelope against fixture boxes.

    Toolpath coordinates denote the cutter tip. The cutter shank is modelled
    from tip to tip+tool.stickout_mm; holder begins at that point. Because flute
    length and detailed holder profile are not in the tool library, this model
    deliberately errs on the conservative side.
    """
    tool.validate()
    holder_diameter = float(holder_diameter_mm)
    holder_length = float(holder_length_mm)
    clearance = float(clearance_mm)
    if not all(math.isfinite(v) for v in (holder_diameter, holder_length, clearance)):
        raise ValueError("Размеры державки и зазор должны быть конечными числами.")
    if holder_diameter <= 0 or holder_length <= 0 or clearance < 0:
        raise ValueError("Диаметр и длина державки должны быть положительными, зазор — неотрицательным.")
    if not toolpath.moves:
        raise ValueError("Траектория пуста.")
    fixture_list = tuple(fixtures)
    ids = set()
    for fixture in fixture_list:
        fixture.validate()
        if fixture.fixture_id in ids:
            raise ValueError(f"Повторяется ID зажима: {fixture.fixture_id}.")
        ids.add(fixture.fixture_id)

    tool_radius = float(tool.diameter_mm) / 2.0 + clearance
    holder_radius = holder_diameter / 2.0 + clearance
    stickout = float(tool.stickout_mm)
    issues = []
    for move_index, move in enumerate(toolpath.moves, start=1):
        try:
            start = tuple(float(v) for v in move.start)
            end = tuple(float(v) for v in move.end)
        except (TypeError, ValueError):
            raise ValueError(f"Движение {move_index}: некорректные координаты.") from None
        if len(start) != 3 or len(end) != 3 or not all(
            math.isfinite(v) for v in (*start, *end)
        ):
            raise ValueError(f"Движение {move_index}: нужны конечные координаты XYZ.")

        xy_path = ((start[0], start[1]), (end[0], end[1]))
        tip_z_min, tip_z_max = sorted((start[2], end[2]))
        # The holder must remain clear of the imported part envelope. The
        # model is represented by its AABB here, so this may report a
        # conservative false positive for non-box-shaped CAD geometry.
        mx0, mx1, my0, my1, mz0, mz1 = tuple(float(v) for v in stock.model_bounds)
        holder_z_min = tip_z_min + stickout
        holder_z_max = tip_z_max + stickout + holder_length
        part_xy_distance = _segment_rect_distance(
            *xy_path,
            (mx0 - holder_radius, mx1 + holder_radius, my0 - holder_radius, my1 + holder_radius),
        )
        if (
            part_xy_distance <= _TOL
            and holder_z_min <= mz1 + _TOL
            and holder_z_max >= mz0 - _TOL
        ):
            issues.append(CollisionIssue(
                move_index, "part-clearance", "cad-model", "CAD-модель",
                f"Движение {move_index}: державка может задеть габарит CAD-модели.",
            ))

        for fixture in fixture_list:
            fx0, fx1, fy0, fy1, fz0, fz1 = fixture.bounds
            xy_distance = _segment_rect_distance(
                *xy_path, (fx0 - tool_radius, fx1 + tool_radius, fy0 - tool_radius, fy1 + tool_radius)
            )
            # The expanded rectangle test is a conservative square-corner
            # approximation to a circular cutter around the fixture footprint.
            if xy_distance <= _TOL and tip_z_min <= fz1 + _TOL and tip_z_max + stickout >= fz0 - _TOL:
                issues.append(CollisionIssue(
                    move_index, "cutter", fixture.fixture_id, fixture.name,
                    f"Движение {move_index}: возможное столкновение режущей части с «{fixture.name}».",
                ))

            holder_z_min = tip_z_min + stickout
            holder_z_max = tip_z_max + stickout + holder_length
            holder_xy_distance = _segment_rect_distance(
                *xy_path,
                (fx0 - holder_radius, fx1 + holder_radius, fy0 - holder_radius, fy1 + holder_radius),
            )
            if (
                holder_xy_distance <= _TOL
                and holder_z_min <= fz1 + _TOL
                and holder_z_max >= fz0 - _TOL
            ):
                issues.append(CollisionIssue(
                    move_index, "holder", fixture.fixture_id, fixture.name,
                    f"Движение {move_index}: возможное столкновение державки с «{fixture.name}».",
                ))

    return CollisionReport(
        checked_moves=len(toolpath.moves),
        issues=tuple(issues),
        warnings=(
            "Проверка использует цилиндрические огибающие и прямоугольные зажимы AABB; это консервативная предварительная проверка, не точная 3D-проверка solid-моделей.",
            "Державка проверяется относительно габаритного параллелепипеда CAD-модели; для сложной формы возможны консервативные ложные предупреждения.",
            "Геометрия держателя приближена цилиндром; фактическая длина режущей части, цанги, переходники, вылет и форма инструмента должны быть заданы по реальной оснастке.",
            "Кинематика, столкновения со шпинделем, столом, корпусом станка и приспособлениями вне списка зажимов не проверяются.",
        ),
    )
