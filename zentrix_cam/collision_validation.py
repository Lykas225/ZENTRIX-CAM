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

# Bound discrete 3D collision work so malformed/small tools cannot freeze the UI.
_MAX_MESH_COLLISION_POSES = 100_000
_MAX_MESH_INTERSECTION_TESTS = 200_000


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
        try:
            values = tuple(_finite_number(v, "Граница зажима") for v in self.bounds)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"Зажим «{self.name}»: границы должны быть конечными числами.") from None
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
    holder_diameter = _finite_number(holder_diameter_mm, "Диаметр державки")
    holder_length = _finite_number(holder_length_mm, "Длина державки")
    clearance = _finite_number(clearance_mm, "Зазор")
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

    tool_radius = _finite_number(tool.diameter_mm, "Диаметр инструмента") / 2.0 + clearance
    holder_radius = holder_diameter / 2.0 + clearance
    stickout = _finite_number(tool.stickout_mm, "Вылет инструмента")
    issues = []
    for move_index, move in enumerate(toolpath.moves, start=1):
        try:
            start = tuple(_finite_number(v, "Координата движения") for v in move.start)
            end = tuple(_finite_number(v, "Координата движения") for v in move.end)
        except (TypeError, ValueError, OverflowError):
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
        try:
            model_bounds = tuple(_finite_number(v, "Граница CAD-модели") for v in stock.model_bounds)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("Границы CAD-модели должны быть конечными числами.") from None
        if len(model_bounds) != 6:
            raise ValueError("Границы CAD-модели должны содержать шесть координат.")
        mx0, mx1, my0, my1, mz0, mz1 = model_bounds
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


@dataclass(frozen=True)
class MeshObstacle:
    """Closed triangle surface used as an imported fixture/obstacle mesh."""

    obstacle_id: str
    name: str
    geometry: object


def make_mesh_obstacle(
    obstacle_id: str,
    name: str,
    geometry,
    *,
    scale_to_mm: float = 1.0,
) -> MeshObstacle:
    """Copy, scale and validate an imported obstacle without mutating its source."""
    scale = _finite_number(scale_to_mm, "Масштаб 3D-препятствия")
    if scale <= 0:
        raise ValueError("Масштаб 3D-препятствия должен быть конечным и положительным.")
    try:
        scaled_geometry = geometry.copy(deep=True)
    except Exception as exc:
        raise ValueError(f"Не удалось скопировать геометрию 3D-препятствия: {exc}") from exc
    if scale != 1.0:
        scaled_geometry.points = scaled_geometry.points * scale
    obstacle = MeshObstacle(str(obstacle_id), str(name), scaled_geometry)
    _validated_obstacle_mesh(obstacle)
    return obstacle


def _validated_obstacle_mesh(obstacle: MeshObstacle):
    """Return a clean, triangulated closed PolyData obstacle surface."""
    import pyvista as pv

    if not obstacle.obstacle_id.strip() or not obstacle.name.strip():
        raise ValueError("3D-препятствие должно иметь ID и название.")
    if not isinstance(obstacle.geometry, pv.DataSet) or obstacle.geometry.n_points < 4:
        raise ValueError(f"3D-препятствие «{obstacle.name}»: отсутствует геометрия.")
    mesh = obstacle.geometry.extract_surface().triangulate().clean()
    if mesh.n_points < 4 or mesh.n_cells < 4:
        raise ValueError(f"3D-препятствие «{obstacle.name}»: недостаточно треугольников.")
    if not all(math.isfinite(float(v)) for v in mesh.bounds):
        raise ValueError(f"3D-препятствие «{obstacle.name}»: некорректные координаты.")
    if mesh.n_open_edges:
        raise ValueError(
            f"3D-препятствие «{obstacle.name}» не является замкнутой поверхностью. "
            "Закройте отверстия в CAD/mesh-редакторе и импортируйте снова."
        )
    return mesh


