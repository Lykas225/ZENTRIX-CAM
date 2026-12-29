from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from zentrix_cam.cam_library import MachinePreset, ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


SUPPORTED_PROFILE_IDS = frozenset({"fanuc_milling"})
SUPPORTED_MILLING_OPERATION_TYPES = frozenset({
    "facing", "pocket", "circular_pocket", "circular_contour", "contour", "slot", "drilling",
})


@dataclass(frozen=True)
class FanucPostConfig:
    """Explicit settings for the limited ZENTRIX FANUC 3-axis output dialect."""
    program_number: int = 1000
    tool_number: int = 1
    length_offset_number: int = 1
    work_offset: str = "G54"
    post_profile_id: str = "fanuc_milling"
    spindle_rpm: int = 1000


def _require_integer(value, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label}: требуется целое число.")
    if not minimum <= value <= maximum:
        raise ValueError(f"{label}: допустимый диапазон {minimum}–{maximum}.")
    return value


def _finite_point(point, label: str) -> tuple[float, float, float]:
    try:
        if len(point) != 3:
            raise ValueError(f"{label}: ожидались координаты X, Y, Z.")
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in point):
            raise ValueError(f"{label}: координаты должны быть числовыми значениями.")
        result = tuple(float(value) for value in point)
    except (OverflowError, TypeError):
        raise ValueError(f"{label}: координаты должны быть конечными числами.") from None
    if not all(math.isfinite(value) for value in result):
        raise ValueError(f"{label}: координаты должны быть конечными числами.")
    return result


def _fmt(value: float) -> str:
    rounded = round(float(value), 3)
    if abs(rounded) < 0.0005:
        rounded = 0.0
    return f"{rounded:.3f}"


def _validate_config(config: FanucPostConfig) -> None:
    if not isinstance(config.post_profile_id, str) or config.post_profile_id not in SUPPORTED_PROFILE_IDS:
        raise ValueError("Сейчас поддерживается только профиль FANUC Milling. "
                         "Посты Doosan и другие семейства требуют отдельной настройки и проверки.")
    _require_integer(config.program_number, "Номер программы", 1, 9999)
    _require_integer(config.tool_number, "Номер инструмента", 1, 999)
    _require_integer(config.length_offset_number, "Номер корректора длины H", 1, 999)
    if config.work_offset != "G54":
        raise ValueError("В первой версии разрешена только рабочая система G54.")
    _require_integer(config.spindle_rpm, "Обороты шпинделя", 1, 100000)


def _validate_toolpath(toolpath: ToolpathResult) -> None:
    if not toolpath.moves:
        raise ValueError("Траектория пуста.")
    previous_end = None
    for index, move in enumerate(toolpath.moves):
        start = _finite_point(move.start, f"Движение {index + 1}, начало")
        end = _finite_point(move.end, f"Движение {index + 1}, конец")
        if move.motion not in ("rapid", "cut"):
            raise ValueError(f"Движение {index + 1}: неизвестный тип перемещения.")
        if previous_end is not None and math.dist(previous_end, start) > 1e-6:
            raise ValueError(f"Траектория разорвана перед движением {index + 1}; автоматическое соединение запрещено.")
        if move.motion == "cut":
            if isinstance(move.feed_rate_mm_min, bool) or not isinstance(move.feed_rate_mm_min, (int, float)):
                raise ValueError(f"Движение резания {index + 1}: подача должна быть числовым значением.")
            try:
                feed = float(move.feed_rate_mm_min)
            except (OverflowError, TypeError, ValueError):
                raise ValueError(f"Движение резания {index + 1}: подача должна быть конечным числом.") from None
            if not math.isfinite(feed) or feed <= 0:
                raise ValueError(f"Движение резания {index + 1}: подача должна быть положительной.")
        if move.motion == "rapid":
            changed = [abs(end[axis] - start[axis]) > 1e-9 for axis in range(3)]
            if changed[2] and (changed[0] or changed[1]):
                raise ValueError(f"Быстрое движение {index + 1} одновременно меняет Z и X/Y. Такое перемещение запрещено в первой версии поста.")
            if changed[2] and end[2] < start[2] - 1e-9:
                raise ValueError(f"Быстрое движение {index + 1} направлено вниз по Z. Такое перемещение запрещено в первой версии поста.")
        previous_end = end



