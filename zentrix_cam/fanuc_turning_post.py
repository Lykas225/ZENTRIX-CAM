"""Restricted FANUC 2-axis turning NC preview for OD, facing and ID boring."""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class FanucTurningPostConfig:
    operation_mode: str = "turning_od"
    program_number: int = 1000
    tool_number: int = 1
    geometry_offset_number: int = 1
    spindle_rpm: int = 1000
    work_offset: str = "G54"
    initial_bore_diameter_mm: float | None = None


def _fmt(value: float) -> str:
    text = f"{float(value):.3f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _finite_point(point, label: str) -> tuple[float, float, float]:
    try:
        raw_values = tuple(point)
    except (OverflowError, TypeError):
        raise ValueError(f"{label}: координаты должны быть числовыми.") from None
    if len(raw_values) != 3:
        raise ValueError(f"{label}: нужны три конечные координаты X/Y/Z.")
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        for value in raw_values
    ):
        raise ValueError(f"{label}: координаты должны быть числовыми.")
    try:
        values = tuple(float(value) for value in raw_values)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label}: координаты должны быть числовыми.") from None
    if not all(math.isfinite(value) for value in values):
        raise ValueError(f"{label}: нужны три конечные координаты X/Y/Z.")
    return values


def generate_fanuc_turning_program(
    toolpath,
    machine,
    stock,
    wcs_origin,
    config: FanucTurningPostConfig = FanucTurningPostConfig(),
) -> str:
    """Generate a guarded, generic FANUC lathe preview for one OD operation.

    The neutral preview stores X as radius from the spindle centreline. The post
    converts X to diameter. Only axis-aligned X/Z moves are accepted.
    """
    if getattr(machine, "machine_id", None) != "lathe":
        raise ValueError("Токарный FANUC preview требует профиль токарного станка.")
    if getattr(stock, "kind", None) != "cylinder":
        raise ValueError("Для токарного FANUC preview нужна цилиндрическая заготовка.")
    if not getattr(toolpath, "moves", None):
        raise ValueError("Траектория точения пуста.")
    if not isinstance(config.operation_mode, str) or config.operation_mode not in {"turning_od", "turning_facing", "turning_id"}:
        raise ValueError("Токарный пост поддерживает OD, торцевание и ограниченное ID-растачивание.")
    initial_bore_radius = None
    if config.operation_mode == "turning_id":
        bore_diameter = config.initial_bore_diameter_mm
        if isinstance(bore_diameter, bool) or not isinstance(bore_diameter, (int, float)):
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            )
        try:
            bore_diameter_value = float(bore_diameter)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            ) from None
        if not math.isfinite(bore_diameter_value) or bore_diameter_value <= 0:
            raise ValueError(
                "Исходный диаметр отверстия должен быть положительным конечным числом."
            )
        initial_bore_radius = bore_diameter_value / 2.0
    if config.work_offset != "G54":
        raise ValueError("В первой версии токарного поста разрешена только G54.")

    integer_fields = (
        ("program_number", config.program_number, 1, 9999),
        ("tool_number", config.tool_number, 1, 99),
        ("geometry_offset_number", config.geometry_offset_number, 1, 99),
        ("spindle_rpm", config.spindle_rpm, 1, int(machine.max_spindle_rpm)),
    )
    for name, value, minimum, maximum in integer_fields:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(f"{name}: требуется целое число.")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name}: допустимый диапазон {minimum}–{maximum}.")

    try:
        center_x = float(stock.center[0])
        center_y = float(stock.center[1])
        stock_radius = float(stock.dimensions[0]) / 2.0
        zmin, zmax = float(stock.bounds[4]), float(stock.bounds[5])
        origin = _finite_point(wcs_origin, "WCS")
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Не удалось прочитать геометрию заготовки или WCS.") from None
    if not all(math.isfinite(v) for v in (center_x, center_y, stock_radius, zmin, zmax)):
        raise ValueError("Геометрия заготовки содержит некорректные значения.")
    if stock_radius <= 0 or zmax <= zmin:
        raise ValueError("Размеры цилиндрической заготовки некорректны.")
    if abs(origin[0] - center_x) > 1e-6 or abs(origin[1] - center_y) > 1e-6:
        raise ValueError("Для токарной программы X0/Y0 WCS должны совпадать с осью шпинделя.")

    moves = list(toolpath.moves)
    points = []
    for index, move in enumerate(moves, start=1):
        start = _finite_point(move.start, f"Движение {index}, начало")
        end = _finite_point(move.end, f"Движение {index}, конец")
        if index > 1 and math.dist(points[-1], start) > 1e-6:
            raise ValueError(f"Движение {index}: траектория содержит разрыв.")
        if abs(start[1] - center_y) > 1e-6 or abs(end[1] - center_y) > 1e-6:
            raise ValueError("Токарный пост поддерживает только траекторию в плоскости XZ.")
        start_radius, end_radius = start[0] - center_x, end[0] - center_x
        if start_radius <= 0 or end_radius <= 0:
            raise ValueError("Траектория не должна пересекать ось вращения.")
        dx = abs(end[0] - start[0])
        dy = abs(end[1] - start[1])
        dz = abs(end[2] - start[2])
        if dy > 1e-6 or (dx > 1e-6 and dz > 1e-6):
            raise ValueError("Разрешены только отдельные осевые перемещения X или Z.")
        if move.motion == "rapid":
            if dx <= 1e-6 and dz <= 1e-6:
                raise ValueError(f"Движение {index}: пустой быстрый ход.")
            if config.operation_mode == "turning_od":
                if dx > 1e-6 and not (
                    end[2] <= zmin + 1e-6 or end[2] >= zmax - 1e-6
                ):
                    raise ValueError("OD-быстрый радиальный ход разрешён только за торцами заготовки.")
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("OD-быстрый осевой ход внутри наружного габарита заготовки запрещён.")
            elif config.operation_mode == "turning_facing":
                if dz > 1e-6 and min(start_radius, end_radius) < stock_radius - 1e-6:
                    raise ValueError("Быстрый осевой ход торцевания должен проходить снаружи заготовки.")
            else:
                initial_radius = initial_bore_radius
                if dz > 1e-6 and max(start_radius, end_radius) > initial_radius + 1e-6:
                    raise ValueError("ID-быстрый осевой ход разрешён только внутри исходного отверстия.")
                if dx > 1e-6:
                    previous_move = moves[index - 2] if index > 1 else None
                    follows_cut = (
                        previous_move is not None
                        and previous_move.motion == "cut"
                        and abs(float(previous_move.start[0]) - float(previous_move.end[0])) <= 1e-6
                        and abs(float(previous_move.end[2]) - start[2]) <= 1e-6
                    )
                    if not follows_cut or end_radius >= initial_radius:
                        raise ValueError("ID-быстрый радиальный отвод разрешён только после осевого резания и внутрь отверстия.")
        elif move.motion == "cut":
            if config.operation_mode == "turning_od":
                if dx > 1e-6 or dz <= 1e-6 or end[2] <= start[2]:
                    raise ValueError("OD-резание должно идти только вдоль +Z при постоянном X.")
                if start[2] > zmin + 1e-6 or end[2] < zmax - 1e-6:
                    raise ValueError("Каждый OD-проход должен полностью пересекать осевую длину заготовки.")
            elif config.operation_mode == "turning_facing":
                if dz > 1e-6 or dx <= 1e-6 or end[0] >= start[0]:
                    raise ValueError("Торцевание должно идти радиально к оси при постоянном Z.")
                face_z = start[2]
                model_zmin = float(stock.model_bounds[4])
                model_zmax = float(stock.model_bounds[5])
                if min(abs(face_z - model_zmin), abs(face_z - model_zmax)) > 1e-6:
                    raise ValueError("Плоскость торцевания должна совпадать с передним или задним торцом CAD-модели.")
                if start_radius <= stock_radius:
                    raise ValueError("Торцевание должно начинаться снаружи радиального габарита заготовки.")
            else:
                model_zmin, model_zmax = float(stock.model_bounds[4]), float(stock.model_bounds[5])
                initial_radius = initial_bore_radius
                if dx > 1e-6:
                    if dz > 1e-6 or abs(start[2]-model_zmin) > 1e-6:
                        raise ValueError("ID-радиальный врез должен выполняться подачей на открытом переднем торце.")
                    if start_radius >= initial_radius or end_radius <= initial_radius or end_radius >= stock_radius:
                        raise ValueError("ID-радиальный врез должен выходить из существующего отверстия и оставаться внутри наружного габарита.")
                else:
                    if dz <= 1e-6 or end[2] <= start[2]:
                        raise ValueError("ID-осевое растачивание должно идти вдоль +Z при постоянном радиусе.")
                    if abs(start[2]-model_zmin) > 1e-6 or end[2] > model_zmax+1e-6:
                        raise ValueError("ID-проход должен начинаться на переднем торце и оставаться в длине CAD-модели.")
                    if start_radius <= initial_radius or start_radius >= stock_radius:
                        raise ValueError("ID-осевой проход должен идти по радиусу, предварительно расширенному радиальным врезом.")
            raw_feed = move.feed_rate_mm_min
            if isinstance(raw_feed, bool) or not isinstance(raw_feed, (int, float)):
                raise ValueError("Подача траектории должна быть конечным числом в пределах токарного станка.")
            try:
                feed = float(raw_feed)
            except (OverflowError, TypeError, ValueError):
                raise ValueError("Подача траектории должна быть конечным числом в пределах токарного станка.") from None
            if not math.isfinite(feed) or feed <= 0 or feed > machine.max_feed_mm_min:
                raise ValueError("Подача траектории превышает ограничение токарного станка.")
        else:
            raise ValueError(f"Движение {index}: неизвестный тип {move.motion!r}.")
        points.append(end)

    first = _finite_point(moves[0].start, "Начальная точка")
    last = _finite_point(moves[-1].end, "Конечная точка")
    if config.operation_mode == "turning_od":
        outside_stock = (
            first[0] - center_x > stock_radius and first[2] < zmin
            and last[0] - center_x > stock_radius and last[2] < zmin
        )
    elif config.operation_mode == "turning_facing":
        cut_faces = [float(move.start[2]) for move in moves if move.motion == "cut"]
        face_z = cut_faces[0] if cut_faces else math.nan
        same_face = bool(cut_faces) and all(abs(value - face_z) <= 1e-6 for value in cut_faces)
        outside_stock = (
            same_face
            and
            first[0] - center_x > stock_radius
            and last[0] - center_x > stock_radius
            and abs(first[2] - face_z) > 1e-6
            and abs(last[2] - face_z) > 1e-6
        )
    else:
        model_zmin = float(stock.model_bounds[4])
        initial_radius = initial_bore_radius
        outside_stock = (
            first[0]-center_x < initial_radius and last[0]-center_x < initial_radius
            and first[2] < model_zmin-1e-6 and last[2] < model_zmin-1e-6
        )
    if not outside_stock:
        raise ValueError("Траектория должна начинаться и завершаться вне цилиндрической заготовки.")
    if not any(move.motion == "cut" for move in moves):
        raise ValueError("В траектории нет движений резания.")

    def x_diameter(point) -> float:
        return 2.0 * (float(point[0]) - center_x)

    def z_work(point) -> float:
        return float(point[2]) - origin[2]

    lines = [
        "%",
        f"O{config.program_number:04d}",
        "(ZENTRIX CAM - FANUC 2-AXIS TURNING PREVIEW)",
        "(GENERIC DIALECT - NOT VERIFIED FOR A SPECIFIC MACHINE)",
        "(X OUTPUT IS DIAMETER; Z IS RELATIVE TO G54)",
        "(VERIFY CHUCK, JAWS, TOOL HAND, T/OFFSET AND SPINDLE DIRECTION)",
        "G21 G18 G90 G40 G80 G98",
        config.work_offset,
        f"G50 S{int(machine.max_spindle_rpm)}",
        f"T{config.tool_number:02d}{config.geometry_offset_number:02d}",
        "(VERIFY TOOL AND GEOMETRY OFFSET BEFORE CONTINUING)",
        "M00",
        f"G97 S{config.spindle_rpm} M03",
        f"G00 X{_fmt(x_diameter(first))}",
        f"G00 Z{_fmt(z_work(first))}",
    ]

    for move in moves:
        start = _finite_point(move.start, "Начало движения")
        end = _finite_point(move.end, "Конец движения")
        dx = abs(end[0] - start[0])
        dz = abs(end[2] - start[2])
        if move.motion == "rapid":
            if dx > 1e-6:
                lines.append(f"G00 X{_fmt(x_diameter(end))}")
            if dz > 1e-6:
                lines.append(f"G00 Z{_fmt(z_work(end))}")
        elif config.operation_mode == "turning_facing" or (
            config.operation_mode == "turning_id" and dx > 1e-6
        ):
            lines.append(f"G01 X{_fmt(x_diameter(end))} F{_fmt(move.feed_rate_mm_min)}")
        else:
            lines.append(f"G01 Z{_fmt(z_work(end))} F{_fmt(move.feed_rate_mm_min)}")

    lines.extend(["M05", "M30", "%"])
    return "\n".join(lines) + "\n"


