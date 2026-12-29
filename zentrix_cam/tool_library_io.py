"""Portable import/export for user-defined ZENTRIX CAM milling and turning tools.

A .ztlib file contains user-created tool definitions only. Built-in tool records
are owned by the application and are never exported or overwritten.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Iterable

from zentrix_cam.cam_library import (
    TOOL_LIBRARY,
    ToolDefinition,
    normalize_custom_tools,
    tool_to_record,
    validate_custom_tool_name,
)
from zentrix_cam.turning_tools import (
    TURNING_TOOL_LIBRARY,
    TurningToolDefinition,
    normalize_custom_turning_tools,
    turning_tool_to_record,
    validate_custom_turning_tool_name,
)

TOOL_LIBRARY_FORMAT = "zentrix-cam-tool-library"
TOOL_LIBRARY_SCHEMA_VERSION = 1
MAX_TOOL_LIBRARY_BYTES = 5 * 1024 * 1024
_ALLOWED_KEYS = {"format", "schema_version", "milling_tools", "turning_tools"}
_MILLING_RECORD_KEYS = {
    "tool_id", "name", "kind", "diameter_mm", "flute_count", "max_rpm",
    "max_feed_mm_min", "stickout_mm", "holder", "description", "center_cutting",
}
_TURNING_RECORD_KEYS = {
    "tool_id", "name", "insert_code", "insert_shape", "hand",
    "nose_radius_mm", "inscribed_circle_mm", "insert_thickness_mm",
    "clearance_angle_deg", "holder_width_mm", "holder_height_mm",
    "holder_length_mm", "orientation_code", "max_rpm", "max_feed_mm_min",
    "holder_model", "cutting_width_mm", "thread_pitch_mm",
}
_OPTIONAL_TURNING_RECORD_KEYS = {"holder_model", "cutting_width_mm", "thread_pitch_mm"}


def _validate_nested_record_keys(records: list, allowed: set[str], optional: set[str], label: str):
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"{label}, запись №{index}: ожидался JSON-объект.")
        unknown = set(record) - allowed
        if unknown:
            raise ValueError(
                f"{label}, запись №{index}: неизвестные поля: "
                + ", ".join(sorted(str(key) for key in unknown))
                + ". Версия библиотеки не допускает потерю этих данных."
            )
        required = allowed - optional
        missing_fields = required - set(record)
        if missing_fields:
            raise ValueError(
                f"{label}, запись №{index}: отсутствуют поля: "
                + ", ".join(sorted(missing_fields))
                + "."
            )


def _reject_json_constant(value: str):
    raise ValueError(f"Недопустимая числовая константа в библиотеке инструментов: {value}.")


def _records_from_tools(
    milling_tools: Iterable[ToolDefinition],
    turning_tools: Iterable[TurningToolDefinition],
) -> dict:
    milling_records = []
    for tool in milling_tools:
        if not isinstance(tool, ToolDefinition):
            raise ValueError("Раздел фрезерных инструментов содержит запись неверного типа.")
        milling_records.append(tool_to_record(tool))

    turning_records = []
    for tool in turning_tools:
        if not isinstance(tool, TurningToolDefinition):
            raise ValueError("Раздел токарных инструментов содержит запись неверного типа.")
        turning_records.append(turning_tool_to_record(tool))

    # Reuse the same schema validators as .zcam project loading. Normalization
    # also rejects duplicate or reserved built-in IDs.
    milling = normalize_custom_tools(milling_records)
    turning = normalize_custom_turning_tools(turning_records)

    accepted_milling = {}
    for tool in sorted(milling.values(), key=lambda item: item.tool_id):
        validate_custom_tool_name(
            tool,
            {**TOOL_LIBRARY, **accepted_milling},
            exclude_tool_id=tool.tool_id,
        )
        accepted_milling[tool.tool_id] = tool

    accepted_turning = {}
    for tool in sorted(turning.values(), key=lambda item: item.tool_id):
        validate_custom_turning_tool_name(
            tool,
            {**TURNING_TOOL_LIBRARY, **accepted_turning},
            exclude_tool_id=tool.tool_id,
        )
        accepted_turning[tool.tool_id] = tool

    return {
        "format": TOOL_LIBRARY_FORMAT,
        "schema_version": TOOL_LIBRARY_SCHEMA_VERSION,
        "milling_tools": [
            tool_to_record(tool) for tool in accepted_milling.values()
        ],
        "turning_tools": [
            turning_tool_to_record(tool) for tool in accepted_turning.values()
        ],
    }


def create_tool_library_document(
    milling_tools: Iterable[ToolDefinition] = (),
    turning_tools: Iterable[TurningToolDefinition] = (),
) -> dict:
    """Build a validated, deterministic document from custom tool records."""
    return _records_from_tools(milling_tools, turning_tools)


def validate_tool_library_document(
    document: object,
    *,
    existing_milling_tools: dict[str, ToolDefinition] | None = None,
    existing_turning_tools: dict[str, TurningToolDefinition] | None = None,
) -> tuple[dict[str, ToolDefinition], dict[str, TurningToolDefinition]]:
    """Validate an incoming library and return additions without mutating state."""
    if not isinstance(document, dict):
        raise ValueError("Файл библиотеки инструментов должен содержать JSON-объект.")
    unknown = set(document) - _ALLOWED_KEYS
    missing = _ALLOWED_KEYS - set(document)
    if unknown:
        raise ValueError(
            "В библиотеке инструментов обнаружены неизвестные разделы: "
            + ", ".join(sorted(str(key) for key in unknown))
            + "."
        )
    if missing:
        raise ValueError(
            "В библиотеке инструментов отсутствуют разделы: "
            + ", ".join(sorted(missing))
            + "."
        )
    if document.get("format") != TOOL_LIBRARY_FORMAT:
        raise ValueError("Формат файла не является библиотекой ZENTRIX CAM (.ztlib).")
    version = document.get("schema_version")
    if (
        isinstance(version, bool)
        or not isinstance(version, int)
        or version != TOOL_LIBRARY_SCHEMA_VERSION
    ):
        raise ValueError(
            f"Версия библиотеки инструментов {version!r} не поддерживается."
        )

    milling_records = document.get("milling_tools")
    turning_records = document.get("turning_tools")
    if not isinstance(milling_records, list) or not isinstance(turning_records, list):
        raise ValueError("Разделы milling_tools и turning_tools должны быть списками.")
    if len(milling_records) + len(turning_records) > 500:
        raise ValueError("Библиотека содержит больше 500 записей; импорт отклонён.")
    _validate_nested_record_keys(
        milling_records, _MILLING_RECORD_KEYS, set(), "Фрезерный инструмент"
    )
    _validate_nested_record_keys(
        turning_records,
        _TURNING_RECORD_KEYS,
        _OPTIONAL_TURNING_RECORD_KEYS,
        "Токарный инструмент",
    )

    milling_additions = normalize_custom_tools(milling_records)
    turning_additions = normalize_custom_turning_tools(turning_records)
    existing_milling = dict(existing_milling_tools or TOOL_LIBRARY)
    existing_turning = dict(existing_turning_tools or TURNING_TOOL_LIBRARY)

    milling_id_conflicts = set(milling_additions) & set(existing_milling)
    if milling_id_conflicts:
        raise ValueError(
            "ID фрезерных инструментов уже существуют в проекте: "
            + ", ".join(sorted(milling_id_conflicts))
            + ". Ничего не импортировано."
        )
    turning_id_conflicts = set(turning_additions) & set(existing_turning)
    if turning_id_conflicts:
        raise ValueError(
            "ID токарных инструментов уже существуют в проекте: "
            + ", ".join(sorted(turning_id_conflicts))
            + ". Ничего не импортировано."
        )

    accepted_milling = {}
    for tool in sorted(milling_additions.values(), key=lambda item: item.tool_id):
        validate_custom_tool_name(
            tool,
            {**existing_milling, **accepted_milling},
            exclude_tool_id=tool.tool_id,
        )
        accepted_milling[tool.tool_id] = tool

    accepted_turning = {}
    for tool in sorted(turning_additions.values(), key=lambda item: item.tool_id):
        validate_custom_turning_tool_name(
            tool,
            {**existing_turning, **accepted_turning},
            exclude_tool_id=tool.tool_id,
        )
        accepted_turning[tool.tool_id] = tool

    return accepted_milling, accepted_turning


def write_tool_library(
    path: str | os.PathLike,
    milling_tools: Iterable[ToolDefinition] = (),
    turning_tools: Iterable[TurningToolDefinition] = (),
) -> Path:
    """Write a .ztlib document atomically beside its destination."""
    destination = Path(path)
    document = _records_from_tools(milling_tools, turning_tools)
    try:
        payload = json.dumps(
            document,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        ) + "\n"
        encoded = payload.encode("utf-8")
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Не удалось сериализовать библиотеку инструментов: {exc}") from exc
    if len(encoded) > MAX_TOOL_LIBRARY_BYTES:
        raise ValueError("Размер библиотеки инструментов превышает допустимый предел 5 МБ.")
    parent = destination.parent
    if not parent.is_dir():
        raise ValueError(f"Папка для библиотеки инструментов не найдена: {parent}.")
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=f".{destination.name}.",
            suffix=".tmp",
            dir=parent,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            handle.write(encoded)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, destination)
        temporary_path = None
    except OSError as exc:
        raise ValueError(f"Не удалось записать библиотеку инструментов: {exc}") from exc
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
    return destination


def read_tool_library(
    path: str | os.PathLike,
    *,
    existing_milling_tools: dict[str, ToolDefinition] | None = None,
    existing_turning_tools: dict[str, TurningToolDefinition] | None = None,
) -> tuple[dict[str, ToolDefinition], dict[str, TurningToolDefinition]]:
    """Read and fully validate a .ztlib file before returning any additions."""
    source = Path(path)
    try:
        size = source.stat().st_size
        if size <= 0 or size > MAX_TOOL_LIBRARY_BYTES:
            raise ValueError("Размер файла библиотеки инструментов должен быть от 1 байта до 5 МБ.")
        raw = source.read_text(encoding="utf-8")
        if len(raw.encode("utf-8")) > MAX_TOOL_LIBRARY_BYTES:
            raise ValueError("Размер библиотеки инструментов превышает допустимый предел 5 МБ.")
    except UnicodeDecodeError as exc:
        raise ValueError("Файл библиотеки инструментов должен быть в кодировке UTF-8.") from exc
    except OSError as exc:
        raise ValueError(f"Не удалось прочитать библиотеку инструментов: {exc}") from exc

    try:
        document = json.loads(raw, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"Файл библиотеки инструментов повреждён: {exc}") from exc
    return validate_tool_library_document(
        document,
        existing_milling_tools=existing_milling_tools,
        existing_turning_tools=existing_turning_tools,
    )
