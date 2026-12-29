"""Serializable CAM operation records for multi-operation projects."""
from __future__ import annotations

import json
import math
import uuid
from typing import Any


TURNING_PREVIEW_TOOL_ID = "turning_preview_insert"
DEFAULT_TURNING_TOOL_ID = "turn_cnmg_right"


STRATEGY_IDS = {
    "turning_od": "od_roughing",
    "turning_facing": "turning_facing",
    "turning_id": "id_boring",
    "turning_grooving": "od_grooving",
    "turning_threading": "od_threading",
    "turning_parting": "od_parting",
    "facing": "face_raster",
    "pocket": "rectangular_pocket",
    "circular_pocket": "circular_pocket",
    "circular_contour": "circular_contour",
    "contour": "rectangular_contour",
    "slot": "linear_slot",
    "drilling": "drilling_pattern",
    "roughing_3d": "z_level_roughing_3d",
}
STRATEGY_TYPES = {value: key for key, value in STRATEGY_IDS.items()}
LEGACY_STRATEGY_TYPES = {"face": "facing"}


_MILLING_NUMERIC_PARAMETER_RANGES = {
    "stepover_percent": (10.0, 80.0),
    "total_depth_mm": (0.01, 100000.0),
    "depth_per_pass_mm": (0.01, 100000.0),
    "feed_rate_mm_min": (1.0, 100000.0),
    "safe_clearance_mm": (0.1, 100000.0),
    "center_x_mm": (-100000.0, 100000.0),
    "center_y_mm": (-100000.0, 100000.0),
    "width_mm": (0.1, 100000.0),
    "height_mm": (0.1, 100000.0),
    "circular_pocket_diameter_mm": (0.1, 100000.0),
    "circular_contour_diameter_mm": (0.1, 100000.0),
    "circular_contour_chord_tolerance_mm": (0.001, 10.0),
    "contour_corner_radius_mm": (0.0, 100000.0),
    "slot_start_x_mm": (-100000.0, 100000.0),
    "slot_start_y_mm": (-100000.0, 100000.0),
    "slot_end_x_mm": (-100000.0, 100000.0),
    "slot_end_y_mm": (-100000.0, 100000.0),
    "drill_start_x_mm": (-100000.0, 100000.0),
    "drill_start_y_mm": (-100000.0, 100000.0),
    "drill_circle_center_x_mm": (-100000.0, 100000.0),
    "drill_circle_center_y_mm": (-100000.0, 100000.0),
    "drill_circle_diameter_mm": (0.1, 100000.0),
    "drill_start_angle_deg": (-3600.0, 3600.0),
    "drill_spacing_x_mm": (0.0, 100000.0),
    "drill_spacing_y_mm": (0.0, 100000.0),
    "drill_peck_depth_mm": (0.01, 100000.0),
    "drill_point_angle_deg": (60.0, 179.0),
    "roughing_resolution_mm": (0.25, 5.0),
    "roughing_stock_to_leave_mm": (0.0, 100000.0),
}
_MILLING_INTEGER_PARAMETER_RANGES = {
    "spindle_rpm": (1, 100000),
    "drill_columns": (1, 50),
    "drill_rows": (1, 50),
    "drill_hole_count": (2, 500),
}
_TURNING_NUMERIC_PARAMETER_RANGES = {
    "target_diameter_mm": (0.01, 100000.0),
    "target_diameter_rear_mm": (0.01, 100000.0),
    "radial_depth_per_pass_mm": (0.01, 1000.0),
    "finish_allowance_mm": (0.0, 1000.0),
    "finish_feed_rate_mm_min": (1.0, 100000.0),
    "initial_bore_diameter_mm": (0.1, 100000.0),
    "bore_depth_mm": (0.1, 100000.0),
    "feed_rate_mm_min": (1.0, 100000.0),
    "safe_clearance_mm": (0.1, 1000.0),
    "groove_start_from_front_mm": (0.0, 100000.0),
    "groove_width_mm": (0.1, 100000.0),
    "groove_pitch_mm": (0.1, 100000.0),
    "g75_input_increment_mm": (0.0001, 0.01),
    "g75_return_mm": (0.001, 10.0),
    "thread_pitch_mm": (0.1, 100.0),
    "thread_length_mm": (0.1, 100000.0),
    "thread_min_cut_depth_mm": (0.001, 1000.0),
    "g76_input_increment_mm": (0.0001, 0.01),
    "parting_start_from_front_mm": (0.0, 100000.0),
    "parting_width_mm": (0.1, 30.0),
}
_TURNING_INTEGER_PARAMETER_RANGES = {
    "spindle_rpm": (1, 100000),
    "groove_count": (1, 50),
    "thread_finishing_passes": (0, 9),
}
_TURNING_ENUM_PARAMETER_VALUES = {
    "turning_face": frozenset({"front", "back"}),
    "turning_strategy": frozenset({"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"}),
}
_MILLING_ENUM_PARAMETER_VALUES = {
    "contour_mode": frozenset({"external", "internal"}),
    "circular_contour_mode": frozenset({"external", "internal"}),
    "circular_contour_entry_mode": frozenset({"vertical", "helix"}),
    "pocket_entry_mode": frozenset({"vertical", "ramp"}),
    "circular_pocket_entry_mode": frozenset({"vertical", "helix"}),
    "facing_entry_mode": frozenset({"vertical", "ramp"}),
    "drill_pattern_mode": frozenset({"rectangular", "circular"}),
}
_MILLING_BOOLEAN_PARAMETER_FIELDS = frozenset({"drill_peck_enabled"})
TURNING_OPERATION_TYPES = frozenset({"turning_od", "turning_facing", "turning_id", "turning_grooving", "turning_threading", "turning_parting"})