def _mesh_intersects(first, second) -> bool:
    """Use VTK's triangle-cell collision filter for two closed surface meshes."""
    from vtkmodules.vtkCommonTransforms import vtkTransform
    from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter

    collision = vtkCollisionDetectionFilter()
    # VTK requires an explicit transform (or matrix) for each input.
    # Identity transforms keep both meshes in the shared CAM coordinate frame.
    first_transform = vtkTransform()
    first_transform.Identity()
    second_transform = vtkTransform()
    second_transform.Identity()
    collision.SetTransform(0, first_transform)
    collision.SetTransform(1, second_transform)
    collision.SetInputData(0, first)
    collision.SetInputData(1, second)
    collision.SetCollisionModeToAllContacts()
    collision.SetBoxTolerance(0.0)
    collision.SetCellTolerance(0.0)
    collision.SetNumberOfCellsPerNode(2)
    collision.Update()
    if collision.GetNumberOfContacts() > 0:
        return True

    # Surface intersection alone misses full containment (for example, a
    # small clamp fully inside the cutter envelope). Check vertices in both
    # directions using VTK's closed-surface point classifier.
    first_inside_second = first.select_enclosed_points(
        second, tolerance=1e-8, check_surface=True
    )["SelectedPoints"]
    if any(bool(value) for value in first_inside_second):
        return True
    # The generated cutter/holder cylinders can retain a seam that VTK
    # reports as an open edge after triangulation. The obstacle itself was
    # validated as closed before reaching this function; disable the redundant
    # closure check only for this containment query.
    second_inside_first = second.select_enclosed_points(
        first, tolerance=1e-8, check_surface=False
    )["SelectedPoints"]
    return any(bool(value) for value in second_inside_first)


