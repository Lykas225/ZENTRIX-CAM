"""Conservative OD turning preview for cylindrical stock, without NC output."""
from __future__ import annotations

import math

from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


def generate_od_roughing_preview(
    stock,
    *,
    target_diameter_mm: float,
    radial_depth_per_pass_mm: float,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float,
    safe_clearance_mm: float,
    max_feed_mm_min: float,
    spindle_rpm: int,
    max_spindle_rpm: int,
    finish_allowance_mm: float = 0.0,
    finish_feed_rate_mm_min: float | None = None,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Create an X-radius/Z-axis OD roughing and optional finish preview.

    X stores the radial distance from the cylinder axis in the neutral preview.
    This function deliberately does not generate NC code or model insert geometry.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для продольного точения нужна цилиндрическая заготовка.")
    finish_feed = feed_rate_mm_min if finish_feed_rate_mm_min is None else finish_feed_rate_mm_min
    values = (
        target_diameter_mm, radial_depth_per_pass_mm, feed_rate_mm_min,
        rapid_rate_mm_min, safe_clearance_mm, max_feed_mm_min,
        finish_allowance_mm, finish_feed, minimum_skin_mm,
    )
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        raise ValueError("Параметры точения должны быть числовыми значениями.")
    try:
        finite_values = tuple(float(value) for value in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры точения должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError("Параметры точения должны быть конечными числами.")
    if target_diameter_mm <= 0 or radial_depth_per_pass_mm <= 0:
        raise ValueError("Диаметр и глубина резания за проход должны быть больше нуля.")
    if feed_rate_mm_min <= 0 or rapid_rate_mm_min <= 0 or safe_clearance_mm <= 0:
        raise ValueError("Подача, быстрый ход и безопасный зазор должны быть больше нуля.")
    if max_feed_mm_min <= 0 or minimum_skin_mm < 0:
        raise ValueError("Предел подачи должен быть положительным, защитный слой — неотрицательным.")
    if finish_allowance_mm < 0:
        raise ValueError("Чистовой припуск должен быть неотрицательным.")
    if finish_feed <= 0:
        raise ValueError("Подача чистового прохода должна быть больше нуля.")
    if feed_rate_mm_min > max_feed_mm_min or finish_feed > max_feed_mm_min:
        raise ValueError(f"Подача превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if not isinstance(spindle_rpm, int) or isinstance(spindle_rpm, bool):
        raise ValueError("Обороты должны быть целым числом.")
    if not isinstance(max_spindle_rpm, int) or isinstance(max_spindle_rpm, bool):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")

    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        zmin, zmax = float(stock.bounds[4]), float(stock.bounds[5])
        allowance = float(stock.allowance)
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(v) for v in (stock_radius, center_x, center_y, zmin, zmax, allowance)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")

    protected_radius = stock_radius - allowance + minimum_skin_mm
    target_radius = float(target_diameter_mm) / 2.0
    if target_radius < protected_radius - 1e-9:
        raise ValueError(
            f"Диаметр меньше защитной границы CAD-габарита. "
            f"Минимум с защитным слоем: {2.0 * protected_radius:.3f} мм."
        )
    if target_radius >= stock_radius - 1e-9:
        raise ValueError("Чистовой диаметр должен быть меньше диаметра заготовки.")

    radial_depth = stock_radius - target_radius
    if finish_allowance_mm >= radial_depth - 1e-9:
        raise ValueError("Чистовой припуск должен быть меньше общей радиальной глубины точения.")
    rough_radial_depth = radial_depth - finish_allowance_mm
    pass_count = max(1, int(math.ceil(rough_radial_depth / radial_depth_per_pass_mm)))
    if pass_count > 10000:
        raise ValueError("Слишком много радиальных проходов: уменьшите число проходов или увеличьте глубину за проход.")
    rough_radii = tuple(
        stock_radius - rough_radial_depth * index / pass_count
        for index in range(1, pass_count + 1)
    )
    finish_pass_required = finish_allowance_mm > 1e-9
    radii = rough_radii + ((target_radius,) if finish_pass_required else ())
    rough_step = rough_radial_depth / pass_count
    z_start = zmin - safe_clearance_mm
    z_end = zmax + safe_clearance_mm
    clearance_radius = stock_radius + safe_clearance_mm
    current = (center_x + clearance_radius, center_y, z_start)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for radius in rough_radii:
        add((center_x + radius, center_y, z_start), "rapid")
        add((center_x + radius, center_y, z_end), "cut", feed_rate_mm_min)
        add((center_x + clearance_radius, center_y, z_end), "rapid")
        add((center_x + clearance_radius, center_y, z_start), "rapid")
    if finish_pass_required:
        add((center_x + target_radius, center_y, z_start), "rapid")
        add((center_x + target_radius, center_y, z_end), "cut", finish_feed)
        add((center_x + clearance_radius, center_y, z_end), "rapid")
        add((center_x + clearance_radius, center_y, z_start), "rapid")

    cut_time = sum(
        math.dist(move.start, move.end) / move.feed_rate_mm_min * 60.0
        for move in moves
        if move.motion == "cut"
    )
    rapid_length = sum(
        math.dist(move.start, move.end) for move in moves if move.motion == "rapid"
    )
    estimated = cut_time + rapid_length / rapid_rate_mm_min * 60.0
    return ToolpathResult(
        name=(
            "Наружное продольное точение с чистовым проходом — геометрический preview"
            if finish_pass_required else "Наружное продольное точение — геометрический preview"
        ),
        moves=tuple(moves),
        pass_levels_mm=radii,
        lane_count=len(radii),
        stepover_mm=rough_step,
        estimated_time_seconds=estimated,
        warnings=(
            "Это только геометрический preview продольного наружного точения по оси Z.",
            *(
                (f"Добавлен отдельный чистовой проход с радиальным припуском {finish_allowance_mm:.3f} мм "
                 f"и подачей {finish_feed:.1f} мм/мин.",)
                if finish_pass_required else ()
            ),
            "X в preview задан как радиус; диаметр и формат оси X для ЧПУ здесь не формируются.",
            "Радиус вершины и ориентация резца, державка, револьвер и коррекция инструмента не моделируются.",
            "Не моделируются патрон, кулачки, задняя бабка, отрезная зона и кинематика станка.",
            "Эта функция формирует только геометрическую траекторию; ограниченный FANUC NC preview создаётся отдельным постпроцессором. Не использовать без проверки на конкретном станке.",
        ),
    )


def generate_facing_turning_preview(
    stock,
    *,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float,
    safe_clearance_mm: float,
    max_feed_mm_min: float,
    spindle_rpm: int,
    max_spindle_rpm: int,
    face: str = "front",
    center_clearance_mm: float = 0.25,
) -> ToolpathResult:
    """Create a single-pass radial facing preview at a CAD end face.

    X is a radius from the spindle centreline. The cut stops short of the
    centreline; insert nose geometry and machine orientation are not modeled.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для торцевания нужна цилиндрическая заготовка.")
    if face not in {"front", "back"}:
        raise ValueError("Сторона торцевания должна быть front или back.")
    values = (feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm,
              max_feed_mm_min, center_clearance_mm)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        raise ValueError("Параметры торцевания должны быть числовыми значениями.")
    try:
        finite_values = tuple(float(value) for value in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры торцевания должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError("Параметры торцевания должны быть конечными числами.")
    if min(feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm,
           max_feed_mm_min, center_clearance_mm) <= 0:
        raise ValueError("Подача, быстрый ход, зазор и центрирующий отступ должны быть больше нуля.")
    if feed_rate_mm_min > max_feed_mm_min:
        raise ValueError(f"Подача превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if not isinstance(spindle_rpm, int) or isinstance(spindle_rpm, bool):
        raise ValueError("Обороты должны быть целым числом.")
    if not isinstance(max_spindle_rpm, int) or isinstance(max_spindle_rpm, bool):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")
    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        model_zmin, model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(value) for value in (stock_radius, center_x, center_y, model_zmin, model_zmax)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= center_clearance_mm or model_zmax <= model_zmin:
        raise ValueError("Размеры заготовки не подходят для торцевания.")
    face_z = model_zmin if face == "front" else model_zmax
    approach_z = face_z - safe_clearance_mm if face == "front" else face_z + safe_clearance_mm
    outer_radius = stock_radius + safe_clearance_mm
    inner_radius = center_clearance_mm
    current = (center_x + outer_radius, center_y, approach_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    add((center_x + outer_radius, center_y, face_z), "rapid")
    add((center_x + inner_radius, center_y, face_z), "cut", feed_rate_mm_min)
    add((center_x + outer_radius, center_y, face_z), "rapid")
    add((center_x + outer_radius, center_y, approach_z), "rapid")
    cut_length = outer_radius - inner_radius
    rapid_length = 2.0 * safe_clearance_mm + cut_length
    estimated = cut_length / feed_rate_mm_min * 60.0 + rapid_length / rapid_rate_mm_min * 60.0
    return ToolpathResult(
        name=("Торцевание переднего торца" if face == "front" else "Торцевание заднего торца")
             + " — геометрический preview",
        moves=tuple(moves), pass_levels_mm=(face_z,), lane_count=1,
        stepover_mm=cut_length, estimated_time_seconds=estimated,
        warnings=(
            "Это ограниченный однопроходный preview торцевания по радиусу X.",
            "Положение пластины и её радиус вершины не компенсируются.",
            "Патрон, кулачки, задняя бабка, державка и кинематика станка не моделируются.",
            "Проверьте подход, отвод и направление резания в симуляторе конкретного ЧПУ.",
        ),
    )


def generate_id_boring_preview(
    stock, *, initial_bore_diameter_mm: float, target_bore_diameter_mm: float,
    bore_depth_mm: float, boring_bar_width_mm: float, radial_depth_per_pass_mm: float = 0.5,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float, safe_clearance_mm: float, max_feed_mm_min: float,
    spindle_rpm: int, max_spindle_rpm: int, minimum_wall_mm: float = 1.0,
    finish_allowance_mm: float = 0.0,
    finish_feed_rate_mm_min: float | None = None,
) -> ToolpathResult:
    """Multi-pass ID boring with an optional separate radial finish pass."""
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для внутреннего растачивания нужна цилиндрическая заготовка.")
    finish_feed = feed_rate_mm_min if finish_feed_rate_mm_min is None else finish_feed_rate_mm_min
    values = (initial_bore_diameter_mm, target_bore_diameter_mm, bore_depth_mm,
              boring_bar_width_mm, radial_depth_per_pass_mm, feed_rate_mm_min,
              rapid_rate_mm_min, safe_clearance_mm, max_feed_mm_min, minimum_wall_mm,
              finish_allowance_mm, finish_feed)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("Параметры растачивания должны быть числовыми значениями.")
    try:
        finite_values = tuple(float(value) for value in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры растачивания должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError("Параметры растачивания должны быть конечными числами.")
    if min(values[:-2]) <= 0:
        raise ValueError("Диаметры, глубина, габарит державки, подачи и зазоры должны быть больше нуля.")
    if target_bore_diameter_mm <= initial_bore_diameter_mm:
        raise ValueError("Чистовой диаметр отверстия должен быть больше исходного отверстия.")
    if initial_bore_diameter_mm <= boring_bar_width_mm:
        raise ValueError("Исходное отверстие слишком мало для указанной ширины расточной державки.")
    if finish_allowance_mm < 0:
        raise ValueError("Чистовой припуск должен быть неотрицательным.")
    if finish_feed <= 0:
        raise ValueError("Подача чистового прохода должна быть больше нуля.")
    if feed_rate_mm_min > max_feed_mm_min or finish_feed > max_feed_mm_min:
        raise ValueError(f"Подача превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if not isinstance(spindle_rpm, int) or isinstance(spindle_rpm, bool):
        raise ValueError("Обороты должны быть целым числом.")
    if not isinstance(max_spindle_rpm, int) or isinstance(max_spindle_rpm, bool):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")
    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        zmin, zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        allowance = float(stock.allowance)
    except (TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(v) for v in (stock_radius, center_x, center_y, zmin, zmax, allowance)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")
    initial_radius, target_radius = initial_bore_diameter_mm/2.0, target_bore_diameter_mm/2.0
    max_radius = stock_radius - allowance - minimum_wall_mm
    if target_radius >= stock_radius:
        raise ValueError("Диаметр отверстия не может достигать наружного диаметра заготовки.")
    if target_radius > max_radius + 1e-9:
        raise ValueError(f"Недостаточная толщина стенки. Максимальный диаметр отверстия: {2*max_radius:.3f} мм.")
    if bore_depth_mm > zmax-zmin + 1e-9:
        raise ValueError(f"Глубина растачивания превышает длину модели ({zmax-zmin:.3f} мм).")
    radial_depth = target_radius - initial_radius
    if finish_allowance_mm >= radial_depth - 1e-9:
        raise ValueError("Чистовой припуск должен быть меньше общей радиальной глубины растачивания.")
    rough_radial_depth = radial_depth - finish_allowance_mm
    pass_count = max(1, int(math.ceil(rough_radial_depth / radial_depth_per_pass_mm)))
    if pass_count > 10000:
        raise ValueError("Слишком много проходов растачивания: увеличьте глубину за проход.")
    rough_radii = tuple(
        initial_radius + rough_radial_depth * index / pass_count
        for index in range(1, pass_count + 1)
    )
    finish_pass_required = finish_allowance_mm > 1e-9
    radii = rough_radii + ((target_radius,) if finish_pass_required else ())
    rough_step = rough_radial_depth / pass_count
    approach_z = zmin - safe_clearance_mm
    end_z = zmin + bore_depth_mm
    # Keep the boring-bar body inside the existing bore during approach and
    # retract. The toolpath point is the insert tip; reserve half the bar width
    # plus a small radial margin inside the bore instead of moving to its centre.
    start_radius = min(
        initial_radius * 0.5,
        initial_radius - boring_bar_width_mm / 2.0 - 0.5,
    )
    if start_radius <= 0:
        raise ValueError(
            "Исходное отверстие слишком мало для безопасного подхода расточной державки."
        )
    current = (center_x+start_radius, center_y, approach_z)
    moves: list[ToolpathMove] = []
    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target
    for radius in rough_radii:
        # Enter and leave the work only through the existing bore. Feed radially
        # at the open front face before the axial cut; never rapid into the bore
        # at a radius larger than the pre-existing hole.
        add((center_x+start_radius, center_y, zmin), "rapid")
        add((center_x+radius, center_y, zmin), "cut", feed_rate_mm_min)
        add((center_x+radius, center_y, end_z), "cut", feed_rate_mm_min)
        add((center_x+start_radius, center_y, end_z), "rapid")
        add((center_x+start_radius, center_y, approach_z), "rapid")
    if finish_pass_required:
        add((center_x+start_radius, center_y, zmin), "rapid")
        add((center_x+target_radius, center_y, zmin), "cut", finish_feed)
        add((center_x+target_radius, center_y, end_z), "cut", finish_feed)
        add((center_x+start_radius, center_y, end_z), "rapid")
        add((center_x+start_radius, center_y, approach_z), "rapid")
    cut_time = sum(
        math.dist(move.start, move.end) / move.feed_rate_mm_min * 60.0
        for move in moves if move.motion == "cut"
    )
    rapid_length = sum(math.dist(move.start, move.end) for move in moves if move.motion == "rapid")
    estimated = cut_time + rapid_length/rapid_rate_mm_min*60.0
    return ToolpathResult(
        name=(
            "Внутреннее растачивание ID с чистовым проходом — геометрический preview"
            if finish_pass_required else "Внутреннее растачивание ID — многопроходный геометрический preview"
        ),
        moves=tuple(moves), pass_levels_mm=radii, lane_count=len(radii),
        stepover_mm=rough_step, estimated_time_seconds=estimated,
        warnings=(
            "Предполагается предварительно выполненное отверстие заданного диаметра; распознавание отверстия по CAD не выполняется.",
            *(
                (f"Добавлен отдельный чистовой проход с радиальным припуском {finish_allowance_mm:.3f} мм "
                 f"и подачей {finish_feed:.1f} мм/мин.",)
                if finish_pass_required else ()
            ),
            "Габарит державки проверяется только по простой ширине; 3D-геометрия расточной оправки не моделируется.",
            "Радиус вершины, компенсация, отвод от уступа и столкновения с дном/стенкой отверстия не рассчитываются.",
            "Траектория является предварительным preview и требует проверки в независимом симуляторе.",
        ),
    )

 
def generate_od_grooving_preview(
    stock,
    *,
    target_diameter_mm: float,
    groove_start_from_front_mm: float,
    groove_width_mm: float,
    radial_depth_per_pass_mm: float,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float,
    safe_clearance_mm: float,
    max_feed_mm_min: float,
    spindle_rpm: int,
    max_spindle_rpm: int,
    groove_count: int = 1,
    groove_pitch_mm: float = 8.0,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Create one or more radial OD plunge-groove previews.

    groove_start_from_front_mm locates the first groove's front edge.
    groove_pitch_mm is the centre-to-centre distance for subsequent grooves.
    Each axial position is approached and retracted at an outside-stock radius.
    Insert/holder geometry and machine kinematics are not modelled.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для наружной канавки нужна цилиндрическая заготовка.")

    values = (
        target_diameter_mm, groove_start_from_front_mm, groove_width_mm,
        radial_depth_per_pass_mm, feed_rate_mm_min, rapid_rate_mm_min,
        safe_clearance_mm, max_feed_mm_min, groove_pitch_mm, minimum_skin_mm,
    )
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
        raise ValueError("Параметры канавки должны быть числовыми значениями.")
    try:
        finite_values = tuple(float(value) for value in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры канавки должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in finite_values):
        raise ValueError("Параметры канавки должны быть конечными числами.")
    if (
        isinstance(groove_count, bool)
        or not isinstance(groove_count, int)
        or not 1 <= groove_count <= 50
    ):
        raise ValueError("Количество канавок должно быть целым числом от 1 до 50.")
    if target_diameter_mm <= 0 or radial_depth_per_pass_mm <= 0:
        raise ValueError("Диаметр дна и глубина резания за проход должны быть больше нуля.")
    if groove_start_from_front_mm < 0:
        raise ValueError("Отступ канавки не может быть отрицательным.")
    if groove_width_mm <= 0:
        raise ValueError("ширина канавки должна быть положительной.")
    if groove_pitch_mm <= 0:
        raise ValueError("Шаг между центрами канавок должен быть положительным.")
    if groove_count > 1 and groove_pitch_mm <= groove_width_mm + 1e-6:
        raise ValueError(
            "Шаг между центрами канавок должен быть больше ширины канавки, "
            "чтобы оставить перемычку между канавками."
        )
    if min(feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm, max_feed_mm_min) <= 0:
        raise ValueError("Подача, быстрый ход и безопасный зазор должны быть больше нуля.")
    if minimum_skin_mm < 0:
        raise ValueError("Защитный слой должен быть неотрицательным.")
    if feed_rate_mm_min > max_feed_mm_min:
        raise ValueError(f"Подача превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if not isinstance(spindle_rpm, int) or isinstance(spindle_rpm, bool):
        raise ValueError("Обороты должны быть целым числом.")
    if not isinstance(max_spindle_rpm, int) or isinstance(max_spindle_rpm, bool):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")

    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        model_zmin, model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        allowance = float(stock.allowance)
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(value) for value in (
        stock_radius, center_x, center_y, model_zmin, model_zmax, allowance
    )):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or model_zmax <= model_zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")

    model_length = model_zmax - model_zmin
    final_groove_end = (
        groove_start_from_front_mm
        + groove_width_mm
        + (groove_count - 1) * groove_pitch_mm
    )
    if final_groove_end > model_length + 1e-9:
        raise ValueError(
            f"Последняя канавка выходит за длину CAD-модели ({model_length:.3f} мм)."
        )
    groove_centers_z = tuple(
        model_zmin + groove_start_from_front_mm
        + index * groove_pitch_mm + groove_width_mm / 2.0
        for index in range(groove_count)
    )

    protected_radius = stock_radius - allowance + minimum_skin_mm
    target_radius = float(target_diameter_mm) / 2.0
    # The UI stores diameters to 0.001 mm; allow half a display step in radius.
    if target_radius < protected_radius - 0.001:
        raise ValueError(
            "Диаметр дна канавки пересекает защитную границу CAD-модели. "
            f"Минимум с защитным слоем: {2.0 * protected_radius:.3f} мм."
        )
    if target_radius >= stock_radius - 1e-9:
        raise ValueError("Диаметр дна канавки должен быть меньше диаметра заготовки.")

    radial_depth = stock_radius - target_radius
    pass_count = max(1, int(math.ceil(radial_depth / radial_depth_per_pass_mm)))
    if pass_count > 10000:
        raise ValueError("Слишком много радиальных проходов канавки: увеличьте глубину за проход.")
    radii = tuple(
        stock_radius - radial_depth * index / pass_count
        for index in range(1, pass_count + 1)
    )

    approach_z = model_zmin - safe_clearance_mm
    clearance_radius = stock_radius + safe_clearance_mm
    current = (center_x + clearance_radius, center_y, approach_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for groove_center_z in groove_centers_z:
        add((center_x + clearance_radius, center_y, groove_center_z), "rapid")
        for radius in radii:
            add((center_x + stock_radius, center_y, groove_center_z), "rapid")
            add((center_x + radius, center_y, groove_center_z), "cut", feed_rate_mm_min)
            add((center_x + clearance_radius, center_y, groove_center_z), "rapid")
    add((center_x + clearance_radius, center_y, approach_z), "rapid")

    cut_length = sum(math.dist(move.start, move.end) for move in moves if move.motion == "cut")
    rapid_length = sum(math.dist(move.start, move.end) for move in moves if move.motion == "rapid")
    estimated = (
        cut_length / feed_rate_mm_min * 60.0
        + rapid_length / rapid_rate_mm_min * 60.0
    )
    return ToolpathResult(
        name=(
            "Наружные радиальные канавки — геометрический preview"
            if groove_count > 1
            else "Наружная радиальная канавка — геометрический preview"
        ),
        moves=tuple(moves),
        pass_levels_mm=radii,
        lane_count=len(radii) * groove_count,
        stepover_mm=radial_depth / pass_count,
        estimated_time_seconds=estimated,
        warnings=(
            (
                f"Рассчитано канавок: {groove_count}; межцентровый шаг {groove_pitch_mm:.3f} мм."
                if groove_count > 1
                else "Это ограниченный preview радиального plunge-резания одной наружной канавки."
            ),
            "Ширина канавки задаётся вручную и должна совпадать с режущей шириной отдельной GROOVING-пластины; её фактическая форма не моделируется.",
            "Не моделируются радиус вершины, державка, револьвер, патрон, кулачки и кинематика станка.",
            (
                "Ограниченный FANUC preview может вывести одну наружную канавку циклом G75."
                if groove_count == 1
                else f"Ограниченный FANUC preview может вывести отдельный цикл G75 на каждой из {groove_count} позиций."
            ),
            "В G75 preview адреса Z/Q не задаются; машинная совместимость не подтверждена.",
            "Это визуализация снятия материала, а не проверка столкновений или безопасный машинный симулятор.",
        ),
    )


def generate_od_threading_preview(
    stock, *, major_diameter_mm: float, thread_pitch_mm: float,
    thread_length_mm: float, radial_depth_per_pass_mm: float,
    thread_min_cut_depth_mm: float, finishing_passes: int,
    feed_rate_mm_min: float, rapid_rate_mm_min: float,
    safe_clearance_mm: float, max_feed_mm_min: float,
    spindle_rpm: int, max_spindle_rpm: int,
) -> ToolpathResult:
    """Create an axial pass-envelope preview for an external ISO metric 60° thread.

    Basic external radial thread depth is approximated as 0.613435 × pitch.
    This is not a phase-locked helical toolpath or a verified thread profile.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для наружной резьбы нужна цилиндрическая заготовка.")
    values = (major_diameter_mm, thread_pitch_mm, thread_length_mm,
              radial_depth_per_pass_mm, thread_min_cut_depth_mm,
              feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm, max_feed_mm_min)
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("Параметры резьбы должны быть числовыми значениями.")
    try:
        numeric = tuple(float(v) for v in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры резьбы должны быть конечными числами.") from None
    if not all(math.isfinite(v) for v in numeric):
        raise ValueError("Параметры резьбы должны быть конечными числами.")
    if min(numeric) <= 0:
        raise ValueError("Диаметр, шаг, длина, глубины и подачи резьбы должны быть больше нуля.")
    if isinstance(finishing_passes, bool) or not isinstance(finishing_passes, int) or not 0 <= finishing_passes <= 9:
        raise ValueError("Количество чистовых проходов резьбы должно быть целым числом от 0 до 9.")
    if isinstance(spindle_rpm, bool) or not isinstance(spindle_rpm, int):
        raise ValueError("Обороты должны быть целым числом.")
    if isinstance(max_spindle_rpm, bool) or not isinstance(max_spindle_rpm, int):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")
    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        zmin, zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        allowance = float(stock.allowance)
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(v) for v in (stock_radius, center_x, center_y, zmin, zmax, allowance)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")
    major_radius = major_diameter_mm / 2.0
    if abs(major_radius - (stock_radius - allowance)) > 0.001:
        raise ValueError(f"Номинальный диаметр резьбы должен совпадать с наружным диаметром CAD-модели ({2*(stock_radius-allowance):.3f} мм).")
    if thread_length_mm > zmax - zmin + 1e-9:
        raise ValueError("Длина резьбы выходит за осевую длину CAD-модели.")
    depth = 0.613435 * thread_pitch_mm
    root_radius = major_radius - depth
    if root_radius <= 0:
        raise ValueError("Шаг резьбы слишком велик для заданного номинального диаметра.")
    thread_feed = thread_pitch_mm * spindle_rpm
    if feed_rate_mm_min > max_feed_mm_min or thread_feed > max_feed_mm_min:
        raise ValueError(f"Подача резьбы {thread_feed:.1f} мм/мин превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    first_cut_depth = min(radial_depth_per_pass_mm, depth)
    if thread_min_cut_depth_mm > first_cut_depth + 1e-9:
        raise ValueError("Минимальная глубина резания G76 не может превышать первый проход.")
    pass_count = max(1, int(math.ceil(depth / radial_depth_per_pass_mm)))
    if pass_count > 10000:
        raise ValueError("Слишком много проходов резьбы: увеличьте глубину за проход.")
    thread_radii = tuple(major_radius - min(depth, (index + 1) * radial_depth_per_pass_mm) for index in range(pass_count))
    safe_z = zmin - safe_clearance_mm
    end_z = zmin + thread_length_mm
    clearance_radius = stock_radius + safe_clearance_mm
    current = (center_x + clearance_radius, center_y, safe_z)
    moves: list[ToolpathMove] = []
    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(v) for v in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target
    # Prepare the nominal OD before cutting the thread flanks/root.
    add((center_x + major_radius, center_y, safe_z), "rapid")
    add((center_x + major_radius, center_y, end_z), "cut", feed_rate_mm_min)
    add((center_x + clearance_radius, center_y, end_z), "rapid")
    add((center_x + clearance_radius, center_y, safe_z), "rapid")
    for radius in thread_radii:
        add((center_x + radius, center_y, safe_z), "rapid")
        add((center_x + radius, center_y, end_z), "cut", thread_feed)
        add((center_x + clearance_radius, center_y, end_z), "rapid")
        add((center_x + clearance_radius, center_y, safe_z), "rapid")
    cut_time = sum(math.dist(m.start, m.end) / m.feed_rate_mm_min * 60.0 for m in moves if m.motion == "cut")
    rapid_length = sum(math.dist(m.start, m.end) for m in moves if m.motion == "rapid")
    estimated = cut_time + rapid_length / rapid_rate_mm_min * 60.0
    return ToolpathResult(
        name="Наружная метрическая резьба ISO 60° — геометрический preview",
        moves=tuple(moves), pass_levels_mm=(major_radius, *thread_radii),
        lane_count=1 + pass_count, stepover_mm=float(first_cut_depth),
        estimated_time_seconds=estimated,
        warnings=(
            "Базовая радиальная глубина наружной метрической резьбы приближённо равна 0.613435 × P; допуски и усечение вершин не рассчитываются.",
            f"Номинальный диаметр {major_diameter_mm:.3f} мм; базовый диаметр впадин {2*root_radius:.3f} мм; шаг {thread_pitch_mm:.3f} мм.",
            "Траектория содержит осевые линии проходов, а не синхронизированную винтовую траекторию с фазой шпинделя.",
            "Не моделируются заходная фаска, сбег, радиус вершины, профиль конкретной пластины и стружкодробление.",
            "Ограниченный FANUC preview может вывести общий двухстрочный цикл G76; формат и единицы P/Q требуют сверки с руководством конкретного ЧПУ.",
            "Это визуализация материала, а не проверка столкновений или безопасный машинный симулятор.",
        ),
    )


def generate_od_taper_preview(
    stock, *, start_diameter_mm: float, end_diameter_mm: float,
    radial_depth_per_pass_mm: float, feed_rate_mm_min: float,
    rapid_rate_mm_min: float, safe_clearance_mm: float,
    max_feed_mm_min: float, spindle_rpm: int, max_spindle_rpm: int,
    minimum_skin_mm: float = 0.5,
) -> ToolpathResult:
    """Create a multi-pass straight external taper over the full CAD axial length.

    X stores radius from the spindle centreline. Each pass is a linear X/Z cut.
    Entry and exit feeds occur only at the CAD end faces; rapid motion stays outside stock.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для конического наружного точения нужна цилиндрическая заготовка.")
    values = (
        start_diameter_mm, end_diameter_mm, radial_depth_per_pass_mm,
        feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm,
        max_feed_mm_min, minimum_skin_mm,
    )
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("Параметры конического точения должны быть числовыми значениями.")
    try:
        numbers = tuple(float(v) for v in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры конического точения должны быть конечными числами.") from None
    if not all(math.isfinite(v) for v in numbers):
        raise ValueError("Параметры конического точения должны быть конечными числами.")
    if min(numbers[:7]) <= 0 or minimum_skin_mm < 0:
        raise ValueError("Диаметры, глубина, подачи и зазор должны быть положительными.")
    if math.isclose(start_diameter_mm, end_diameter_mm, rel_tol=0.0, abs_tol=1e-6):
        raise ValueError("Начальный и конечный диаметры должны отличаться для конического точения.")
    if feed_rate_mm_min > max_feed_mm_min:
        raise ValueError(f"Подача превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if isinstance(spindle_rpm, bool) or not isinstance(spindle_rpm, int):
        raise ValueError("Обороты должны быть целым числом.")
    if isinstance(max_spindle_rpm, bool) or not isinstance(max_spindle_rpm, int):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")

    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        zmin, zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        allowance = float(stock.allowance)
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(v) for v in (stock_radius, center_x, center_y, zmin, zmax, allowance)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")

    protected_radius = stock_radius - allowance + minimum_skin_mm
    start_radius = start_diameter_mm / 2.0
    end_radius = end_diameter_mm / 2.0
    for label, radius in (("начальный", start_radius), ("конечный", end_radius)):
        if radius < protected_radius - 1e-9:
            raise ValueError(
                f"{label.capitalize()} диаметр пересекает защитный слой CAD-модели. "
                f"Минимальный диаметр: {2.0 * protected_radius:.3f} мм."
            )
        if radius >= stock_radius - 1e-9:
            raise ValueError(f"{label.capitalize()} диаметр должен быть меньше диаметра заготовки.")

    maximum_radial_depth = max(stock_radius - start_radius, stock_radius - end_radius)
    pass_count = max(1, int(math.ceil(maximum_radial_depth / radial_depth_per_pass_mm)))
    if pass_count > 10000:
        raise ValueError("Слишком много проходов конуса: увеличьте глубину за проход.")
    radial_step = maximum_radial_depth / pass_count
    offsets = tuple(maximum_radial_depth - radial_step * index for index in range(1, pass_count + 1))

    z_start = zmin
    z_end = zmax
    try:
        stock_zmin = float(stock.bounds[4])
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Передняя граница цилиндрической заготовки повреждена.") from None
    if not math.isfinite(stock_zmin):
        raise ValueError("Передняя граница цилиндрической заготовки должна быть конечной.")
    safe_z = min(zmin, stock_zmin) - safe_clearance_mm
    clearance_radius = stock_radius + safe_clearance_mm + abs(start_radius - end_radius)
    current = (center_x + clearance_radius, center_y, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    for offset in offsets:
        pass_start_radius = start_radius + offset
        pass_end_radius = end_radius + offset
        # Approach and retract only at CAD end faces; no rapid move crosses the part.
        add((center_x + clearance_radius, center_y, z_start), "rapid")
        add((center_x + pass_start_radius, center_y, z_start), "cut", feed_rate_mm_min)
        add((center_x + pass_end_radius, center_y, z_end), "cut", feed_rate_mm_min)
        add((center_x + clearance_radius, center_y, z_end), "cut", feed_rate_mm_min)
        add((center_x + clearance_radius, center_y, safe_z), "rapid")

    cut_time = sum(
        math.dist(move.start, move.end) / move.feed_rate_mm_min * 60.0
        for move in moves if move.motion == "cut"
    )
    rapid_length = sum(
        math.dist(move.start, move.end) for move in moves if move.motion == "rapid"
    )
    estimated = cut_time + rapid_length / rapid_rate_mm_min * 60.0
    taper_angle = math.degrees(math.atan2(start_radius - end_radius, z_end - z_start))
    return ToolpathResult(
        name="Наружное коническое точение — геометрический preview",
        moves=tuple(moves),
        pass_levels_mm=tuple(offsets),
        lane_count=pass_count,
        stepover_mm=radial_step,
        estimated_time_seconds=estimated,
        warnings=(
            "Конус строится по всей осевой длине CAD-модели от переднего до заднего торца.",
            f"Начальный диаметр {start_diameter_mm:.3f} мм; конечный диаметр {end_diameter_mm:.3f} мм; угол образующей относительно оси Z {taper_angle:.4f}°.",
            "Траектория содержит прямолинейные диагональные проходы X/Z; компенсация вершины и геометрия пластины не моделируются.",
            "Входная и выходная радиальные подачи выполняются на CAD-торцах; быстрые осевые перемещения идут вне заготовки. Патрон, кулачки, задняя бабка, державка и кинематика не моделируются.",
            "Это геометрический preview; универсальный FANUC G01 preview не подтверждён для конкретного контроллера и станка.",
        ),
    )


def generate_od_parting_preview(
    stock, *,
    parting_position_from_front_mm: float,
    parting_width_mm: float,
    feed_rate_mm_min: float,
    rapid_rate_mm_min: float,
    safe_clearance_mm: float,
    max_feed_mm_min: float,
    spindle_rpm: int,
    max_spindle_rpm: int,
) -> ToolpathResult:
    """Create a single radial OD parting preview at the centre of an insert band.

    The cut proceeds from the stock OD to the spindle centreline in one plunge.
    It is intentionally not a pecking, chip-breaking or part-catching strategy.
    """
    if stock is None or stock.kind != "cylinder":
        raise ValueError("Для отрезки нужна цилиндрическая заготовка.")
    values = (
        parting_position_from_front_mm, parting_width_mm,
        feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm,
        max_feed_mm_min,
    )
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in values):
        raise ValueError("Параметры отрезки должны быть числовыми значениями.")
    try:
        numeric = tuple(float(v) for v in values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError("Параметры отрезки должны быть конечными числами.") from None
    if not all(math.isfinite(v) for v in numeric):
        raise ValueError("Параметры отрезки должны быть конечными числами.")
    if parting_position_from_front_mm < 0 or parting_width_mm <= 0:
        raise ValueError("Положение отрезки должно быть неотрицательным, ширина — положительной.")
    if min(feed_rate_mm_min, rapid_rate_mm_min, safe_clearance_mm, max_feed_mm_min) <= 0:
        raise ValueError("Подача, быстрый ход и безопасный зазор должны быть больше нуля.")
    if feed_rate_mm_min > max_feed_mm_min:
        raise ValueError(f"Подача отрезки превышает ограничение станка ({max_feed_mm_min:.1f} мм/мин).")
    if isinstance(spindle_rpm, bool) or not isinstance(spindle_rpm, int):
        raise ValueError("Обороты должны быть целым числом.")
    if isinstance(max_spindle_rpm, bool) or not isinstance(max_spindle_rpm, int):
        raise ValueError("Предел оборотов должен быть целым числом.")
    if not 1 <= spindle_rpm <= max_spindle_rpm:
        raise ValueError(f"Обороты превышают ограничение станка ({max_spindle_rpm} об/мин).")

    try:
        stock_radius = float(stock.dimensions[0]) / 2.0
        center_x, center_y = float(stock.center[0]), float(stock.center[1])
        model_zmin, model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
        stock_zmin = float(stock.bounds[4])
        allowance = float(stock.allowance)
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Геометрия цилиндрической заготовки повреждена.") from None
    if not all(math.isfinite(v) for v in (
        stock_radius, center_x, center_y, model_zmin, model_zmax, stock_zmin, allowance,
    )):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or model_zmax <= model_zmin or allowance < 0:
        raise ValueError("Геометрия цилиндрической заготовки некорректна.")

    half_width = parting_width_mm / 2.0
    if (
        parting_position_from_front_mm < half_width - 1e-9
        or parting_position_from_front_mm + half_width > model_zmax - model_zmin + 1e-9
    ):
        raise ValueError("Полоса отрезки выходит за передний или задний торец CAD-модели.")
    parting_z = model_zmin + parting_position_from_front_mm
    safe_z = min(model_zmin, stock_zmin) - safe_clearance_mm
    clearance_radius = stock_radius + safe_clearance_mm
    current = (center_x + clearance_radius, center_y, safe_z)
    moves: list[ToolpathMove] = []

    def add(end, motion, feed=0.0):
        nonlocal current
        target = tuple(float(value) for value in end)
        moves.append(ToolpathMove(current, target, motion, float(feed)))
        current = target

    # Approach only from outside the envelope, plunge once to X0, then retract
    # along the cleared slot. Tool body and part-catching mechanics are not modelled.
    add((center_x + clearance_radius, center_y, parting_z), "rapid")
    add((center_x + stock_radius, center_y, parting_z), "rapid")
    add((center_x, center_y, parting_z), "cut", feed_rate_mm_min)
    add((center_x + clearance_radius, center_y, parting_z), "rapid")
    add((center_x + clearance_radius, center_y, safe_z), "rapid")

    cut_length = math.dist(moves[2].start, moves[2].end)
    rapid_length = sum(
        math.dist(move.start, move.end) for move in moves if move.motion == "rapid"
    )
    estimated = (
        cut_length / feed_rate_mm_min * 60.0
        + rapid_length / rapid_rate_mm_min * 60.0
    )
    return ToolpathResult(
        name="Наружная отрезка — геометрический preview",
        moves=tuple(moves),
        pass_levels_mm=(0.0,),
        lane_count=1,
        stepover_mm=stock_radius,
        estimated_time_seconds=estimated,
        warnings=(
            f"Положение центра пластины: {parting_position_from_front_mm:.3f} мм от переднего торца; ширина прорези: {parting_width_mm:.3f} мм.",
            "Выполняется один радиальный проход от наружного диаметра до оси шпинделя X0; peck- и chip-break-циклы не применяются.",
            "Отделённая деталь, её падение, улавливатель, кулачки, задняя бабка и опора детали не моделируются.",
            "Проверьте, что положение отрезки оставляет достаточную длину детали и что пластины, державка и револьвер имеют реальный доступ к зоне резания.",
            "FANUC preview использует прямую G01-подачу до X0 и не подтверждён для конкретного контроллера или станка.",
            "Это дискретная оценка остаточного материала, а не проверка столкновений или безопасный машинный симулятор.",
        ),
    )
