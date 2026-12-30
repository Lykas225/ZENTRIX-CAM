"""Strict backplot parser for the limited NC dialect emitted by ZENTRIX CAM.

This is a visualization aid, not a general FANUC interpreter or machine simulator.
The milling parser accepts absolute metric XYZ G0/G1 and G81/G83 with G98.
The separate turning parser accepts a restricted G00/G01, G75 and generated
two-block G76 subset. G1 may linearly interpolate X/Y/Z for milling ramps.
G0 cannot change XY and Z in the same block or move downward in Z.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


_WORD_RE = re.compile(r"([A-Z])([+-]?(?:\d+(?:\.\d*)?|\.\d+))")
_ALLOWED_WORDS = frozenset({"N", "O", "G", "M", "X", "Y", "Z", "R", "Q", "P", "F", "T", "H", "S"})
_ALLOWED_G_CODES = frozenset({0, 1, 17, 21, 40, 43, 49, 54, 80, 81, 83, 90, 94, 98})
_ALLOWED_M_CODES = frozenset({0, 3, 5, 6, 30})
_TOL = 1e-8
_MAX_PROGRAM_CHARS = 2_000_000
_MAX_PROGRAM_LINES = 100_000
_MAX_PECKS_PER_HOLE = 10_000
_G76_INPUT_UNIT_RE = re.compile(
    r"^\s*\(G76 INPUT UNIT ([0-9.]+) MM; RADIAL P/Q ASSUMPTION\)\s*$",
    re.IGNORECASE,
)
_G76_ALLOWED_INPUT_UNITS = (0.0001, 0.001, 0.01)


class NCBackplotError(ValueError):
    """Raised when an NC file is outside the supported backplot dialect."""


@dataclass(frozen=True)
class NCBackplotResult:
    """Parsed NC toolpath and basic source-program metadata."""

    toolpath: ToolpathResult
    program_number: int
    drilling_cycles: tuple[str, ...]
    drilled_hole_count: int
    source_line_count: int
    dialect: str = "milling"


@dataclass(frozen=True)
class _DrillingCycle:
    code: str
    bottom_z: float
    retract_z: float
    initial_plane_z: float
    peck_depth: float | None
    feed_rate: float


def _integer_word(value: float, letter: str, line_number: int) -> int:
    if not math.isfinite(value) or abs(value - round(value)) > _TOL:
        raise NCBackplotError(
            f"Строка {line_number}: адрес {letter} должен быть целым числом."
        )
    return int(round(value))


def _parse_words(raw_line: str, line_number: int) -> dict[str, list[float]]:
    line = re.sub(r"\([^)]*\)", "", raw_line)
    if "(" in line or ")" in line:
        raise NCBackplotError(
            f"Строка {line_number}: комментарий в круглых скобках не закрыт."
        )
    line = line.split(";", 1)[0].strip().upper()
    if not line or line == "%":
        return {}

    matches = list(_WORD_RE.finditer(line))
    remainder = _WORD_RE.sub("", line).strip()
    if not matches or remainder:
        raise NCBackplotError(
            f"Строка {line_number}: обнаружен неподдерживаемый текст или формат NC-блока."
        )

    words: dict[str, list[float]] = {}
    for match in matches:
        letter = match.group(1)
        if letter not in _ALLOWED_WORDS:
            raise NCBackplotError(
                f"Строка {line_number}: адрес {letter} не поддерживается backplot-парсером."
            )
        try:
            value = float(match.group(2))
        except (OverflowError, TypeError, ValueError):
            raise NCBackplotError(
                f"Строка {line_number}: некорректное значение {letter}."
            ) from None
        if not math.isfinite(value):
            raise NCBackplotError(
                f"Строка {line_number}: значение {letter} должно быть конечным."
            )
        if letter in {"G", "M"}:
            words.setdefault(letter, []).append(value)
        else:
            if letter in words:
                raise NCBackplotError(
                    f"Строка {line_number}: адрес {letter} повторяется."
                )
            words[letter] = [value]
    return words


def parse_zentrix_fanuc_nc(source: str) -> NCBackplotResult:
    """Parse only the XYZ motion dialect emitted by ZENTRIX's generic FANUC writer.

    G83 is displayed as an idealized full-retract peck sequence to the R plane.
    Tool-length offsets, machine kinematics and collisions are not modelled.
    """
    if not isinstance(source, str):
        raise NCBackplotError("Содержимое NC-файла должно быть текстом.")
    if not source.strip():
        raise NCBackplotError("NC-файл пуст.")
    if len(source) > _MAX_PROGRAM_CHARS:
        raise NCBackplotError("NC-файл превышает лимит backplot-парсера.")
    lines = source.splitlines()
    if len(lines) > _MAX_PROGRAM_LINES:
        raise NCBackplotError("В NC-файле слишком много строк для backplot-парсера.")

    units_mm = False
    absolute_mode = False
    xy_plane = False
    feed_per_minute = False
    g54_selected = False
    current: tuple[float | None, float | None, float | None] = (None, None, None)
    moves: list[ToolpathMove] = []
    pass_levels: list[float] = []
    cycles_used: list[str] = []
    drilled_holes = 0
    program_number = None
    active_cycle: _DrillingCycle | None = None
    saw_program_end = False
    saw_program_start = False

    def append_move(
        target: tuple[float, float, float],
        motion: str,
        feed_rate: float = 0.0,
        line_number: int = 0,
    ) -> None:
        nonlocal current
        if any(value is None for value in current):
            raise NCBackplotError(
                f"Строка {line_number}: для построения движения не хватает начальных XYZ-координат."
            )
        start = tuple(float(value) for value in current)
        end = tuple(float(value) for value in target)
        if math.dist(start, end) > _TOL:
            moves.append(ToolpathMove(start, end, motion, float(feed_rate)))
        current = end

    def require_motion_header(line_number: int) -> None:
        if not (units_mm and absolute_mode and xy_plane and feed_per_minute and g54_selected):
            raise NCBackplotError(
                f"Строка {line_number}: перед движениями требуются G21, G17, G90, G94 и G54."
            )

    def drill_hole(
        x_value: float,
        y_value: float,
        cycle: _DrillingCycle,
        line_number: int,
    ) -> None:
        nonlocal drilled_holes
        if any(value is None for value in current):
            raise NCBackplotError(
                f"Строка {line_number}: перед циклом сверления должны быть заданы XYZ."
            )
        current_z = float(current[2])
        if abs(current_z - cycle.initial_plane_z) > _TOL:
            raise NCBackplotError(
                f"Строка {line_number}: текущая Z не совпадает с исходной плоскостью G98."
            )

        append_move(
            (x_value, y_value, cycle.initial_plane_z),
            "rapid",
            line_number=line_number,
        )
        append_move(
            (x_value, y_value, cycle.retract_z),
            "rapid",
            line_number=line_number,
        )

        if cycle.code == "G81":
            append_move(
                (x_value, y_value, cycle.bottom_z),
                "cut",
                cycle.feed_rate,
                line_number,
            )
            pass_levels.append(cycle.bottom_z)
            append_move(
                (x_value, y_value, cycle.initial_plane_z),
                "rapid",
                line_number=line_number,
            )
        else:
            assert cycle.peck_depth is not None
            travel = cycle.retract_z - cycle.bottom_z
            peck_count = int(math.ceil(travel / cycle.peck_depth - _TOL))
            if peck_count < 1 or peck_count > _MAX_PECKS_PER_HOLE:
                raise NCBackplotError(
                    f"Строка {line_number}: количество G83 peck-проходов вне допустимого диапазона."
                )
            for peck_index in range(1, peck_count + 1):
                target_z = max(
                    cycle.bottom_z,
                    cycle.retract_z - cycle.peck_depth * peck_index,
                )
                append_move(
                    (x_value, y_value, target_z),
                    "cut",
                    cycle.feed_rate,
                    line_number,
                )
                pass_levels.append(target_z)
                append_move(
                    (x_value, y_value, cycle.retract_z),
                    "rapid",
                    line_number=line_number,
                )
            append_move(
                (x_value, y_value, cycle.initial_plane_z),
                "rapid",
                line_number=line_number,
            )
        drilled_holes += 1

    for line_number, raw_line in enumerate(lines, start=1):
        words = _parse_words(raw_line, line_number)
        if not words:
            continue
        if "P" in words:
            raise NCBackplotError(
                f"Строка {line_number}: адрес P не поддерживается фрезерным backplot-парсером."
            )
        if saw_program_end:
            raise NCBackplotError(
                f"Строка {line_number}: после M30 не допускаются дополнительные NC-блоки."
            )

        g_codes = [_integer_word(value, "G", line_number) for value in words.get("G", [])]
        m_codes = [_integer_word(value, "M", line_number) for value in words.get("M", [])]
        if len(g_codes) != len(set(g_codes)) or len(m_codes) != len(set(m_codes)):
            raise NCBackplotError(f"Строка {line_number}: повторяющийся G- или M-код.")
        unsupported_g = set(g_codes) - _ALLOWED_G_CODES
        if unsupported_g:
            codes = ", ".join(f"G{code}" for code in sorted(unsupported_g))
            raise NCBackplotError(
                f"Строка {line_number}: команды {codes} не поддерживаются этим backplot-парсером."
            )
        unsupported_m = set(m_codes) - _ALLOWED_M_CODES
        if unsupported_m:
            codes = ", ".join(f"M{code}" for code in sorted(unsupported_m))
            raise NCBackplotError(
                f"Строка {line_number}: команды {codes} не поддерживаются этим backplot-парсером."
            )

        if "O" in words:
            if saw_program_start:
                raise NCBackplotError(f"Строка {line_number}: найден повторный номер программы O.")
            program_number = _integer_word(words["O"][0], "O", line_number)
            if not 1 <= program_number <= 9999:
                raise NCBackplotError(
                    f"Строка {line_number}: номер программы O вне диапазона 1–9999."
                )
            saw_program_start = True
        if "N" in words:
            _integer_word(words["N"][0], "N", line_number)
        if "T" in words:
            _integer_word(words["T"][0], "T", line_number)
        if "H" in words:
            _integer_word(words["H"][0], "H", line_number)
        if "S" in words and words["S"][0] <= 0:
            raise NCBackplotError(f"Строка {line_number}: обороты S должны быть положительными.")

        for code in g_codes:
            if code == 17:
                xy_plane = True
            elif code == 21:
                units_mm = True
            elif code == 90:
                absolute_mode = True
            elif code == 94:
                feed_per_minute = True
            elif code == 54:
                g54_selected = True

        if 30 in m_codes:
            if active_cycle is not None:
                raise NCBackplotError(
                    f"Строка {line_number}: перед M30 необходимо отменить цикл сверления командой G80."
                )
            if any(letter in words for letter in ("X", "Y", "Z", "R", "Q", "F")):
                raise NCBackplotError(f"Строка {line_number}: M30 не должен содержать координаты.")
            saw_program_end = True
            continue

        if 80 in g_codes:
            if any(letter in words for letter in ("X", "Y", "Z", "R", "Q", "F")):
                raise NCBackplotError(f"Строка {line_number}: G80 не должен содержать координаты.")
            active_cycle = None
            continue

        cycle_codes = [code for code in g_codes if code in {81, 83}]
        if cycle_codes:
            if len(cycle_codes) != 1:
                raise NCBackplotError(f"Строка {line_number}: допускается только один цикл сверления.")
            if active_cycle is not None:
                raise NCBackplotError(
                    f"Строка {line_number}: предыдущий цикл сверления не отменён командой G80."
                )
            require_motion_header(line_number)
            if 98 not in g_codes:
                raise NCBackplotError(
                    f"Строка {line_number}: поддерживаются только циклы сверления с возвратом G98."
                )
            if any(code in g_codes for code in {0, 1}):
                raise NCBackplotError(f"Строка {line_number}: G81/G83 нельзя смешивать с G0/G1.")
            if any(value is None for value in current):
                raise NCBackplotError(
                    f"Строка {line_number}: перед циклом сверления должны быть заданы XYZ."
                )
            required = {"X", "Y", "Z", "R", "F"}
            if not required.issubset(words):
                missing = ", ".join(sorted(required - set(words)))
                raise NCBackplotError(
                    f"Строка {line_number}: для цикла сверления отсутствуют адреса {missing}."
                )
            code = cycle_codes[0]
            peck_depth = words.get("Q", [None])[0]
            if code == 81 and peck_depth is not None:
                raise NCBackplotError(f"Строка {line_number}: G81 не должен содержать Q.")
            if code == 83 and (
                peck_depth is None or peck_depth <= 0
            ):
                raise NCBackplotError(f"Строка {line_number}: для G83 требуется Q больше нуля.")
            feed = words["F"][0]
            if feed <= 0:
                raise NCBackplotError(f"Строка {line_number}: подача F должна быть больше нуля.")
            initial_z = float(current[2])
            retract_z = words["R"][0]
            bottom_z = words["Z"][0]
            if retract_z > initial_z + _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: плоскость R не должна находиться выше исходной плоскости G98."
                )
            if bottom_z >= retract_z - _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: глубина Z должна находиться ниже плоскости R."
                )
            active_cycle = _DrillingCycle(
                code=f"G{code}",
                bottom_z=bottom_z,
                retract_z=retract_z,
                initial_plane_z=initial_z,
                peck_depth=peck_depth,
                feed_rate=feed,
            )
            cycles_used.append(active_cycle.code)
            drill_hole(words["X"][0], words["Y"][0], active_cycle, line_number)
            continue

        if 98 in g_codes:
            raise NCBackplotError(
                f"Строка {line_number}: G98 поддерживается только вместе с G81 или G83."
            )

        if active_cycle is not None:
            allowed_modal = {"N", "X", "Y"}
            unexpected = set(words) - allowed_modal
            if unexpected or not {"X", "Y"}.issubset(words):
                raise NCBackplotError(
                    f"Строка {line_number}: в модальном цикле сверления ожидаются только новые координаты X/Y."
                )
            drill_hole(words["X"][0], words["Y"][0], active_cycle, line_number)
            continue

        motion_codes = [code for code in g_codes if code in {0, 1}]
        axes = {
            axis: words[axis][0]
            for axis in ("X", "Y", "Z")
            if axis in words
        }
        if not axes:
            if motion_codes:
                raise NCBackplotError(f"Строка {line_number}: G0/G1 без координат.")
            continue
        if len(motion_codes) != 1:
            raise NCBackplotError(
                f"Строка {line_number}: для XYZ-движения требуется ровно один G0 или G1."
            )
        require_motion_header(line_number)
        if 43 in g_codes and 0 not in motion_codes:
            raise NCBackplotError(f"Строка {line_number}: G43 допускается только вместе с G0.")
        if "Q" in words or "R" in words:
            raise NCBackplotError(
                f"Строка {line_number}: Q/R допускаются только в цикле G83/G81."
            )
        motion = "rapid" if motion_codes[0] == 0 else "cut"
        feed = words.get("F", [0.0])[0]
        if motion == "cut" and feed <= 0:
            raise NCBackplotError(
                f"Строка {line_number}: для G1 требуется положительная подача F."
            )
        if motion == "rapid" and "F" in words:
            raise NCBackplotError(f"Строка {line_number}: для G0 адрес F не поддерживается.")

        previous = current
        candidate = list(current)
        axis_indices = {"X": 0, "Y": 1, "Z": 2}
        for axis, value in axes.items():
            candidate[axis_indices[axis]] = value
        if all(value is not None for value in previous) and all(
            value is not None for value in candidate
        ):
            start = tuple(float(value) for value in previous)
            end = tuple(float(value) for value in candidate)
            xy_changed = abs(end[0] - start[0]) > _TOL or abs(end[1] - start[1]) > _TOL
            z_changed = abs(end[2] - start[2]) > _TOL
            if motion == "rapid" and xy_changed and z_changed:
                raise NCBackplotError(
                    f"Строка {line_number}: быстрое движение G0 не может одновременно менять XY и Z."
                )
            if motion == "rapid" and z_changed and end[2] < start[2] - _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: быстрое движение G0 направлено вниз по Z и запрещено."
                )
            if math.dist(start, end) > _TOL:
                moves.append(ToolpathMove(start, end, motion, feed))
        current = tuple(candidate)

    if not saw_program_start or program_number is None:
        raise NCBackplotError("Не найден заголовок программы O####.")
    if not saw_program_end:
        raise NCBackplotError("Не найден завершающий блок M30.")
    if active_cycle is not None:
        raise NCBackplotError("Цикл сверления не отменён командой G80.")
    if not moves or not any(move.motion == "cut" for move in moves):
        raise NCBackplotError("В NC-файле не найдены движения для backplot.")

    warnings = (
        "Backplot разбирает только ограниченный XYZ-диалект ZENTRIX: G0/G1 и G81/G83 с G98.",
        "G83 раскрыт как идеализированная последовательность полных отводов к R-плоскости; точная логика конкретного ЧПУ может отличаться.",
        "G43/H, длина инструмента, станочная кинематика, оснастка и столкновения не моделируются.",
        "Координаты NC показаны относительно G54; для совмещения с CAD требуется выбрать тот же WCS origin, что использовался при экспорте.",
        "Это визуальная проверка текстовой траектории, а не симулятор конкретного ЧПУ и не подтверждение безопасности программы.",
    )
    toolpath = ToolpathResult(
        name="NC backplot — ограниченный FANUC preview",
        moves=tuple(moves),
        pass_levels_mm=tuple(sorted(set(pass_levels))),
        lane_count=sum(move.motion == "cut" for move in moves),
        stepover_mm=0.0,
        estimated_time_seconds=0.0,
        warnings=warnings,
    )
    return NCBackplotResult(
        toolpath=toolpath,
        program_number=program_number,
        drilling_cycles=tuple(dict.fromkeys(cycles_used)),
        drilled_hole_count=drilled_holes,
        source_line_count=len(lines),
    )


_TURNING_ALLOWED_G_CODES = frozenset({0, 1, 18, 21, 40, 50, 54, 75, 76, 80, 90, 97, 98})
_TURNING_ALLOWED_M_CODES = frozenset({0, 3, 5, 30})


def parse_zentrix_fanuc_turning_nc(source: str) -> NCBackplotResult:
    """Parse the limited ZENTRIX FANUC turning subset.

    X addresses are programmed in diameter mode and divided by two for radial
    display. The generated two-block G75 variant is shown as one radial
    envelope at the current Z; peck increments and R retracts are not expanded.
    The generated two-block G76 variant is shown as a radial entry and an axial
    root-diameter envelope; the thread helix and actual cycle passes are omitted.
    Other turning canned cycles remain unsupported.
    """
    if not isinstance(source, str):
        raise NCBackplotError("Содержимое NC-файла должно быть текстом.")
    if not source.strip():
        raise NCBackplotError("NC-файл пуст.")
    if len(source) > _MAX_PROGRAM_CHARS:
        raise NCBackplotError("NC-файл превышает лимит backplot-парсера.")
    lines = source.splitlines()
    if len(lines) > _MAX_PROGRAM_LINES:
        raise NCBackplotError("В NC-файле слишком много строк для backplot-парсера.")

    units_mm = False
    absolute_mode = False
    xz_plane = False
    feed_per_minute = False
    g54_selected = False
    cutter_comp_cancelled = False
    fixed_cycles_cancelled = False
    constant_rpm_mode = False
    spindle_limit_seen = False
    current_x_diameter: float | None = None
    current_z: float | None = None
    pending_g75_return: float | None = None
    pending_g75_start_x: float | None = None
    g75_cycle_count = 0
    pending_g76: dict[str, float | int] | None = None
    pending_g76_input_increment: float | None = None
    g76_cycle_count = 0
    moves: list[ToolpathMove] = []
    program_number = None
    saw_program_start = False
    saw_program_end = False
    tool_calls = 0

    def require_motion_header(line_number: int) -> None:
        if not all((
            units_mm,
            absolute_mode,
            xz_plane,
            feed_per_minute,
            g54_selected,
            cutter_comp_cancelled,
            fixed_cycles_cancelled,
            constant_rpm_mode,
            spindle_limit_seen,
        )):
            raise NCBackplotError(
                f"Строка {line_number}: перед токарными движениями требуются "
                "G21, G18, G90, G98, G40, G80, G97, G50 и G54."
            )

    for line_number, raw_line in enumerate(lines, start=1):
        g76_unit_match = _G76_INPUT_UNIT_RE.fullmatch(raw_line.strip())
        if g76_unit_match:
            if pending_g76 is not None or pending_g76_input_increment is not None:
                raise NCBackplotError(
                    f"Строка {line_number}: единица ввода G76 объявлена повторно или внутри незавершённого цикла."
                )
            try:
                input_increment = float(g76_unit_match.group(1))
            except (OverflowError, TypeError, ValueError):
                raise NCBackplotError(
                    f"Строка {line_number}: некорректная единица ввода G76."
                ) from None
            if not any(
                math.isclose(input_increment, allowed, rel_tol=0.0, abs_tol=1e-12)
                for allowed in _G76_ALLOWED_INPUT_UNITS
            ):
                raise NCBackplotError(
                    f"Строка {line_number}: G76 поддерживает только единицы ввода 0.0001, 0.001 или 0.01 мм."
                )
            pending_g76_input_increment = input_increment
            continue

        words = _parse_words(raw_line, line_number)
        if not words:
            continue
        if saw_program_end:
            raise NCBackplotError(
                f"Строка {line_number}: после M30 не допускаются дополнительные NC-блоки."
            )

        g_codes = [_integer_word(value, "G", line_number) for value in words.get("G", [])]
        m_codes = [_integer_word(value, "M", line_number) for value in words.get("M", [])]
        if len(g_codes) != len(set(g_codes)) or len(m_codes) != len(set(m_codes)):
            raise NCBackplotError(f"Строка {line_number}: повторяющийся G- или M-код.")

        if pending_g75_return is not None and 75 not in g_codes:
            raise NCBackplotError(
                f"Строка {line_number}: после G75 R ожидается второй блок G75 X/P/F; "
                "между частями цикла не допускаются другие команды."
            )
        if pending_g76 is not None and 76 not in g_codes:
            raise NCBackplotError(
                f"Строка {line_number}: после первого блока G76 ожидается второй блок G76 X/Z/R/P/Q/F."
            )
        if pending_g76_input_increment is not None and 76 not in g_codes:
            raise NCBackplotError(
                f"Строка {line_number}: после комментария единиц ввода ожидается первый блок G76 P/Q/R."
            )
        unsupported_cycles = set(g_codes).intersection({71, 72, 73, 74})
        if unsupported_cycles:
            codes = ", ".join(f"G{code}" for code in sorted(unsupported_cycles))
            raise NCBackplotError(
                f"Строка {line_number}: циклы G71/G72/G73/G74 ({codes}) пока не поддерживаются "
                "токарным backplot-парсером; загрузите программу без этих циклов или "
                "используйте отдельную проверку цикла на целевом ЧПУ."
            )

        unsupported_g = set(g_codes) - _TURNING_ALLOWED_G_CODES
        if unsupported_g:
            codes = ", ".join(f"G{code}" for code in sorted(unsupported_g))
            raise NCBackplotError(
                f"Строка {line_number}: команды {codes} не поддерживаются токарным backplot-парсером."
            )
        unsupported_m = set(m_codes) - _TURNING_ALLOWED_M_CODES
        if unsupported_m:
            codes = ", ".join(f"M{code}" for code in sorted(unsupported_m))
            raise NCBackplotError(
                f"Строка {line_number}: команды {codes} не поддерживаются токарным backplot-парсером."
            )

        if "O" in words:
            if saw_program_start:
                raise NCBackplotError(f"Строка {line_number}: найден повторный номер программы O.")
            program_number = _integer_word(words["O"][0], "O", line_number)
            if not 1 <= program_number <= 9999:
                raise NCBackplotError(
                    f"Строка {line_number}: номер программы O вне диапазона 1–9999."
                )
            saw_program_start = True
        if "N" in words:
            _integer_word(words["N"][0], "N", line_number)
        if "T" in words:
            tool_code = _integer_word(words["T"][0], "T", line_number)
            if not 1 <= tool_code <= 9999:
                raise NCBackplotError(f"Строка {line_number}: номер T вне диапазона 1–9999.")
            tool_calls += 1
        if "H" in words:
            raise NCBackplotError(f"Строка {line_number}: токарный backplot не поддерживает H-корректор.")
        if "S" in words and words["S"][0] <= 0:
            raise NCBackplotError(f"Строка {line_number}: обороты S должны быть положительными.")

        for code in g_codes:
            if code == 18:
                xz_plane = True
            elif code == 21:
                units_mm = True
            elif code == 40:
                cutter_comp_cancelled = True
            elif code == 50:
                if "S" not in words:
                    raise NCBackplotError(
                        f"Строка {line_number}: G50 должен содержать ограничение оборотов S."
                    )
                spindle_limit_seen = True
            elif code == 54:
                g54_selected = True
            elif code == 80:
                fixed_cycles_cancelled = True
            elif code == 90:
                absolute_mode = True
            elif code == 97:
                constant_rpm_mode = True
            elif code == 98:
                feed_per_minute = True

        if 76 in g_codes:
            if len(g_codes) != 1 or m_codes:
                raise NCBackplotError(
                    f"Строка {line_number}: блок G76 должен содержать только один G76 без M-кодов."
                )
            require_motion_header(line_number)
            if current_x_diameter is None or current_z is None:
                raise NCBackplotError(
                    f"Строка {line_number}: перед G76 задайте исходные координаты X и Z через G00."
                )
            if pending_g76 is None:
                if pending_g76_input_increment is None:
                    raise NCBackplotError(
                        f"Строка {line_number}: для G76 требуется комментарий ZENTRIX с единицей ввода P/Q."
                    )
                if set(words) - {"N", "G", "P", "Q", "R"}:
                    raise NCBackplotError(
                        f"Строка {line_number}: первый блок G76 поддерживает только P/Q/R."
                    )
                if not all(letter in words for letter in ("P", "Q", "R")):
                    raise NCBackplotError(
                        f"Строка {line_number}: первый блок G76 требует целый P, целый Q и R0."
                    )
                p_format = _integer_word(words["P"][0], "P", line_number)
                finishing_passes = p_format // 10000
                included_angle = p_format % 10000
                if not 0 <= finishing_passes <= 9 or included_angle != 60:
                    raise NCBackplotError(
                        f"Строка {line_number}: первый блок G76 поддерживает формат Pnn0060 для резьбы 60°."
                    )
                q_min = _integer_word(words["Q"][0], "Q", line_number)
                if not 1 <= q_min <= 999_999_999:
                    raise NCBackplotError(
                        f"Строка {line_number}: минимальная глубина Q G76 должна быть целым положительным числом."
                    )
                if abs(words["R"][0]) > _TOL:
                    raise NCBackplotError(
                        f"Строка {line_number}: в ограниченном G76 R должен быть равен нулю."
                    )
                pending_g76 = {
                    "start_x": current_x_diameter,
                    "start_z": current_z,
                    "q_min": q_min,
                    "input_increment": pending_g76_input_increment,
                }
                pending_g76_input_increment = None
                continue

            if set(words) - {"N", "G", "X", "Z", "R", "P", "Q", "F"}:
                names = ", ".join(sorted(set(words) - {"N", "G", "X", "Z", "R", "P", "Q", "F"}))
                raise NCBackplotError(
                    f"Строка {line_number}: второй блок G76 поддерживает только X/Z/R/P/Q/F."
                )
            if not all(letter in words for letter in ("X", "Z", "R", "P", "Q", "F")):
                raise NCBackplotError(
                    f"Строка {line_number}: второй блок G76 требует X, Z, R, целые P/Q и F."
                )
            start_x = float(pending_g76["start_x"])
            start_z = float(pending_g76["start_z"])
            if abs(current_x_diameter - start_x) > _TOL or abs(current_z - start_z) > _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: координаты изменились между двумя блоками G76."
                )
            target_x = words["X"][0]
            target_z = words["Z"][0]
            if target_x <= 0.0 or target_x >= start_x - _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: конечный диаметр X G76 должен быть положительным и меньше исходного."
                )
            if target_z <= start_z + _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: конечный Z G76 должен быть дальше начального Z по +Z."
                )
            if abs(words["R"][0]) > _TOL:
                raise NCBackplotError(
                    f"Строка {line_number}: в ограниченном G76 R должен быть равен нулю."
                )
            p_total = _integer_word(words["P"][0], "P", line_number)
            q_first = _integer_word(words["Q"][0], "Q", line_number)
            q_min = int(pending_g76["q_min"])
            if not 1 <= q_min <= q_first <= p_total <= 999_999_999:
                raise NCBackplotError(
                    f"Строка {line_number}: глубины P/Q второго блока G76 должны удовлетворять 0 < Qmin ≤ Q ≤ P."
                )
            if words["F"][0] <= 0.0:
                raise NCBackplotError(
                    f"Строка {line_number}: шаг резьбы F второго блока G76 должен быть положительным."
                )
            input_increment = float(pending_g76["input_increment"])
            radial_depth = (start_x - target_x) / 2.0
            if not math.isclose(
                radial_depth, p_total * input_increment,
                rel_tol=0.0, abs_tol=input_increment / 2.0 + 1e-6,
            ):
                raise NCBackplotError(
                    f"Строка {line_number}: P G76 не соответствует разнице диаметров X и выбранной единице ввода."
                )
            if q_first * input_increment > radial_depth + input_increment / 2.0 + 1e-6:
                raise NCBackplotError(
                    f"Строка {line_number}: первый проход Q G76 превышает общую радиальную глубину."
                )
            # Deliberately show only radial entry and axial root-diameter envelope.
            # Thread flanks, phase and actual pass sequence are not reconstructed.
            root_radius = target_x / 2.0
            major_radius = start_x / 2.0
            radial_start = (major_radius, 0.0, start_z)
            radial_end = (root_radius, 0.0, start_z)
            axial_end = (root_radius, 0.0, target_z)
            moves.append(ToolpathMove(radial_start, radial_end, "cut", 0.0))
            moves.append(ToolpathMove(radial_end, axial_end, "cut", 0.0))
            current_x_diameter = target_x
            current_z = target_z
            pending_g76 = None
            g76_cycle_count += 1
            continue

        if 75 in g_codes:
            if len(g_codes) != 1 or m_codes:
                raise NCBackplotError(
                    f"Строка {line_number}: блок G75 должен содержать только один G75 без M-кодов."
                )
            require_motion_header(line_number)
            if current_x_diameter is None or current_z is None:
                raise NCBackplotError(
                    f"Строка {line_number}: перед G75 задайте исходные координаты X и Z через G00."
                )

            if "R" in words:
                if pending_g75_return is not None:
                    raise NCBackplotError(
                        f"Строка {line_number}: предыдущий цикл G75 не завершён."
                    )
                if set(words) - {"N", "G", "R"}:
                    raise NCBackplotError(
                        f"Строка {line_number}: первый блок G75 должен иметь только адрес R и необязательный N."
                    )
                retract_mm = words["R"][0]
                if not 0.0 < retract_mm <= 10.0:
                    raise NCBackplotError(
                        f"Строка {line_number}: отвод G75 R должен находиться в диапазоне (0; 10] мм."
                    )
                pending_g75_return = retract_mm
                pending_g75_start_x = current_x_diameter
                continue

            if "X" in words:
                if pending_g75_return is None or pending_g75_start_x is None:
                    raise NCBackplotError(
                        f"Строка {line_number}: второй блок G75 X/P/F не имеет предшествующего G75 R."
                    )
                if set(words) - {"N", "G", "X", "P", "F"}:
                    names = ", ".join(sorted(set(words) - {"N", "G", "X", "P", "F"}))
                    raise NCBackplotError(
                        f"Строка {line_number}: адреса {names} не поддерживаются во втором блоке G75."
                    )
                if "P" not in words or "F" not in words:
                    raise NCBackplotError(
                        f"Строка {line_number}: второй блок G75 требует целый P и положительную подачу F."
                    )
                peck_increment = _integer_word(words["P"][0], "P", line_number)
                if not 1 <= peck_increment <= 999_999_999:
                    raise NCBackplotError(
                        f"Строка {line_number}: адрес P G75 должен быть целым числом от 1 до 999999999."
                    )
                feed = words["F"][0]
                if feed <= 0.0:
                    raise NCBackplotError(
                        f"Строка {line_number}: подача F во втором блоке G75 должна быть положительной."
                    )
                final_x_diameter = words["X"][0]
                if final_x_diameter < -_TOL:
                    raise NCBackplotError(
                        f"Строка {line_number}: конечный диаметр X в G75 не может быть отрицательным."
                    )
                if final_x_diameter >= pending_g75_start_x - _TOL:
                    raise NCBackplotError(
                        f"Строка {line_number}: G75 должен уменьшать диаметр X относительно исходного положения."
                    )
                start = (pending_g75_start_x / 2.0, 0.0, current_z)
                end = (final_x_diameter / 2.0, 0.0, current_z)
                moves.append(ToolpathMove(start, end, "cut", feed))
                current_x_diameter = final_x_diameter
                pending_g75_return = None
                pending_g75_start_x = None
                g75_cycle_count += 1
                continue

            raise NCBackplotError(
                f"Строка {line_number}: поддерживается только пара блоков G75 R... затем G75 X... P... F...."
            )

        if 30 in m_codes:
            if any(letter in words for letter in ("X", "Z", "R", "Q", "P", "F")):
                raise NCBackplotError(f"Строка {line_number}: M30 не должен содержать координаты.")
            saw_program_end = True
            continue

        axes = {axis: words[axis][0] for axis in ("X", "Z") if axis in words}
        if "Y" in words:
            raise NCBackplotError(
                f"Строка {line_number}: токарный backplot поддерживает только оси X и Z."
            )
        motion_codes = [code for code in g_codes if code in {0, 1}]
        if not axes:
            if motion_codes:
                raise NCBackplotError(f"Строка {line_number}: G00/G01 без координат X/Z.")
            unexpected = set(words) - {"N", "O", "G", "M", "T", "S"}
            if unexpected:
                names = ", ".join(sorted(unexpected))
                raise NCBackplotError(
                    f"Строка {line_number}: адреса {names} не поддерживаются вне движения."
                )
            if 3 in m_codes and not constant_rpm_mode:
                raise NCBackplotError(
                    f"Строка {line_number}: перед M03 требуется режим постоянных оборотов G97."
                )
            continue

        if len(motion_codes) != 1:
            raise NCBackplotError(
                f"Строка {line_number}: для токарных координат требуется ровно один G00 или G01."
            )
        require_motion_header(line_number)
        if set(words) - {"N", "G", "M", "X", "Z", "F"}:
            names = ", ".join(sorted(set(words) - {"N", "G", "M", "X", "Z", "F"}))
            raise NCBackplotError(
                f"Строка {line_number}: адреса {names} не поддерживаются в блоке движения."
            )

        motion = "rapid" if motion_codes[0] == 0 else "cut"
        feed = words.get("F", [0.0])[0]
        if motion == "cut" and feed <= 0:
            raise NCBackplotError(
                f"Строка {line_number}: для G01 требуется положительная подача F в мм/мин."
            )
        if motion == "rapid" and "F" in words:
            raise NCBackplotError(f"Строка {line_number}: для G00 адрес F не поддерживается.")

        previous_x = current_x_diameter
        previous_z = current_z
        candidate_x = words.get("X", [current_x_diameter])[0]
        candidate_z = words.get("Z", [current_z])[0]
        if candidate_x is not None and candidate_x < -_TOL:
            raise NCBackplotError(
                f"Строка {line_number}: диаметр X не может быть отрицательным."
            )

        if previous_x is not None and previous_z is not None:
            if candidate_x is None or candidate_z is None:
                raise NCBackplotError(
                    f"Строка {line_number}: не удалось восстановить текущее положение X/Z."
                )
            x_changed = abs(candidate_x - previous_x) > _TOL
            z_changed = abs(candidate_z - previous_z) > _TOL
            if motion == "rapid" and x_changed and z_changed:
                raise NCBackplotError(
                    f"Строка {line_number}: диагональный быстрый ход G00 по X/Z запрещён в backplot."
                )
            start = (previous_x / 2.0, 0.0, previous_z)
            end = (candidate_x / 2.0, 0.0, candidate_z)
            if math.dist(start, end) > _TOL:
                moves.append(ToolpathMove(start, end, motion, feed))

        current_x_diameter = candidate_x
        current_z = candidate_z

    if pending_g75_return is not None:
        raise NCBackplotError(
            "Цикл G75 не завершён: после первого блока G75 R отсутствует второй блок G75 X/P/F."
        )
    if pending_g76 is not None:
        raise NCBackplotError(
            "Цикл G76 не завершён: после первого блока G76 P/Q/R отсутствует второй блок G76 X/Z/R/P/Q/F."
        )
    if pending_g76_input_increment is not None:
        raise NCBackplotError(
            "Комментарий единиц ввода G76 не используется полным двухблочным циклом G76."
        )
    if not saw_program_start or program_number is None:
        raise NCBackplotError("Не найден заголовок программы O####.")
    if not saw_program_end:
        raise NCBackplotError("Не найден завершающий блок M30.")
    if tool_calls == 0:
        raise NCBackplotError("В токарной программе не найден вызов инструмента T.")
    if not moves or not any(move.motion == "cut" for move in moves):
        raise NCBackplotError("В токарном NC-файле не найдены движения для backplot.")

    g75_warning = (
        f"G75: {g75_cycle_count} цикл(а) показаны одной радиальной огибающей на фиксированном Z; "
        "P-peck и R-отвод не раскрываются и не моделируются."
        if g75_cycle_count
        else "G75 не найден; P-peck и R-отвод не моделируются."
    )
    g76_warning = (
        f"G76: {g76_cycle_count} цикл(а) показаны радиальным входом и осевой огибающей по диаметру впадин; "
        "винтовая линия, фазы, последовательность врезаний и отвод цикла не реконструируются."
        if g76_cycle_count
        else "G76 не найден; цикл наружной резьбы не моделируется."
    )
    warnings = (
        "Токарный backplot читает ограниченный диалект FANUC G00/G01 и строго ограниченные двухблочные G75/G76 в режимах G21/G18/G90/G98/G54.",
        "Адрес X задан как диаметр и отображается как радиус X/2 на одной стороне оси шпинделя.",
        g75_warning,
        g76_warning,
        "Компенсация вершины пластины, инструмент/державка, полная огибающая G75/G76, кинематика станка и зазоры до патрона/кулачков не моделируются.",
        "Это визуализация ограниченного текстового пути, а не симулятор конкретного FANUC и не подтверждение безопасности NC.",
    )
    toolpath = ToolpathResult(
        name="NC backplot — ограниченный FANUC turning preview",
        moves=tuple(moves),
        pass_levels_mm=tuple(sorted({
            move.end[2] for move in moves if move.motion == "cut"
        })),
        lane_count=sum(move.motion == "cut" for move in moves),
        stepover_mm=0.0,
        estimated_time_seconds=0.0,
        warnings=warnings,
    )
    return NCBackplotResult(
        toolpath=toolpath,
        program_number=program_number,
        drilling_cycles=(),
        drilled_hole_count=0,
        source_line_count=len(lines),
        dialect="turning",
    )


def parse_zentrix_fanuc_program(source: str) -> NCBackplotResult:
    """Dispatch only between the two explicit ZENTRIX FANUC preview headers."""
    if not isinstance(source, str):
        raise NCBackplotError("Содержимое NC-файла должно быть текстом.")
    turning_header = any(
        marker in source
        for marker in (
            "(X OUTPUT IS DIAMETER; Z IS RELATIVE TO G54)",
            "(ZENTRIX CAM - GENERIC FANUC TURNING PREVIEW)",
            "(ZENTRIX CAM - GENERIC FANUC TWO-BLOCK G76 THREADING PREVIEW)",
        )
    )
    if turning_header:
        return parse_zentrix_fanuc_turning_nc(source)
    return parse_zentrix_fanuc_nc(source)
