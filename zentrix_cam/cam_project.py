import hashlib
import json
import math
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any


PROJECT_SCHEMA_VERSION = 2


def _rewrite_project_path(
    value: Any,
    project_dir: Path,
    *,
    for_save: bool,
    assets_dir: Path | None = None,
    asset_reference_dir: Path | None = None,
) -> Any:
    """Store local paths relatively and copy external dependencies into project assets."""
    if not isinstance(value, str) or not value.strip():
        return value

    candidate = Path(value).expanduser()
    if for_save:
        resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
        try:
            return resolved.relative_to(project_dir.resolve()).as_posix()
        except ValueError:
            # Copy external files next to the project so the whole folder can move.
            if assets_dir is not None and resolved.is_file():
                digest = hashlib.sha256()
                with resolved.open("rb") as source:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        digest.update(chunk)
                safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", resolved.stem).strip("._")
                safe_stem = safe_stem or "dependency"
                asset_name = f"{safe_stem}-{digest.hexdigest()[:12]}{resolved.suffix}"
                reference_dir = asset_reference_dir or assets_dir
                reference_path = reference_dir / asset_name
                staged_path = assets_dir / asset_name
                if not reference_path.is_file() and not staged_path.is_file():
                    assets_dir.mkdir(parents=True, exist_ok=True)
                    temporary_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            dir=assets_dir, prefix=f".{asset_name}.", suffix=".tmp",
                            delete=False,
                        ) as temporary:
                            temporary_path = Path(temporary.name)
                        shutil.copy2(resolved, temporary_path)
                        temporary_path.replace(staged_path)
                    finally:
                        if temporary_path is not None and temporary_path.exists():
                            temporary_path.unlink()
                return (Path(reference_dir.name) / asset_name).as_posix()
            # Preserve a missing external path so the application can report it.
            return str(resolved)

    if candidate.is_absolute():
        return str(candidate.resolve())
    return str((project_dir / candidate).resolve())


def _rewrite_known_paths(
    payload: dict[str, Any],
    project_dir: Path,
    *,
    for_save: bool,
    assets_dir: Path | None = None,
    asset_reference_dir: Path | None = None,
) -> dict[str, Any]:
    """Copy the project tree and rewrite supported file references."""
    result = dict(payload)

    part = result.get("part")
    if isinstance(part, dict) and "path" in part:
        result["part"] = dict(part)
        result["part"]["path"] = _rewrite_project_path(
            part["path"], project_dir, for_save=for_save, assets_dir=assets_dir,
            asset_reference_dir=asset_reference_dir
        )

    obstacles = result.get("mesh_obstacles")
    if isinstance(obstacles, list):
        rewritten = []
        for obstacle in obstacles:
            if not isinstance(obstacle, dict):
                rewritten.append(obstacle)
                continue
            item = dict(obstacle)
            if "path" in item:
                item["path"] = _rewrite_project_path(
                    item["path"], project_dir, for_save=for_save, assets_dir=assets_dir,
            asset_reference_dir=asset_reference_dir
                )
            rewritten.append(item)
        result["mesh_obstacles"] = rewritten

    postprocessor = result.get("postprocessor")
    if isinstance(postprocessor, dict) and "path" in postprocessor:
        result["postprocessor"] = dict(postprocessor)
        result["postprocessor"]["path"] = _rewrite_project_path(
            postprocessor["path"], project_dir, for_save=for_save, assets_dir=assets_dir,
            asset_reference_dir=asset_reference_dir
        )

    return result


def _finite_project_number(value: Any, label: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} должно быть числом.")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label} должно быть конечным числом.") from None
    if not math.isfinite(number) or (number < 0 if allow_zero else number <= 0):
        qualifier = "неотрицательным" if allow_zero else "положительным"
        raise ValueError(f"{label} должно быть конечным {qualifier} числом.")
    return number


