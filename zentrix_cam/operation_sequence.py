"""Safe aggregation of independently generated CAM operation paths."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Mapping, Sequence

from zentrix_cam.cam_library import MachinePreset, ToolDefinition
from zentrix_cam.cam_setup import StockResult
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult
from zentrix_cam.toolpath_validation import validate_toolpath_result


def combine_operation_toolpaths(
    operations: Sequence[dict],
    toolpaths: Mapping[str, ToolpathResult],
    tools: Mapping[str, ToolDefinition],
    stock: StockResult,
    machine: MachinePreset,
) -> ToolpathResult:
    """Combine paths in project order, allowing only one tool and one spindle speed.

    Every path must begin and end at the same verified safe Z. Between operations,
    only a horizontal rapid at that safe height is inserted.
    """
    if not operations:
        raise ValueError("В CAM-проекте нет операций для объединения.")
    missing = [
        str(item.get("name", item.get("id", "без имени")))
        for item in operations
        if item.get("id") not in toolpaths
    ]
    if missing:
        raise ValueError(
            "Не рассчитаны траектории операций: " + ", ".join(missing)
            + ". Пересчитайте эти операции перед экспортом."
        )

    tool_ids = {item.get("tool_id") for item in operations}
    if len(tool_ids) != 1:
        raise ValueError(
            "Общий FANUC-файл пока поддерживает только операции с одним "
            "инструментом. Разные инструменты требуют проверенной логики "
            "смены инструмента и коррекции длины."
        )
    tool_id = next(iter(tool_ids))
    if tool_id not in tools:
        raise ValueError(f"Инструмент {tool_id!r} отсутствует в библиотеке.")
    tool = tools[tool_id]

    rpm_values = set()
    clearance_values = set()
    for item in operations:
        parameters = item.get("parameters", {})
        try:
            rpm_value = parameters["spindle_rpm"]
            clearance_value = parameters["safe_clearance_mm"]
        except (KeyError, TypeError):
            raise ValueError(
                f"Операция «{item.get('name', item.get('id'))}» не содержит "
                "корректные обороты или безопасный зазор."
            ) from None
        operation_name = item.get("name", item.get("id"))
        if isinstance(rpm_value, bool):
            raise ValueError(
                f"Операция «{operation_name}»: обороты шпинделя "
                "должны быть конечным положительным целым числом."
            )
        if isinstance(clearance_value, bool):
            raise ValueError(
                f"Операция «{operation_name}»: безопасный зазор должен быть положительным числом."
            )
        try:
            rpm = float(rpm_value)
            clearance = float(clearance_value)
        except (TypeError, ValueError):
            raise ValueError(
                f"Операция «{operation_name}» не содержит "
                "корректные обороты или безопасный зазор."
            ) from None
        if not math.isfinite(rpm) or rpm < 1 or not rpm.is_integer():
            raise ValueError(
                f"Операция «{item.get('name', item.get('id'))}»: обороты шпинделя "
                "должны быть конечным положительным целым числом."
            )
        rpm_values.add(int(rpm))
        clearance_values.add(clearance)
    if len(rpm_values) != 1:
        raise ValueError(
            "Общий FANUC-файл пока поддерживает только одинаковые обороты "
            "шпинделя во всех операциях."
        )
    if len(clearance_values) != 1:
        raise ValueError(
            "Для общей последовательности задайте одинаковый безопасный "
            "зазор во всех операциях."
        )
    spindle_rpm = next(iter(rpm_values))
    clearance = next(iter(clearance_values))
    if not math.isfinite(clearance) or clearance <= 0:
        raise ValueError("Безопасный зазор должен быть положительным числом.")

    safe_z = float(stock.bounds[5]) + clearance
    ordered_paths = [toolpaths[item["id"]] for item in operations]
    combined_moves: list[ToolpathMove] = []
    pass_levels: list[float] = []
    lane_count = 0
    estimated_time = 0.0
    warnings = []

    for index, path in enumerate(ordered_paths):
        validate_toolpath_result(
            path, stock, tool, machine,
            safe_clearance_mm=clearance,
            spindle_rpm=spindle_rpm,
        )
        if not path.moves:
            raise ValueError(f"Операция №{index + 1} содержит пустую траекторию.")
        first = path.moves[0].start
        last = path.moves[-1].end
        if abs(float(first[2]) - safe_z) > 1e-6 or abs(float(last[2]) - safe_z) > 1e-6:
            raise ValueError(
                f"Операция «{operations[index].get('name', index + 1)}» "
                "не начинается и не заканчивается на общей безопасной высоте. "
                "Автоматическое соединение запрещено."
            )
        if combined_moves:
            previous = combined_moves[-1].end
            if abs(float(previous[2]) - safe_z) > 1e-6:
                raise ValueError("Предыдущая операция завершилась ниже безопасной высоты.")
            if math.dist(previous, first) > 1e-9:
                if abs(float(first[2]) - float(previous[2])) > 1e-6:
                    raise ValueError("Нельзя безопасно соединить операции по высоте Z.")
                bridge = ToolpathMove(previous, first, "rapid", 0.0)
                combined_moves.append(bridge)
                estimated_time += (
                    math.dist(previous, first) / float(machine.rapid_rate_mm_min) * 60.0
                )
        combined_moves.extend(path.moves)
        pass_levels.extend(path.pass_levels_mm)
        lane_count += int(path.lane_count)
        estimated_time += float(path.estimated_time_seconds)
        warnings.extend(path.warnings)

    result = replace(
        ordered_paths[0],
        name=f"Общая последовательность ({len(operations)} операций)",
        moves=tuple(combined_moves),
        pass_levels_mm=tuple(pass_levels),
        lane_count=lane_count,
        estimated_time_seconds=estimated_time,
        warnings=tuple(dict.fromkeys(warnings + [
            "Операции объединены в исходном порядке проекта.",
            "Разрешён только один инструмент и одна скорость шпинделя.",
            "Межоперационные переходы выполняются по XY на общей безопасной высоте.",
            "Это предварительная 3-осевая траектория; столкновения, зажимы и кинематика станка не проверяются.",
        ])),
    )
    validate_toolpath_result(
        result, stock, tool, machine,
        safe_clearance_mm=clearance,
        spindle_rpm=spindle_rpm,
    )
    return result