def validate_operation_parameters(
    operation_type: str, parameters: dict[str, Any]
) -> None:
    """Validate persisted parameter values before they are applied to GUI controls."""
    if not isinstance(parameters, dict):
        raise ValueError("Параметры операции должны быть объектом.")

    is_turning = operation_type in TURNING_OPERATION_TYPES
    numeric_ranges = (
        _TURNING_NUMERIC_PARAMETER_RANGES
        if is_turning else _MILLING_NUMERIC_PARAMETER_RANGES
    )
    integer_ranges = (
        _TURNING_INTEGER_PARAMETER_RANGES
        if is_turning else _MILLING_INTEGER_PARAMETER_RANGES
    )
    enum_values = (
        _TURNING_ENUM_PARAMETER_VALUES
        if is_turning else _MILLING_ENUM_PARAMETER_VALUES
    )

    for field, (minimum, maximum) in numeric_ranges.items():
        if field not in parameters:
            continue
        value = parameters[field]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Параметр операции {field} должен быть числом.")
        try:
            number = float(value)
        except (OverflowError, TypeError, ValueError):
            raise ValueError(f"Параметр операции {field} должен быть конечным числом.") from None
        if not math.isfinite(number) or not minimum <= number <= maximum:
            raise ValueError(
                f"Параметр операции {field} должен находиться в диапазоне "
                f"{minimum:g}–{maximum:g}."
            )

    for field, (minimum, maximum) in integer_ranges.items():
        if field not in parameters:
            continue
        value = parameters[field]
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            raise ValueError(
                f"Параметр операции {field} должен быть целым числом "
                f"от {minimum} до {maximum}."
            )

    if not is_turning:
        for field in _MILLING_BOOLEAN_PARAMETER_FIELDS:
            if field in parameters and not isinstance(parameters[field], bool):
                raise ValueError(f"Параметр операции {field} должен быть логическим значением.")

    if "target_diameter_rear_mm" in parameters and operation_type not in {"turning_od", "turning_id"}:
        raise ValueError("Задний диаметр разрешён только для продольного наружного OD или внутреннего ID точения.")

    for field, allowed_values in enum_values.items():
        if field not in parameters:
            continue
        value = parameters[field]
        if not isinstance(value, str) or value not in allowed_values:
            raise ValueError(f"Некорректное значение параметра операции {field}: {value!r}.")

    if is_turning and operation_type == "turning_threading":
        pitch = parameters.get("thread_pitch_mm")
        length = parameters.get("thread_length_mm")
        minimum = parameters.get("thread_min_cut_depth_mm", 0.05)
        first = parameters.get("radial_depth_per_pass_mm")
        for field, value in (("thread_pitch_mm", pitch), ("thread_length_mm", length),
                             ("thread_min_cut_depth_mm", minimum),
                             ("radial_depth_per_pass_mm", first)):
            if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or float(value) <= 0:
                raise ValueError(f"Для наружной резьбы задайте положительный параметр {field}.")
        total_depth = 0.613435 * float(pitch)
        if float(minimum) > min(float(first), total_depth) + 1e-9:
            raise ValueError("Минимальная глубина резания резьбы не может превышать первый проход.")
        input_increment = parameters.get("g76_input_increment_mm")
        if input_increment is not None and input_increment not in (0.001, 0.0001, 0.01):
            raise ValueError("Для G76 выберите шаг ввода CNC 0.001, 0.0001 или 0.01 мм.")
        major = parameters.get("target_diameter_mm")
        if major is None or isinstance(major, bool) or not isinstance(major, (int, float)):
            raise ValueError("Для наружной резьбы задайте номинальный диаметр.")
        if float(major) - 1.22687 * float(pitch) <= 0:
            raise ValueError("Шаг резьбы слишком велик для заданного номинального диаметра.")
    if is_turning and operation_type == "turning_parting":
        start = parameters.get("parting_start_from_front_mm")
        width = parameters.get("parting_width_mm")
        if start is None or width is None:
            raise ValueError("Для отрезки задайте осевой отступ и ширину отрезной пластины.")
        if (
            isinstance(start, bool) or not isinstance(start, (int, float))
            or isinstance(width, bool) or not isinstance(width, (int, float))
            or not math.isfinite(float(start)) or not math.isfinite(float(width))
            or float(start) < 0 or float(width) <= 0
        ):
            raise ValueError("Параметры отрезки должны содержать неотрицательный отступ и положительную ширину.")
    if is_turning and operation_type == "turning_grooving":
        groove_count = parameters.get("groove_count", 1)
        if groove_count > 1:
            groove_width = parameters.get("groove_width_mm")
            groove_pitch = parameters.get("groove_pitch_mm")
            if groove_width is None or groove_pitch is None:
                raise ValueError("Для нескольких канавок задайте ширину и межцентровый шаг.")
            if groove_pitch <= groove_width + 1e-6:
                raise ValueError("Межцентровый шаг канавок должен быть больше ширины канавки.")

    if is_turning and "turning_tool_id" in parameters:
        tool_id = parameters["turning_tool_id"]
        if not isinstance(tool_id, str) or not tool_id.strip():
            raise ValueError("ID токарного инструмента в параметрах операции должен быть строкой.")