def _drilling_cycle_data(
    toolpath: ToolpathResult,
    parameters: dict,
    stock: StockResult,
    safe_z: float,
    drill_diameter_mm: float,
) -> dict:
    """Validate a saved drilling pattern before replacing moves with G81/G83."""
    if not isinstance(parameters, dict):
        raise ValueError("Параметры сверления должны быть объектом.")

    def number(field: str, *, minimum: float | None = None) -> float:
        value = parameters.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Параметр сверления {field} должен быть числом.")
        try:
            result = float(value)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"Параметр сверления {field} должен быть конечным числом.") from None
        if not math.isfinite(result) or (minimum is not None and result < minimum):
            raise ValueError(f"Параметр сверления {field} имеет недопустимое значение.")
        return result

    total_depth = number("total_depth_mm", minimum=1e-9)
    feed = number("feed_rate_mm_min", minimum=1e-9)
    pattern_mode = parameters.get("drill_pattern_mode", "rectangular")
    if pattern_mode == "rectangular":
        start_x = number("drill_start_x_mm")
        start_y = number("drill_start_y_mm")
        spacing_x = number("drill_spacing_x_mm", minimum=0.0)
        spacing_y = number("drill_spacing_y_mm", minimum=0.0)
        columns = parameters.get("drill_columns")
        rows = parameters.get("drill_rows")
        if (
            isinstance(columns, bool) or not isinstance(columns, int)
            or isinstance(rows, bool) or not isinstance(rows, int)
            or not 1 <= columns <= 50 or not 1 <= rows <= 50
            or columns * rows > 500
        ):
            raise ValueError("Параметры сверления должны задавать от 1 до 500 отверстий.")
        expected_holes = tuple(
            (start_x + column * spacing_x, start_y + row * spacing_y)
            for row in range(rows)
            for column in range(columns)
        )
    elif pattern_mode == "circular":
        center_x = number("drill_circle_center_x_mm")
        center_y = number("drill_circle_center_y_mm")
        pitch_diameter = number("drill_circle_diameter_mm", minimum=1e-9)
        start_angle = number("drill_start_angle_deg")
        if abs(start_angle) > 3600.0:
            raise ValueError("Начальный угол PCD выходит за допустимый диапазон.")
        hole_count = parameters.get("drill_hole_count")
        if (
            isinstance(hole_count, bool)
            or not isinstance(hole_count, int)
            or not 2 <= hole_count <= 500
        ):
            raise ValueError("Количество отверстий PCD должно быть целым числом от 2 до 500.")
        minimum_chord_spacing = pitch_diameter * math.sin(math.pi / hole_count)
        if minimum_chord_spacing < drill_diameter_mm - 1e-5:
            raise ValueError(
                "Шаг между соседними отверстиями PCD меньше диаметра сверла; "
                "отверстия будут пересекаться."
            )
        pitch_radius = pitch_diameter / 2.0
        expected_holes = tuple(
            (
                center_x + pitch_radius * math.cos(
                    math.radians(start_angle + 360.0 * index / hole_count)
                ),
                center_y + pitch_radius * math.sin(
                    math.radians(start_angle + 360.0 * index / hole_count)
                ),
            )
            for index in range(hole_count)
        )
    else:
        raise ValueError("Неизвестный режим сверления; допустимы rectangular или circular.")

    peck_enabled = parameters.get(
        "drill_peck_enabled", "drill_peck_depth_mm" in parameters
    )
    if not isinstance(peck_enabled, bool):
        raise ValueError("Режим peck-сверления должен быть логическим значением.")

    if peck_enabled:
        peck_depth = number("drill_peck_depth_mm", minimum=1e-9)
        pass_count = int(math.ceil(total_depth / peck_depth))
        if pass_count > 10_000:
            raise ValueError("Число peck-проходов превышает поддерживаемый предел.")
        depths = tuple(
            min(total_depth, peck_depth * index)
            for index in range(1, pass_count + 1)
        )
        cycle_code = "G83"
    else:
        peck_depth = None
        depths = (total_depth,)
        cycle_code = "G81"

    expected_z = tuple(float(stock.bounds[5]) - depth for depth in depths)
    cut_records = [
        (index, move)
        for index, move in enumerate(toolpath.moves)
        if move.motion == "cut"
    ]
    expected_cut_count = len(expected_holes) * len(depths)
    if len(cut_records) != expected_cut_count:
        raise ValueError(
            "Траектория сверления не совпадает с заданным числом отверстий/peck-проходов."
        )
    if len(toolpath.pass_levels_mm) != len(expected_z) or any(
        abs(float(actual) - expected) > 1e-5
        for actual, expected in zip(toolpath.pass_levels_mm, expected_z)
    ):
        raise ValueError("Уровни сверления не совпадают с параметрами CAM-операции.")

    cut_feeds = []
    for hole_index, hole in enumerate(expected_holes):
        hole_cuts = cut_records[
            hole_index * len(depths):(hole_index + 1) * len(depths)
        ]
        for pass_index, (move_index, move) in enumerate(hole_cuts):
            start = _finite_point(move.start, f"Сверление {hole_index + 1}, начало")
            end = _finite_point(move.end, f"Сверление {hole_index + 1}, конец")
            if (
                abs(start[0] - hole[0]) > 1e-5
                or abs(start[1] - hole[1]) > 1e-5
                or abs(end[0] - hole[0]) > 1e-5
                or abs(end[1] - hole[1]) > 1e-5
                or abs(start[2] - safe_z) > 1e-5
                or abs(end[2] - expected_z[pass_index]) > 1e-5
            ):
                raise ValueError(
                    f"Отверстие {hole_index + 1}: траектория не совпадает с шаблоном прямого/peck-сверления."
                )
            if move_index + 1 >= len(toolpath.moves):
                raise ValueError("После прохода сверления отсутствует полный отвод.")
            retract = toolpath.moves[move_index + 1]
            retract_start = _finite_point(retract.start, "Начало отвода сверла")
            retract_end = _finite_point(retract.end, "Конец отвода сверла")
            if (
                retract.motion != "rapid"
                or math.dist(retract_start, end) > 1e-5
                or abs(retract_end[0] - hole[0]) > 1e-5
                or abs(retract_end[1] - hole[1]) > 1e-5
                or abs(retract_end[2] - safe_z) > 1e-5
            ):
                raise ValueError(
                    f"Отверстие {hole_index + 1}: peck/прямой проход должен полностью отводиться на безопасную высоту."
                )
            cut_feeds.append(float(move.feed_rate_mm_min))

    if not cut_feeds or any(abs(value - feed) > 1e-5 for value in cut_feeds):
        raise ValueError("Для одного цикла сверления требуется одинаковая подача на всех отверстиях.")
    return {
        "cycle_code": cycle_code,
        "holes": expected_holes,
        "bottom_z": expected_z[-1],
        "safe_z": float(safe_z),
        "peck_depth": peck_depth,
        "feed_rate": feed,
    }