def check_mesh_collisions(
    toolpath: ToolpathResult,
    tool: ToolDefinition,
    obstacles: Sequence[MeshObstacle],
    *,
    holder_diameter_mm: float,
    holder_length_mm: float,
    max_sample_step_mm: float = 0.5,
    clearance_mm: float = 0.0,
) -> CollisionReport:
    """Check sampled cutter/holder poses against imported closed triangle meshes.

    VTK tests triangle-surface intersections at regularly spaced poses along
    each linear move. The result is substantially more geometry-aware than an
    AABB check, but it is not continuous swept-volume detection: collisions
    narrower than the sampling interval may be missed. Tool and holder are
    represented by cylindrical meshes aligned with the machine Z axis.
    """
    import pyvista as pv

    tool.validate()
    holder_diameter = _finite_number(holder_diameter_mm, "Диаметр державки")
    holder_length = _finite_number(holder_length_mm, "Длина державки")
    sample_step = _finite_number(max_sample_step_mm, "Шаг проверки столкновений")
    clearance = _finite_number(clearance_mm, "Зазор")
    if holder_diameter <= 0 or holder_length <= 0 or sample_step <= 0 or clearance < 0:
        raise ValueError("Диаметр, длина и шаг должны быть положительными, зазор — неотрицательным.")
    if not toolpath.moves:
        raise ValueError("Траектория пуста.")

    obstacle_list = tuple(obstacles)
    ids = set()
    prepared = []
    for obstacle in obstacle_list:
        if obstacle.obstacle_id in ids:
            raise ValueError(f"Повторяется ID 3D-препятствия: {obstacle.obstacle_id}.")
        ids.add(obstacle.obstacle_id)
        prepared.append((obstacle, _validated_obstacle_mesh(obstacle)))

    cutter_radius = _finite_number(tool.diameter_mm, "Диаметр инструмента") / 2.0 + clearance
    holder_radius = holder_diameter / 2.0 + clearance
    stickout = _finite_number(tool.stickout_mm, "Вылет инструмента")
    # Keep pose spacing fine enough relative to the smallest cylindrical
    # envelope. A caller may request a coarser step for speed, but that must
    # never silently reduce collision coverage below this conservative cap.
    requested_sample_step = sample_step
    sample_step = min(sample_step, 0.25, cutter_radius / 2.0, holder_radius / 2.0)
    cutter_unit = pv.Cylinder(
        center=(0.0, 0.0, stickout / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=cutter_radius,
        height=max(stickout, 1e-4),
        resolution=32,
        capping=True,
    ).triangulate()
    holder_unit = pv.Cylinder(
        center=(0.0, 0.0, holder_length / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=holder_radius,
        height=holder_length,
        resolution=32,
        capping=True,
    ).triangulate()

    # Validate the complete path and estimate the worst-case VTK workload before
    # constructing translated meshes. Never reduce the sample density to fit a
    # budget: an over-budget check must fail visibly rather than report a false clear.
    planned_moves = []
    total_poses = 0
    for move_index, move in enumerate(toolpath.moves, start=1):
        try:
            start = tuple(_finite_number(v, "Координата движения") for v in move.start)
            end = tuple(_finite_number(v, "Координата движения") for v in move.end)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"Движение {move_index}: некорректные координаты.") from None
        if len(start) != 3 or len(end) != 3 or not all(
            math.isfinite(v) for v in (*start, *end)
        ):
            raise ValueError(f"Движение {move_index}: нужны конечные координаты XYZ.")

        distance = math.dist(start, end)
        if not math.isfinite(distance):
            raise ValueError(f"Движение {move_index}: длина перемещения выходит за числовой диапазон.")
        if prepared:
            raw_sample_count = distance / sample_step
            if not math.isfinite(raw_sample_count):
                raise ValueError(
                    "Проверка 3D-столкновений слишком объёмная: шаг дискретизации "
                    "слишком мал для этой траектории."
                )
            sample_count = max(1, int(math.ceil(raw_sample_count)))
            total_poses += sample_count + 1
            estimated_tests = total_poses * len(prepared) * 2
            if (
                total_poses > _MAX_MESH_COLLISION_POSES
                or estimated_tests > _MAX_MESH_INTERSECTION_TESTS
            ):
                raise ValueError(
                    "Проверка 3D-столкновений слишком объёмная: требуется до "
                    f"{total_poses} дискретных положений и {estimated_tests} "
                    "проверок пересечения; пределы — "
                    f"{_MAX_MESH_COLLISION_POSES} положений и "
                    f"{_MAX_MESH_INTERSECTION_TESTS} проверок. "
                    "Шаг дискретизации не увеличивался автоматически. "
                    "Разделите траекторию на части или упростите модель проверки."
                )
        else:
            sample_count = 0
        planned_moves.append((move_index, start, end, sample_count))

    if not prepared:
        return CollisionReport(
            checked_moves=len(toolpath.moves),
            issues=(),
            warnings=(
                "3D-препятствия не заданы: геометрическая проверка пересечений не выполнялась; "
                "результат не подтверждает отсутствие столкновений.",
            ),
        )

    cutter_unit = pv.Cylinder(
        center=(0.0, 0.0, stickout / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=cutter_radius,
        height=max(stickout, 1e-4),
        resolution=32,
        capping=True,
    ).triangulate()
    holder_unit = pv.Cylinder(
        center=(0.0, 0.0, holder_length / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=holder_radius,
        height=holder_length,
        resolution=32,
        capping=True,
    ).triangulate()

    issues = []
    checked_poses = 0
    for move_index, start, end, sample_count in planned_moves:
        move_reported = set()
        for sample_index in range(sample_count + 1):
            t = sample_index / sample_count
            x = start[0] + (end[0] - start[0]) * t
            y = start[1] + (end[1] - start[1]) * t
            z = start[2] + (end[2] - start[2]) * t
            cutter = cutter_unit.copy(deep=True).translate((x, y, z), inplace=False)
            holder = holder_unit.copy(deep=True).translate(
                (x, y, z + stickout), inplace=False
            )
            checked_poses += 1

            for obstacle, obstacle_mesh in prepared:
                for component, component_mesh in (("cutter", cutter), ("holder", holder)):
                    key = (obstacle.obstacle_id, component)
                    if key in move_reported:
                        continue
                    if _mesh_intersects(component_mesh, obstacle_mesh):
                        move_reported.add(key)
                        label = "режущей части" if component == "cutter" else "державки"
                        issues.append(CollisionIssue(
                            move_index,
                            component,
                            obstacle.obstacle_id,
                            obstacle.name,
                            f"Движение {move_index}: 3D-геометрия {label} пересекает «{obstacle.name}».",
                        ))

    return CollisionReport(
        checked_moves=len(toolpath.moves),
        issues=tuple(issues),
        warnings=(
            f"Проверено {checked_poses} дискретных положений инструмента/державки по треугольным поверхностям VTK.",
            (
                f"Запрошенный шаг {requested_sample_step:.3f} мм автоматически уменьшен до "
                f"{sample_step:.3f} мм для более плотной проверки."
                if sample_step < requested_sample_step - _TOL
                else "Использован запрошенный шаг дискретизации."
            ),
            "Проверка точная для пересечения поверхностей в проверяемых положениях, но перемещение между положениями дискретизировано; очень узкое столкновение может быть пропущено.",
            "Инструмент и держатель представлены цилиндрами вдоль оси Z; реальный профиль фрезы, цанги, переходники и наклонные оси не моделируются.",
            "Проверяются только переданные замкнутые mesh-препятствия. Заготовка, CAD-деталь, шпиндель, стол, корпус станка и кинематика проверяются только при отдельном моделировании.",
        ),
    )


def _segment_intersects_expanded_box(start, end, bounds, expansion):
    """Conservative segment/AABB test using a uniformly expanded fixture."""
    expanded = (
        bounds[0] - expansion, bounds[1] + expansion,
        bounds[2] - expansion, bounds[3] + expansion,
        bounds[4] - expansion, bounds[5] + expansion,
    )
    t_min, t_max = 0.0, 1.0
    for axis in range(3):
        lower, upper = expanded[axis * 2], expanded[axis * 2 + 1]
        origin = start[axis]
        delta = end[axis] - origin
        if abs(delta) <= _TOL:
            if origin < lower - _TOL or origin > upper + _TOL:
                return False
            continue
        first = (lower - origin) / delta
        second = (upper - origin) / delta
        if first > second:
            first, second = second, first
        t_min = max(t_min, first)
        t_max = min(t_max, second)
        if t_min > t_max + _TOL:
            return False
    return True


def check_turning_fixture_collisions(
    toolpath,
    tool,
    fixtures: Sequence[FixtureBox],
    *,
    clearance_mm: float = 0.0,
) -> CollisionReport:
    """Check a turning tool's conservative envelope against fixture boxes.

    Turning preview coordinates are radial X, centreline Y and axial Z. The
    current tool definition does not contain a complete orientation transform,
    so its conservative envelope is a sphere around the tool tip, checked through
    its enclosing axis-aligned box. This intentionally errs on the safe side
    and is not machine-kinematics simulation or a substitute for checking the
    real turret and chuck.
    """
    tool.validate()
    clearance = _finite_number(clearance_mm, "Зазор")
    if clearance < 0:
        raise ValueError("Зазор должен быть конечным неотрицательным числом.")
    if not toolpath.moves:
        raise ValueError("Траектория пуста.")

    fixtures = tuple(fixtures)
    ids = set()
    for fixture in fixtures:
        fixture.validate()
        if fixture.fixture_id in ids:
            raise ValueError(f"Повторяется ID зажима: {fixture.fixture_id}.")
        ids.add(fixture.fixture_id)

    envelope_radius = tool.conservative_envelope_radius_mm + clearance
    issues = []
    for move_index, move in enumerate(toolpath.moves, start=1):
        try:
            start = tuple(_finite_number(value, "Координата токарной траектории") for value in move.start)
            end = tuple(_finite_number(value, "Координата токарной траектории") for value in move.end)
        except (TypeError, ValueError, OverflowError):
            raise ValueError(f"Движение {move_index}: некорректные координаты.") from None
        if (
            len(start) != 3 or len(end) != 3
            or not all(math.isfinite(value) for value in (*start, *end))
        ):
            raise ValueError(f"Движение {move_index}: нужны конечные координаты X/Y/Z.")

        for fixture in fixtures:
            if _segment_intersects_expanded_box(
                start, end, fixture.bounds, envelope_radius
            ):
                issues.append(CollisionIssue(
                    move_index,
                    "turning-tool-envelope",
                    fixture.fixture_id,
                    fixture.name,
                    f"Движение {move_index}: консервативная огибающая токарного инструмента может задеть «{fixture.name}».",
                ))

    return CollisionReport(
        checked_moves=len(toolpath.moves),
        issues=tuple(issues),
        warnings=(
            "Сферическая огибающая инструмента проверяется через описывающий её расширенный AABB; возможны консервативные ложные предупреждения.",
            "Ориентация резца, реальная форма державки, револьвер, патрон, кулачки, задняя бабка и кинематика станка не моделируются.",
            "Проверка охватывает только добавленные пользователем прямоугольные зажимы и не является полной проверкой столкновений.",
        ),
    )
