from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

from zentrix_cam.cam_library import MachinePreset, ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathResult


SUPPORTED_PROFILE_IDS = frozenset({"fanuc_milling"})
SUPPORTED_MILLING_OPERATION_TYPES = frozenset({
    "facing", "pocket", "circular_pocket", "contour", "slot", "drilling",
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
        previous_end = end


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
        prepared.append((tool_id, tool_number, length_offset, rpm, path, expected_safe_z))
        safe_z_values.append(expected_safe_z)

    global_safe_z = max(safe_z_values)
    lines = [
        "%",
        f"O{program_number:04d}",
        "(ZENTRIX CAM - FANUC MULTI-TOOL 3 AXIS PREVIEW)",
        "(GENERIC FANUC DIALECT SUBSET - NOT MACHINE VERIFIED)",
        "(VERIFY MACHINE, TOOL MAGAZINE, T/H OFFSETS, G54 AND FIXTURES)",
        "(FULL SEQUENCE COLLISION CHECK NOT PERFORMED)",
        "(VERIFY COMPLETE PROGRAM IN MACHINE-SPECIFIC SIMULATOR BEFORE USE)",
        "G21", "G17", "G90", "G40 G49 G80", "G94", work_offset,
    ]
    current_tool = None
    current_rpm = None
    sequence = 10
    last_position = None

    for tool_id, tool_number, length_offset, rpm, path, operation_safe_z in prepared:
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
