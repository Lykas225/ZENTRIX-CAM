import json
from pathlib import Path
from typing import Any


PROJECT_SCHEMA_VERSION = 1


def save_cam_project(filename: str | Path, project_data: dict[str, Any]) -> Path:
    """Write a versioned CAM project JSON file atomically."""
    target = Path(filename).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    payload = dict(project_data)
    payload["schema_version"] = PROJECT_SCHEMA_VERSION

    required = ("part", "machine", "stock", "tool", "operations")
    missing = [key for key in required if key not in payload]
    if missing:
        raise ValueError(f"В CAM-проекте отсутствуют разделы: {', '.join(missing)}")

    temporary = target.with_suffix(target.suffix + ".tmp")
    try:
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        temporary.replace(target)
    finally:
        if temporary.exists():
            temporary.unlink()
    return target


def load_cam_project(filename: str | Path) -> dict[str, Any]:
    """Read and validate a ZENTRIX CAM project JSON file."""
    source = Path(filename).expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"CAM-проект не найден: {source}")

    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Файл CAM-проекта повреждён: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError("Корень CAM-проекта должен быть JSON-объектом.")

    version = data.get("schema_version")
    if version != PROJECT_SCHEMA_VERSION:
        raise ValueError(
            f"Версия CAM-проекта {version!r} не поддерживается. "
            f"Текущая версия: {PROJECT_SCHEMA_VERSION}."
        )

    for section in ("part", "machine", "stock", "tool", "operations"):
        if section not in data:
            raise ValueError(f"В CAM-проекте отсутствует раздел '{section}'.")
    if not isinstance(data["operations"], list):
        raise ValueError("Раздел operations должен быть списком.")
    return data