def generate_fanuc_milling_program(
    toolpath: ToolpathResult,
    tool: ToolDefinition,
    machine: MachinePreset,
    wcs_origin: tuple[float, float, float],
    config: FanucPostConfig = FanucPostConfig(),
) -> str:
    """Generate a guarded FANUC-style 3-axis preview program."""
    if getattr(machine, "machine_id", None) != "mill":
        raise ValueError("Фрезерный FANUC-пост требует фрезерный станок.")
    _validate_config(config)
    _validate_toolpath(toolpath)
    tool.validate()
    origin = _finite_point(wcs_origin, "WCS")
    if config.spindle_rpm > min(tool.max_rpm, machine.max_spindle_rpm):
        raise ValueError("Заданные обороты превышают ограничение инструмента или станка.")
    for index, move in enumerate(toolpath.moves):
        if move.motion == "cut" and move.feed_rate_mm_min > min(tool.max_feed_mm_min, machine.max_feed_mm_min):
            raise ValueError(f"Подача в движении {index + 1} превышает ограничение инструмента или станка.")

    lines = [
        "%",
        f"O{config.program_number:04d}",
        "(ZENTRIX CAM - FANUC 3 AXIS PREVIEW)",
        "(GENERIC FANUC DIALECT SUBSET - NOT MACHINE VERIFIED)",
        f"(TOOL T{config.tool_number} / LENGTH OFFSET H{config.length_offset_number} / G54)",
        "(CHECK MACHINE MODEL, OPTIONS, TOOL, OFFSETS AND FIXTURES BEFORE USE)",
        "G21", "G17", "G90", "G40 G49 G80", "G94", config.work_offset,
        f"T{config.tool_number} M6",
        "(VERIFY G54, TOOL, H OFFSET AND SAFE START POSITION)",
        "(POSITION TOOL AT A VERIFIED CLEAR START LOCATION BEFORE CONTINUING)",
        "M00",
        f"S{config.spindle_rpm} M3",
    ]
    first_start = _finite_point(toolpath.moves[0].start, 'Начальная точка')
    first_x = first_start[0] - origin[0]
    first_y = first_start[1] - origin[1]
    first_z = first_start[2] - origin[2]
    lines.append(f"G0 G43 H{config.length_offset_number} Z{_fmt(first_z)}")
    lines.append(f"G0 X{_fmt(first_x)} Y{_fmt(first_y)}")
    sequence = 10
    last_position = first_start
    for move in toolpath.moves:
        start = _finite_point(move.start, "Начало движения")
        end = _finite_point(move.end, "Конец движения")
        if math.dist(start, end) <= 1e-9:
            last_position = end
            continue
        words = []
        for axis, letter in enumerate(("X", "Y", "Z")):
            if abs(end[axis] - start[axis]) > 1e-9:
                words.append(f"{letter}{_fmt(end[axis] - origin[axis])}")
        if not words:
            last_position = end
            continue
        if move.motion == "rapid":
            lines.append("G0 " + " ".join(words))
        else:
            feed = float(move.feed_rate_mm_min)
            lines.append(f"N{sequence} G1 {' '.join(words)} F{_fmt(feed)}")
            sequence += 10
        last_position = end
    final_z = last_position[2] - origin[2]
    lines.extend([f"G0 Z{_fmt(final_z)}", "M5", "G49", "M30", "%"])
    return "\n".join(lines) + "\n"