def is_tapered_od_operation_record(operation: dict[str, Any]) -> bool:
    """Return whether an OD record requires a taper-capable post.

    Legacy OD records without a rear diameter remain cylindrical. Malformed
    OD parameters fail closed so unknown geometry cannot reach NC export.
    """
    if not isinstance(operation, dict) or operation.get("operation_type") != "turning_od":
        return False
    parameters = operation.get("parameters", {})
    if not isinstance(parameters, dict):
        return True
    front = parameters.get("target_diameter_mm")
    rear = parameters.get("target_diameter_rear_mm", front)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in (front, rear)):
        return True
    try:
        front_value, rear_value = float(front), float(rear)
    except (OverflowError, TypeError, ValueError):
        return True
    if not math.isfinite(front_value) or not math.isfinite(rear_value):
        return True
    return not math.isclose(front_value, rear_value, rel_tol=0.0, abs_tol=1e-9)


def is_tapered_id_operation_record(operation: dict[str, Any]) -> bool:
    """Return whether an ID record requires a taper-capable post."""
    if not isinstance(operation, dict) or operation.get("operation_type") != "turning_id":
        return False
    parameters = operation.get("parameters", {})
    if not isinstance(parameters, dict):
        return True
    front = parameters.get("target_diameter_mm")
    rear = parameters.get("target_diameter_rear_mm", front)
    if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in (front, rear)):
        return True
    try:
        front_value, rear_value = float(front), float(rear)
    except (OverflowError, TypeError, ValueError):
        return True
    if not math.isfinite(front_value) or not math.isfinite(rear_value):
        return True
    return not math.isclose(front_value, rear_value, rel_tol=0.0, abs_tol=1e-9)