def generate_fanuc_turning_sequence_program(
    steps,
    machine,
    stock,
    wcs_origin,
) -> str:
    """Combine ordered turning previews using one shared physical tool/offset.

    Each item is (toolpath, FanucTurningPostConfig). Individual paths are fully
    validated by the single-operation post before the sequence is assembled.
    Between operations the tool retracts axially beyond the front CAD face,
    moves radially outside the stock envelope, and only then travels to the
    next operation's approach point. Chuck, jaws, turret and machine travel
    are not modelled; this remains a generic preview, not machine-ready NC.
    """
    sequence = list(steps)
    if not sequence:
        raise ValueError("Для токарной последовательности нужна хотя бы одна операция.")

    configs = []
    validated_programs = []
    for index, step in enumerate(sequence, start=1):
        if not isinstance(step, (tuple, list)) or len(step) != 2:
            raise ValueError(f"Операция {index}: ожидалась пара (траектория, конфигурация).")
        toolpath, config = step
        if not isinstance(config, FanucTurningPostConfig):
            raise ValueError(f"Операция {index}: некорректная конфигурация токарного поста.")
        configs.append(config)
        validated_programs.append(
            generate_fanuc_turning_program(
                toolpath, machine, stock, wcs_origin, config,
            )
        )

    reference = configs[0]
    shared_fields = (
        "program_number", "tool_number", "geometry_offset_number", "work_offset",
    )
    for index, config in enumerate(configs[1:], start=2):
        for field in shared_fields:
            if getattr(config, field) != getattr(reference, field):
                raise ValueError(
                    f"Операция {index}: последовательность поддерживает один "
                    f"общий {field} для всех операций."
                )

    try:
        center_x = float(stock.center[0])
        stock_radius = float(stock.dimensions[0]) / 2.0
        stock_zmin = float(stock.bounds[4])
        origin_z = float(_finite_point(wcs_origin, "WCS")[2])
    except (OverflowError, TypeError, ValueError, IndexError):
        raise ValueError("Не удалось прочитать геометрию заготовки для переходов последовательности.") from None
    if not all(math.isfinite(value) for value in (center_x, stock_radius, stock_zmin, origin_z)):
        raise ValueError("Геометрия заготовки для переходов содержит некорректные значения.")
    if stock_radius <= 0:
        raise ValueError("Радиус заготовки для переходов должен быть положительным.")

    first_lines = validated_programs[0].splitlines()
    tool_line_index = next(
        (index for index, line in enumerate(first_lines) if line.startswith("T") and len(line) == 5 and line[1:].isdigit()),
        None,
    )
    if tool_line_index is None:
        raise ValueError("Не удалось выделить заголовок токарной NC-программы.")
    output = first_lines[:tool_line_index]
    output.append("(ORDERED TURNING PREVIEWS - ONE SHARED TOOL AND OFFSET)")
    output.append("(STOCK-ENVELOPE RETRACTS ONLY; VERIFY CHUCK, JAWS AND MACHINE TRAVEL)")
    output.append("(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)")
    output.append("(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)")

    for index, ((toolpath, _config), program) in enumerate(zip(sequence, validated_programs)):
        lines = program.splitlines()
        block_start = next(
            (line_index for line_index, line in enumerate(lines) if line.startswith("T") and len(line) == 5 and line[1:].isdigit()),
            None,
        )
        if block_start is None or lines[-3:] != ["M05", "M30", "%"]:
            raise ValueError(f"Операция {index + 1}: повреждена структура проверенной NC-программы.")
        if index:
            previous_path = sequence[index - 1][0]
            previous_end = _finite_point(previous_path.moves[-1].end, "Конец предыдущей операции")
            next_start = _finite_point(toolpath.moves[0].start, "Начало следующей операции")
            safe_z = min(stock_zmin, previous_end[2], next_start[2]) - 5.0
            safe_radius = stock_radius + 5.0
            spindle_index = next(
                (line_index for line_index in range(block_start, len(lines)) if lines[line_index].startswith("G97 ")),
                None,
            )
            if spindle_index is None:
                raise ValueError(f"Операция {index + 1}: не найдена команда запуска шпинделя.")
            rapid_x_index = next(
                (line_index for line_index in range(spindle_index + 1, len(lines)) if lines[line_index].startswith("G00 X")),
                None,
            )
            rapid_z_index = next(
                (line_index for line_index in range(spindle_index + 1, len(lines)) if lines[line_index].startswith("G00 Z")),
                None,
            )
            if rapid_x_index is None or rapid_z_index is None or rapid_x_index >= rapid_z_index:
                raise ValueError(f"Операция {index + 1}: не удалось выделить безопасный подход.")
            # Retract and change/check the shared tool while clear of the stock.
            # Only then approach the next operation from outside the envelope.
            output.extend([
                "M05",
                f"G00 Z{_fmt(safe_z - origin_z)}",
                f"G00 X{_fmt(2.0 * safe_radius)}",
            ])
            output.extend(lines[block_start:rapid_x_index])
            output.extend([
                f"G00 Z{_fmt(next_start[2] - origin_z)}",
                f"G00 X{_fmt(2.0 * (next_start[0] - center_x))}",
            ])
            output.extend(lines[rapid_z_index + 1:-3])
        else:
            output.extend(lines[block_start:-3])

    output.extend(["M05", "M30", "%"])
    return "\n".join(output) + "\n"