def write_fanuc_program(filename: str | Path, program: str) -> Path:
    """Atomically write a generated NC preview file."""
    target = Path(filename).expanduser().resolve()
    if target.suffix.lower() not in {".nc", ".tap", ".txt"}:
        raise ValueError("Недопустимое расширение файла. Используйте .nc, .tap или .txt для FANUC-программы.")
    if not program.startswith("%\nO") or not program.rstrip().endswith("%"):
        raise ValueError("Текст не прошёл базовую проверку структуры NC-программы.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        temporary.write_text(program, encoding="ascii", newline="\n")
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target

def generate_fanuc_sequence_program(
    operations: list[dict],
    toolpaths: dict[str, ToolpathResult],
    tools: dict[str, ToolDefinition],
    machine: MachinePreset,
    stock: StockResult,
    wcs_origin: tuple[float, float, float],
    tool_offsets: dict[str, tuple[int, int]],
    *,
    program_number: int = 1000,
    work_offset: str = "G54",
) -> str:
    """Generate a guarded FANUC preview for an ordered multi-tool operation list."""
    from zentrix_cam.toolpath_validation import validate_toolpath_result

    if not operations:
        raise ValueError("В CAM-проекте нет операций для NC-последовательности.")
    if getattr(machine, "machine_id", None) != "mill":
        raise ValueError("Фрезерная FANUC-последовательность требует фрезерный станок.")
    program_number = _require_integer(program_number, "Номер программы", 1, 9999)
    if work_offset != "G54":
        raise ValueError("В первой версии разрешена только рабочая система G54.")

    origin = _finite_point(wcs_origin, "WCS")
    prepared = []
    used_tool_numbers = set()
    used_offsets = set()
    assigned_tools = set()
    safe_z_values = []
    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            raise ValueError(f"Операция №{index} должна быть объектом.")
        operation_id = operation.get("id")
        tool_id = operation.get("tool_id")
        if not isinstance(operation_id, str) or not operation_id:
            raise ValueError(f"Операция №{index}: некорректный ID.")
        if not isinstance(tool_id, str) or not tool_id:
            raise ValueError(f"Операция №{index}: некорректный ID инструмента.")
        operation_type = operation.get("operation_type")
        if (
            not isinstance(operation_type, str)
            or operation_type not in SUPPORTED_MILLING_OPERATION_TYPES
        ):
            raise ValueError(
                f"Операция №{index}: FANUC Milling поддерживает только фрезерные операции."
            )
        if operation_id not in toolpaths:
            raise ValueError(f"Операция №{index}: траектория не рассчитана.")
        if tool_id not in tools:
            raise ValueError(f"Операция №{index}: инструмент {tool_id!r} не найден.")
        if tool_id not in tool_offsets:
            raise ValueError(f"Для инструмента {tool_id!r} не назначены номера T и H.")
        try:
            raw_tool_number, raw_length_offset = tool_offsets[tool_id]
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Для инструмента {tool_id!r} неверно назначены номера T и H.") from None

        parameters = operation.get("parameters")
        if not isinstance(parameters, dict):
            raise ValueError(f"Операция №{index}: параметры должны быть объектом.")
        if "spindle_rpm" not in parameters or "safe_clearance_mm" not in parameters:
            raise ValueError(f"Операция №{index}: отсутствуют обороты или безопасный зазор.")

        raw_rpm = parameters["spindle_rpm"]
        raw_clearance = parameters["safe_clearance_mm"]
        if isinstance(raw_clearance, bool) or not isinstance(raw_clearance, (int, float)):
            raise ValueError(
                f"Операция №{index}: значение безопасного зазора должно быть числом."
            )
        try:
            clearance = float(raw_clearance)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(
                f"Операция №{index}: значение безопасного зазора должно быть конечным числом."
            ) from None
        if not math.isfinite(clearance) or not 0.1 <= clearance <= 100000.0:
            raise ValueError(
                f"Операция №{index}: значение безопасного зазора должно находиться "
                "в диапазоне 0.1–100000 мм."
            )

        tool_number = _require_integer(raw_tool_number, f"Инструмент {tool_id!r}, номер T", 1, 999)
        length_offset = _require_integer(raw_length_offset, f"Инструмент {tool_id!r}, корректор H", 1, 999)
        rpm = _require_integer(raw_rpm, f"Операция №{index}, обороты шпинделя", 1, 100000)
        if tool_id not in assigned_tools:
            if tool_number in used_tool_numbers or length_offset in used_offsets:
                raise ValueError("Номера T и H должны быть уникальными для разных инструментов.")
            used_tool_numbers.add(tool_number)
            used_offsets.add(length_offset)
            assigned_tools.add(tool_id)

        path = toolpaths[operation_id]
        tool = tools[tool_id]
        if operation_type == "drilling" and tool.kind != "drill":
            raise ValueError(f"Операция №{index}: для сверления требуется инструмент типа drill.")
        if operation_type != "drilling" and tool.kind == "drill":
            raise ValueError(f"Операция №{index}: сверло нельзя использовать для этой фрезерной стратегии.")
        validate_toolpath_result(
            path, stock, tool, machine,
            safe_clearance_mm=clearance, spindle_rpm=rpm,
        )
        expected_safe_z = float(stock.bounds[5]) + clearance
        if (
            abs(float(path.moves[0].start[2]) - expected_safe_z) > 1e-6
            or abs(float(path.moves[-1].end[2]) - expected_safe_z) > 1e-6
        ):
            raise ValueError(
                f"Операция №{index}: траектория должна начинаться и заканчиваться "
                "на своей безопасной высоте."
            )
        drilling_data = (
            _drilling_cycle_data(path, parameters, stock, expected_safe_z, tool.diameter_mm)
            if operation_type == "drilling" else None
        )
        prepared.append((
            tool_id, tool_number, length_offset, rpm, path,
            expected_safe_z, operation_type, drilling_data,
        ))
        safe_z_values.append(expected_safe_z)

    global_safe_z = max(safe_z_values)
    lines = [
        "%",
        f"O{program_number:04d}",
        "(ZENTRIX CAM - FANUC MULTI-TOOL 3 AXIS PREVIEW)",
        "(GENERIC FANUC DIALECT SUBSET - NOT MACHINE VERIFIED)",
        "(VERIFY MACHINE, TOOL MAGAZINE, T/H OFFSETS, G54 AND FIXTURES)",
        "(DRILLING USES G81 DIRECT OR G83 FULL-RETRACT PECK WITH G98)",
        "(VERIFY G81/G83 Q, G98 RETURN PLANE AND CYCLE OPTIONS ON TARGET CONTROL)",
        "(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)",
        "(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)",
        "G21", "G17", "G90", "G40 G49 G80", "G94", work_offset,
    ]
    current_tool = None
    current_rpm = None
    sequence = 10
    last_position = None

    for (
        tool_id, tool_number, length_offset, rpm, path,
        operation_safe_z, operation_type, drilling_data,
    ) in prepared:
        first_start = _finite_point(path.moves[0].start, "Начальная точка операции")
        if last_position is not None:
            lines.append(f"G0 Z{_fmt(global_safe_z - origin[2])}")
        if current_tool != tool_id:
            if current_tool is not None:
                lines.extend(["M5", "G49"])
            lines.append(f"T{tool_number} M6")
            lines.append("(VERIFY TOOL AND LENGTH OFFSET BEFORE CONTINUING)")
            lines.append("M00")
            lines.append(f"G0 G43 H{length_offset} Z{_fmt(global_safe_z - origin[2])}")
            current_tool = tool_id
            current_rpm = None
        elif current_rpm != rpm:
            lines.append("M5")

        if last_position is None or (
            abs(last_position[0] - first_start[0]) > 1e-6
            or abs(last_position[1] - first_start[1]) > 1e-6
        ):
            lines.append(
                f"G0 X{_fmt(first_start[0] - origin[0])} "
                f"Y{_fmt(first_start[1] - origin[1])}"
            )
        if abs(global_safe_z - operation_safe_z) > 1e-6 or last_position is None:
            lines.append(f"G0 Z{_fmt(first_start[2] - origin[2])}")
        if current_rpm != rpm:
            lines.append(f"S{rpm} M3")
            current_rpm = rpm

        if drilling_data is not None:
            first_hole_x, first_hole_y = drilling_data["holes"][0]
            cycle_words = [
                f"X{_fmt(first_hole_x - origin[0])}",
                f"Y{_fmt(first_hole_y - origin[1])}",
                f"Z{_fmt(drilling_data['bottom_z'] - origin[2])}",
                f"R{_fmt(drilling_data['safe_z'] - origin[2])}",
            ]
            if drilling_data["cycle_code"] == "G83":
                cycle_words.append(f"Q{_fmt(drilling_data['peck_depth'])}")
            cycle_words.append(f"F{_fmt(drilling_data['feed_rate'])}")
            lines.append(
                f"N{sequence} G98 {drilling_data['cycle_code']} "
                + " ".join(cycle_words)
            )
            sequence += 10
            for hole_x, hole_y in drilling_data["holes"][1:]:
                lines.append(
                    f"N{sequence} X{_fmt(hole_x - origin[0])} "
                    f"Y{_fmt(hole_y - origin[1])}"
                )
                sequence += 10
            lines.append("G80")
            last_hole_x, last_hole_y = drilling_data["holes"][-1]
            last_position = (last_hole_x, last_hole_y, operation_safe_z)
        else:
            for move in path.moves:
                start = _finite_point(move.start, "Начало движения")
                end = _finite_point(move.end, "Конец движения")
                if math.dist(start, end) <= 1e-9:
                    last_position = end
                    continue
                words = [
                    f"{letter}{_fmt(end[axis] - origin[axis])}"
                    for axis, letter in enumerate(("X", "Y", "Z"))
                    if abs(end[axis] - start[axis]) > 1e-9
                ]
                if not words:
                    last_position = end
                    continue
                if move.motion == "rapid":
                    lines.append("G0 " + " ".join(words))
                else:
                    feed = float(move.feed_rate_mm_min)
                    lines.append(f"N{sequence} G1 {' '.join(words)} F{_fmt(feed)}")
                    sequence += 10
                last_position = end

        if last_position is None or abs(last_position[2] - operation_safe_z) > 1e-6:
            raise ValueError("Операция не завершилась на безопасной высоте.")

    lines.extend([f"G0 Z{_fmt(global_safe_z - origin[2])}", "M5", "G49", "M30", "%"])
    return "\n".join(lines) + "\n"
