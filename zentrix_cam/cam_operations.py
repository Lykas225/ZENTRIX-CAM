"""Serializable CAM operation records for multi-operation projects."""
from __future__ import annotations

import json
import uuid
from typing import Any


TURNING_PREVIEW_TOOL_ID = "turning_preview_insert"
DEFAULT_TURNING_TOOL_ID = "turn_cnmg_right"


STRATEGY_IDS = {
    "turning_od": "od_roughing",
    "turning_facing": "turning_facing",
    "turning_id": "id_boring",
    "facing": "face_raster",
    "pocket": "rectangular_pocket",
    "circular_pocket": "circular_pocket",
    "contour": "rectangular_contour",
    "slot": "linear_slot",
    "drilling": "drilling_pattern",
}
STRATEGY_TYPES = {value: key for key, value in STRATEGY_IDS.items()}
LEGACY_STRATEGY_TYPES = {"face": "facing"}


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
    if not isinstance(tool_id, str) or not tool_id.strip():
        raise ValueError("Для CAM-операции необходимо указать инструмент.")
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
        operation_id = item.get("id") or f"legacy-{index:04d}"
        if not isinstance(operation_id, str) or not operation_id:
            raise ValueError(f"Некорректный ID операции №{index}.")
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