def migrate_project_data(data: Any) -> dict[str, Any]:
    """Return a migrated copy of a supported .zcam document without mutating input."""
    if not isinstance(data, dict):
        raise ValueError("Корень CAM-проекта должен быть JSON-объектом.")
    version = data.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int):
        raise ValueError(f"Версия CAM-проекта {version!r} не поддерживается.")
    if version == 1:
        migrated = dict(data)
        migrated["schema_version"] = 2
        # The v1 format had no machine-kinematics section. Never infer one.
        migrated["machine_configuration"] = None
        return migrated
    if version == 2:
        migrated = dict(data)
        migrated.setdefault("machine_configuration", None)
        return migrated
    raise ValueError(
        f"Версия CAM-проекта {version!r} не поддерживается. "
        f"Поддерживаются версии 1 и {PROJECT_SCHEMA_VERSION}."
    )


def _validate_project_data(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("Корень CAM-проекта должен быть JSON-объектом.")

    version = data.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version != PROJECT_SCHEMA_VERSION:
        raise ValueError(
            f"Версия CAM-проекта {version!r} не поддерживается. "
            f"Текущая версия: {PROJECT_SCHEMA_VERSION}."
        )

    for section in ("part", "machine", "stock", "tool"):
        if not isinstance(data.get(section), dict):
            raise ValueError(f"Раздел '{section}' должен быть JSON-объектом.")

    part_path = data["part"].get("path", "")
    if not isinstance(part_path, str):
        raise ValueError("Путь к CAD-модели должен быть строкой.")

    _finite_project_number(
        data["stock"].get("allowance_mm", 2.0),
        "Припуск заготовки",
        allow_zero=True,
    )
    tool = data["tool"]
    if "spindle_rpm" in tool:
        rpm = tool["spindle_rpm"]
        if isinstance(rpm, bool) or not isinstance(rpm, int) or rpm < 1:
            raise ValueError("Обороты шпинделя в проекте должны быть положительным целым числом.")
    if "feed_rate_mm_min" in tool:
        _finite_project_number(tool["feed_rate_mm_min"], "Подача инструмента")

    operations = data.get("operations")
    if not isinstance(operations, list):
        raise ValueError("Раздел operations должен быть списком.")
    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            raise ValueError(f"Операция №{index} должна быть JSON-объектом.")

    # Validate all values that the GUI would otherwise parse after it has
    # already cleared the currently loaded project.
    from zentrix_cam.cam_operations import (
        TURNING_OPERATION_TYPES,
        normalize_operation_records,
    )
    from zentrix_cam.cam_library import (
        MATERIAL_LIBRARY,
        TOOL_LIBRARY,
        normalize_custom_tools,
    )
    from zentrix_cam.turning_tools import (
        TURNING_TOOL_LIBRARY,
        normalize_custom_turning_tools,
    )
    from zentrix_cam.post_profiles import find_post_profile
    from zentrix_cam.collision_validation import FixtureBox

    source_units = data["part"].get("source_units", "mm")
    if not isinstance(source_units, str) or source_units not in {"mm", "inch"}:
        raise ValueError(f"Единицы CAD-модели не поддерживаются: {source_units!r}.")

    machine_type = data["machine"].get("type", "mill")
    if not isinstance(machine_type, str) or machine_type not in {"mill", "lathe", "mill_turn"}:
        raise ValueError(f"Тип станка не поддерживается: {machine_type!r}.")
    machine_configuration = data.get("machine_configuration")
    if machine_configuration is not None:
        if machine_type != "mill_turn":
            raise ValueError(
                "Конфигурация Doosan Mill/Turn может быть сохранена только для режима mill_turn."
            )
        from zentrix_cam.machine_configuration import MachineConfiguration
        MachineConfiguration.from_record(machine_configuration).validate()
    post_profile_id = data["machine"].get("post_profile_id")
    if post_profile_id is not None:
        profile = find_post_profile(post_profile_id)
        if profile is None:
            raise ValueError(f"Профиль станка не найден: {post_profile_id!r}.")
        if profile.machine_type != machine_type:
            raise ValueError(
                f"Профиль {post_profile_id!r} не совместим с типом станка {machine_type!r}."
            )

    stock = data["stock"]
    stock_kind = stock.get("kind", "block")
    if not isinstance(stock_kind, str) or stock_kind not in {"block", "cylinder"}:
        raise ValueError(f"Тип заготовки не поддерживается: {stock_kind!r}.")
    material_id = stock.get("material_id", "steel")
    if not isinstance(material_id, str) or material_id not in MATERIAL_LIBRARY:
        raise ValueError(f"Материал заготовки не найден: {material_id!r}.")
    wcs_mode = stock.get("wcs_mode", "bottom_center")
    if not isinstance(wcs_mode, str) or wcs_mode not in {"bottom_center", "top_center", "stock_center", "lower_corner"}:
        raise ValueError(f"Положение G54 не поддерживается: {wcs_mode!r}.")
    if "calculated" in stock and not isinstance(stock["calculated"], bool):
        raise ValueError("Признак рассчитанной заготовки должен быть логическим.")

    custom_tools = normalize_custom_tools(data.get("custom_tools", []))
    custom_turning_tools = normalize_custom_turning_tools(data.get("turning_tools", []))
    valid_milling_tools = set(TOOL_LIBRARY) | set(custom_tools)
    valid_turning_tools = set(TURNING_TOOL_LIBRARY) | set(custom_turning_tools)

    selected_tool_id = data["tool"].get("tool_id", "em10")
    if not isinstance(selected_tool_id, str) or selected_tool_id not in valid_milling_tools:
        raise ValueError(f"Инструмент фрезерной библиотеки не найден: {selected_tool_id!r}.")
    selected_turning_tool_id = data.get("turning_tool_id", "turn_cnmg_right")
    if selected_turning_tool_id is not None and (
        not isinstance(selected_turning_tool_id, str)
        or selected_turning_tool_id not in valid_turning_tools
    ):
        raise ValueError(
            f"Токарный инструмент не найден: {selected_turning_tool_id!r}."
        )

    expected_stock_kind = {"mill": "block", "lathe": "cylinder"}.get(machine_type)
    if expected_stock_kind is not None and stock_kind != expected_stock_kind:
        raise ValueError(
            f"Для станка {machine_type!r} требуется заготовка типа {expected_stock_kind!r}."
        )

    turning_types = set(TURNING_OPERATION_TYPES)

    def validate_mode_operations(records, selected_mode, section_name):
        normalized = normalize_operation_records(records)
        if selected_mode == "mill_turn" and normalized:
            raise ValueError(
                "Операции для Mill/Turn пока не поддерживаются; используйте отдельный проект Mill или Lathe."
            )
        for index, operation in enumerate(normalized, start=1):
            operation_type = operation["operation_type"]
            if operation_type in turning_types and selected_mode != "lathe":
                raise ValueError(
                    f"{section_name}, операция №{index}: токарная стратегия "
                    f"несовместима с типом станка {selected_mode!r}."
                )
            if operation_type not in turning_types and selected_mode != "mill":
                raise ValueError(
                    f"{section_name}, операция №{index}: фрезерная стратегия "
                    f"несовместима с типом станка {selected_mode!r}."
                )
            available = (
                valid_turning_tools
                if operation_type in turning_types
                else valid_milling_tools
            )
            if operation["tool_id"] not in available:
                raise ValueError(
                    f"{section_name}, операция №{index}: инструмент "
                    f"{operation['tool_id']!r} не найден."
                )
            if operation_type in turning_types:
                parameter_tool_id = operation["parameters"].get("turning_tool_id")
                if parameter_tool_id is not None and (
                    not isinstance(parameter_tool_id, str)
                    or parameter_tool_id not in valid_turning_tools
                ):
                    raise ValueError(
                        f"{section_name}, операция №{index}: токарный инструмент "
                        f"{parameter_tool_id!r} не найден."
                    )
        return normalized

    validate_mode_operations(operations, machine_type, "operations")

    operation_histories = data.get("operation_histories")
    if operation_histories is not None:
        if not isinstance(operation_histories, dict):
            raise ValueError("Раздел operation_histories должен быть объектом.")
        unsupported_modes = set(operation_histories) - {"mill", "lathe"}
        if unsupported_modes:
            raise ValueError(
                "В operation_histories доступны только режимы mill и lathe."
            )
        for history_mode, history_records in operation_histories.items():
            if not isinstance(history_records, list):
                raise ValueError(
                    f"История режима {history_mode!r} должна быть списком."
                )
            validate_mode_operations(
                history_records, history_mode, f"operation_histories[{history_mode!r}]"
            )

    for section in ("fixtures", "mesh_obstacles"):
        if section in data:
            items = data[section]
            if not isinstance(items, list):
                raise ValueError(f"Раздел {section} должен быть списком.")
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    raise ValueError(f"Элемент №{index} раздела {section} должен быть объектом.")

    fixture_ids = set()
    for index, item in enumerate(data.get("fixtures", []), start=1):
        fixture_id = item.get("fixture_id")
        if not isinstance(fixture_id, str) or not fixture_id.strip():
            raise ValueError(f"Зажим №{index}: отсутствует корректный ID.")
        if fixture_id in fixture_ids:
            raise ValueError(f"Повторяется ID зажима: {fixture_id}.")
        fixture_ids.add(fixture_id)
        if not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ValueError(f"Зажим №{index}: отсутствует название.")
        bounds = item.get("bounds")
        if not isinstance(bounds, (list, tuple)):
            raise ValueError(f"Зажим №{index}: границы должны быть списком из шести чисел.")
        try:
            FixtureBox(item["fixture_id"], item["name"], tuple(bounds)).validate()
        except (AttributeError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Некорректная геометрия зажима №{index}: {exc}") from exc

    obstacle_ids = set()
    for index, item in enumerate(data.get("mesh_obstacles", []), start=1):
        for field in ("obstacle_id", "name", "path"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"3D-препятствие №{index}: поле {field} должно быть заполнено.")
        obstacle_id = item["obstacle_id"]
        if obstacle_id in obstacle_ids:
            raise ValueError(f"Повторяется ID 3D-препятствия: {obstacle_id}.")
        obstacle_ids.add(obstacle_id)
        _finite_project_number(
            item.get("scale_to_mm", 1.0),
            f"Масштаб 3D-препятствия №{index}",
        )

    if "nc_settings" in data:
        settings = data["nc_settings"]
        if not isinstance(settings, dict):
            raise ValueError("Раздел nc_settings должен быть объектом.")
        nc_limits = {
            "program_number": 9999,
            "tool_number": 999,
            "length_offset_number": 999,
            "turning_offset_number": 99,
        }
        for field, maximum in nc_limits.items():
            if field in settings:
                value = settings[field]
                if (
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    or not 1 <= value <= maximum
                ):
                    raise ValueError(
                        f"Параметр NC {field} должен быть целым числом от 1 до {maximum}."
                    )

    if data.get("postprocessor") is not None:
        postprocessor = data["postprocessor"]
        if not isinstance(postprocessor, dict):
            raise ValueError("Раздел postprocessor должен быть объектом или null.")
        if "path" in postprocessor and not isinstance(postprocessor["path"], str):
            raise ValueError("Путь к постпроцессору должен быть строкой.")

    return data

def _reject_json_constant(value: str):
    raise ValueError(f"Недопустимое числовое значение в JSON: {value}")


def save_cam_project(filename: str | Path, project_data: dict[str, Any]) -> Path:
    """Write a versioned CAM project atomically with staged portable dependencies."""
    target = Path(filename).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = dict(project_data)
    payload["schema_version"] = PROJECT_SCHEMA_VERSION
    payload.setdefault("machine_configuration", None)
    required = ("part", "machine", "stock", "tool", "operations")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"В CAM-проекте отсутствуют разделы: {', '.join(missing)}")
    _validate_project_data(payload)

    # Check the complete payload before copying any external CAD or CAM files.
    try:
        json.dumps(payload, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Данные CAM-проекта не могут быть сохранены в JSON: {exc}") from exc

    assets_dir = target.parent / f"{target.stem}_assets"
    temporary_project_path = None
    try:
        with tempfile.TemporaryDirectory(
            prefix=f".{assets_dir.name}.", dir=target.parent
        ) as staging_root:
            staged_assets_dir = Path(staging_root) / assets_dir.name
            payload = _rewrite_known_paths(
                payload,
                target.parent,
                for_save=True,
                assets_dir=staged_assets_dir,
                asset_reference_dir=assets_dir,
            )
            serialized = json.dumps(
                payload, ensure_ascii=False, indent=2, allow_nan=False
            )

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=target.parent,
                prefix=f".{target.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_project_path = Path(temporary.name)
                temporary.write(serialized)
                temporary.flush()
                os.fsync(temporary.fileno())

            # Publish copied dependencies only after every copy and JSON write
            # has succeeded. A failed copy therefore leaves no partial assets.
            if staged_assets_dir.is_dir():
                if not assets_dir.exists():
                    staged_assets_dir.replace(assets_dir)
                else:
                    for staged_asset in staged_assets_dir.iterdir():
                        final_asset = assets_dir / staged_asset.name
                        if not final_asset.exists():
                            staged_asset.replace(final_asset)
                    staged_assets_dir.rmdir()

            temporary_project_path.replace(target)
            temporary_project_path = None
    finally:
        if temporary_project_path is not None and temporary_project_path.exists():
            temporary_project_path.unlink()

    return target


def load_cam_project(filename: str | Path) -> dict[str, Any]:
    """Read, validate, and resolve a ZENTRIX CAM project file."""
    source = Path(filename).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"CAM-проект не найден: {source}")

    try:
        data = json.loads(
            source.read_text(encoding="utf-8"),
            parse_constant=_reject_json_constant,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"Файл CAM-проекта повреждён: {exc}") from exc
    except ValueError as exc:
        raise ValueError(f"Файл CAM-проекта содержит некорректные данные: {exc}") from exc

    data = migrate_project_data(data)
    _validate_project_data(data)
    return _rewrite_known_paths(data, source.parent, for_save=False)



def find_missing_project_files(project_data: dict[str, Any]) -> list[dict[str, str]]:
    """Return missing CAD, obstacle, and postprocessor dependencies."""
    missing: list[dict[str, str]] = []

    part = project_data.get("part")
    if isinstance(part, dict) and part.get("path"):
        path = Path(part["path"]).expanduser()
        if not path.is_file():
            missing.append({"kind": "CAD-модель", "name": path.name, "path": str(path)})

    for obstacle in project_data.get("mesh_obstacles", []):
        if not isinstance(obstacle, dict) or not obstacle.get("path"):
            continue
        path = Path(obstacle["path"]).expanduser()
        if not path.is_file():
            missing.append({
                "kind": "3D-препятствие",
                "name": str(obstacle.get("name") or path.name),
                "path": str(path),
            })

    postprocessor = project_data.get("postprocessor")
    if isinstance(postprocessor, dict) and postprocessor.get("path"):
        path = Path(postprocessor["path"]).expanduser()
        if not path.is_file():
            missing.append({
                "kind": "постпроцессор",
                "name": str(postprocessor.get("name") or path.name),
                "path": str(path),
            })

    return missing
