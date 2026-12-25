import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any


PROJECT_SCHEMA_VERSION = 1


def _rewrite_project_path(
    value: Any,
    project_dir: Path,
    *,
    for_save: bool,
    assets_dir: Path | None = None,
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
                assets_dir.mkdir(parents=True, exist_ok=True)
                destination = assets_dir / asset_name
                if not destination.is_file():
                    temporary_path = None
                    try:
                        with tempfile.NamedTemporaryFile(
                            dir=assets_dir, prefix=f".{asset_name}.", suffix=".tmp",
                            delete=False,
                        ) as temporary:
                            temporary_path = Path(temporary.name)
                        shutil.copy2(resolved, temporary_path)
                        temporary_path.replace(destination)
                    finally:
                        if temporary_path is not None and temporary_path.exists():
                            temporary_path.unlink()
                return (Path(assets_dir.name) / asset_name).as_posix()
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
) -> dict[str, Any]:
    """Copy the project tree and rewrite supported file references."""
    result = dict(payload)

    part = result.get("part")
    if isinstance(part, dict) and "path" in part:
        result["part"] = dict(part)
        result["part"]["path"] = _rewrite_project_path(
            part["path"], project_dir, for_save=for_save, assets_dir=assets_dir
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
                    item["path"], project_dir, for_save=for_save, assets_dir=assets_dir
                )
            rewritten.append(item)
        result["mesh_obstacles"] = rewritten

    postprocessor = result.get("postprocessor")
    if isinstance(postprocessor, dict) and "path" in postprocessor:
        result["postprocessor"] = dict(postprocessor)
        result["postprocessor"]["path"] = _rewrite_project_path(
            postprocessor["path"], project_dir, for_save=for_save, assets_dir=assets_dir
        )

    return result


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

    operations = data.get("operations")
    if not isinstance(operations, list):
        raise ValueError("Раздел operations должен быть списком.")
    for index, operation in enumerate(operations, start=1):
        if not isinstance(operation, dict):
            raise ValueError(f"Операция №{index} должна быть JSON-объектом.")

    for section in ("fixtures", "mesh_obstacles"):
        if section in data:
            items = data[section]
            if not isinstance(items, list):
                raise ValueError(f"Раздел {section} должен быть списком.")
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    raise ValueError(f"Элемент №{index} раздела {section} должен быть объектом.")

    if "nc_settings" in data and not isinstance(data["nc_settings"], dict):
        raise ValueError("Раздел nc_settings должен быть JSON-объектом.")
    if data.get("postprocessor") is not None and not isinstance(data["postprocessor"], dict):
        raise ValueError("Раздел postprocessor должен быть объектом или null.")

    return data


def _reject_json_constant(value: str):
    raise ValueError(f"Недопустимое числовое значение в JSON: {value}")


def save_cam_project(filename: str | Path, project_data: dict[str, Any]) -> Path:
    """Write a versioned CAM project atomically with portable relative paths."""
    target = Path(filename).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = dict(project_data)
    payload["schema_version"] = PROJECT_SCHEMA_VERSION
    required = ("part", "machine", "stock", "tool", "operations")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"В CAM-проекте отсутствуют разделы: {', '.join(missing)}")
    _validate_project_data(payload)
    assets_dir = target.parent / f"{target.stem}_assets"
    payload = _rewrite_known_paths(
        payload, target.parent, for_save=True, assets_dir=assets_dir
    )

    serialized = json.dumps(
        payload, ensure_ascii=False, indent=2, allow_nan=False
    )
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(serialized)
            temporary.flush()
            os.fsync(temporary.fileno())
        temporary_path.replace(target)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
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