def make_operation_record(
    operation_type: str,
    parameters: dict[str, Any],
    tool_id: str,
    name: str | None = None,
    operation_id: str | None = None,
) -> dict[str, Any]:
    """Create a JSON-safe, independently restorable operation snapshot."""
    if not isinstance(operation_type, str) or operation_type not in STRATEGY_IDS:
        raise ValueError(f"Неподдерживаемый тип CAM-операции: {operation_type!r}")
    if not isinstance(parameters, dict):
        raise ValueError("Параметры операции должны быть объектом.")
    validate_operation_parameters(operation_type, parameters)
    if not isinstance(tool_id, str) or not tool_id.strip():
        raise ValueError("Для CAM-операции необходимо указать инструмент.")
    if operation_id is not None and (
        not isinstance(operation_id, str) or not operation_id.strip()
    ):
        raise ValueError("ID CAM-операции должен быть непустой строкой.")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError("Название CAM-операции должно быть непустой строкой.")
    try:
        safe_parameters = json.loads(
            json.dumps(parameters, ensure_ascii=False, allow_nan=False)
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Параметры операции не могут быть сохранены: {exc}") from exc
    return {
        "id": operation_id or uuid.uuid4().hex,
        "name": name or operation_type,
        "operation_type": operation_type,
        "strategy": STRATEGY_IDS[operation_type],
        "tool_id": tool_id,
        "parameters": safe_parameters,
    }


def duplicate_operation_record(operation: dict[str, Any]) -> dict[str, Any]:
    """Create an independent operation copy with a fresh stable identifier."""
    if not isinstance(operation, dict):
        raise ValueError("Для копирования нужна CAM-операция.")
    return make_operation_record(
        operation_type=operation.get("operation_type"),
        parameters=operation.get("parameters", {}),
        tool_id=operation.get("tool_id"),
        name=f"Копия — {operation.get('name') or operation.get('operation_type')}",
    )


def move_operation_record(
    operations: list[dict[str, Any]], operation_id: str, offset: int
) -> list[dict[str, Any]]:
    """Return a reordered copy of the operation list; offset must be -1 or +1."""
    if offset not in (-1, 1):
        raise ValueError("Смещение операции должно быть -1 или +1.")
    reordered = list(operations)
    index = next(
        (i for i, item in enumerate(reordered) if item.get("id") == operation_id),
        None,
    )
    if index is None:
        raise ValueError(f"Операция с ID {operation_id!r} не найдена.")
    target = index + offset
    if 0 <= target < len(reordered):
        reordered[index], reordered[target] = reordered[target], reordered[index]
    return reordered


def normalize_operation_records(operations: Any) -> list[dict[str, Any]]:
    """Validate current records and migrate legacy flat schema-v1 operations."""
    if not isinstance(operations, list):
        raise ValueError("Раздел operations должен быть списком.")
    normalized = []
    seen_ids = set()
    for index, item in enumerate(operations, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Операция №{index} должна быть объектом.")
        operation_type = item.get("operation_type")
        if operation_type is not None and not isinstance(operation_type, str):
            raise ValueError(f"Некорректный тип CAM-операции в операции №{index}.")
        if operation_type not in STRATEGY_IDS:
            strategy = item.get("strategy")
            if strategy is not None and not isinstance(strategy, str):
                raise ValueError(f"Некорректная стратегия в операции №{index}.")
            operation_type = STRATEGY_TYPES.get(
                strategy, LEGACY_STRATEGY_TYPES.get(strategy)
            )
        if operation_type not in STRATEGY_IDS:
            raise ValueError(f"Неизвестная стратегия в операции №{index}.")
        if "parameters" in item:
            parameters = item["parameters"]
            if not isinstance(parameters, dict):
                raise ValueError(f"Параметры операции №{index} должны быть объектом.")
        else:
            metadata = {
                "id", "name", "operation_type", "strategy", "tool_id",
                "parameters",
            }
            parameters = {key: value for key, value in item.items() if key not in metadata}
        if "id" in item:
            operation_id = item["id"]
            if not isinstance(operation_id, str) or not operation_id.strip():
                raise ValueError(f"Некорректный ID операции №{index}.")
        else:
            operation_id = f"legacy-{index:04d}"
        if operation_id in seen_ids:
            raise ValueError(f"Повторяется ID операции: {operation_id}.")
        seen_ids.add(operation_id)
        tool_id = item.get("tool_id", "em10")
        if operation_type in {"turning_od", "turning_facing", "turning_id"} and (
            tool_id == TURNING_PREVIEW_TOOL_ID
            or parameters.get("turning_tool_id") == TURNING_PREVIEW_TOOL_ID
        ):
            tool_id = (
                "turn_ccmt_boring_right"
                if operation_type == "turning_id"
                else DEFAULT_TURNING_TOOL_ID
            )
            parameters = dict(parameters)
            parameters["turning_tool_id"] = tool_id
        normalized.append(
            make_operation_record(
                operation_type=operation_type,
                parameters=parameters,
                tool_id=tool_id,
                name=item.get("name") or f"{index:02d} — {operation_type}",
                operation_id=operation_id,
            )
        )
    return normalized
