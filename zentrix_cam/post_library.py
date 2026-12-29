from __future__ import annotations

import ast
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path


MAX_CPS_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class PostProcessorInfo:
    """Safely extracted metadata from a local Autodesk-style .cps file.

    This module deliberately does not execute JavaScript from a post file.
    """
    path: str
    name: str
    vendor: str
    description: str
    extension: str
    minimum_revision: int | None
    certification_level: int | None
    capabilities: str
    sha256: str
    copyright_notice: str


@dataclass(frozen=True)
class PostEngineCompatibility:
    """Compatibility between a selected CPS requirement and reported engine revision."""

    required_revision: int | None
    observed_revision: int | None
    status: str

    @property
    def compatible(self) -> bool:
        return self.status == "compatible"


def evaluate_post_engine_compatibility(
    profile_minimum_revision: int | None,
    cps_minimum_revision: int | None,
    observed_engine_revision: int | None,
) -> PostEngineCompatibility:
    """Compare reported engine revision with all known minimum requirements.

    The profile catalog and the CPS file can each declare a minimum engine
    revision. The strictest known requirement is used. A missing engine
    revision is unknown, not compatible.
    """
    revisions = (
        (profile_minimum_revision, "Profile minimum engine revision"),
        (cps_minimum_revision, "CPS minimumRevision"),
        (observed_engine_revision, "Observed Autodesk Post Engine revision"),
    )
    normalized: list[int | None] = []
    for value, label in revisions:
        if value is None:
            normalized.append(None)
            continue
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{label} must be a positive integer or unknown.")
        normalized.append(value)

    profile_required, cps_required, observed = normalized
    requirements = [
        value for value in (profile_required, cps_required) if value is not None
    ]
    if not requirements:
        return PostEngineCompatibility(
            required_revision=None,
            observed_revision=observed,
            status="unknown_requirement",
        )

    required = max(requirements)
    if observed is None:
        status = "unknown_engine_revision"
    elif observed < required:
        status = "outdated"
    else:
        status = "compatible"
    return PostEngineCompatibility(
        required_revision=required,
        observed_revision=observed,
        status=status,
    )


def _read_quoted_assignment(source: str, name: str) -> str | None:
    pattern = (
        rf"(?m)^\s*{re.escape(name)}\s*=\s*"
        r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')\s*;"""
    )
    match = re.search(pattern, source)
    if not match:
        return None
    try:
        value = ast.literal_eval(match.group(1))
    except (SyntaxError, ValueError):
        return None
    return value if isinstance(value, str) else None


def _read_integer_assignment(source: str, name: str) -> int | None:
    match = re.search(
        rf"(?m)^\s*{re.escape(name)}\s*=\s*(\d+)\s*;",
        source,
    )
    return int(match.group(1)) if match else None


def _read_expression_assignment(source: str, name: str) -> str:
    match = re.search(
        rf"(?m)^\s*{re.escape(name)}\s*=\s*([^;\r\n]+)\s*;",
        source,
    )
    return match.group(1).strip() if match else ""


def inspect_cps_file(filename: str | Path) -> PostProcessorInfo:
    """Read basic .cps metadata without evaluating any script code."""
    path = Path(filename).expanduser().resolve()

    if path.suffix.lower() != ".cps":
        raise ValueError("Файл постпроцессора должен иметь расширение .cps.")
    if not path.is_file():
        raise FileNotFoundError(f"Файл постпроцессора не найден: {path}")

    size = path.stat().st_size
    if size <= 0:
        raise ValueError("Файл постпроцессора пуст.")
    if size > MAX_CPS_BYTES:
        raise ValueError("Файл постпроцессора превышает допустимый размер 8 МБ.")

    raw = path.read_bytes()
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        source = raw.decode("cp1252", errors="replace")

    description = _read_quoted_assignment(source, "description") or path.stem
    vendor = _read_quoted_assignment(source, "vendor") or "Не указан"
    extension = _read_quoted_assignment(source, "extension") or "nc"
    long_description = (
        _read_quoted_assignment(source, "longDescription") or description
    )
    legal = _read_quoted_assignment(source, "legal") or ""

    copyright_match = re.search(
        r"(?im)^\s*(?:Copyright|СПРАВКА ПО АВТОРСКИМ ПРАВАМ)[^\r\n]*",
        source,
    )
    copyright_notice = (
        copyright_match.group(0).strip()
        if copyright_match
        else legal
    )

    return PostProcessorInfo(
        path=str(path),
        name=description.strip(),
        vendor=vendor.strip(),
        description=long_description.strip(),
        extension=extension.strip().lstrip("."),
        minimum_revision=_read_integer_assignment(source, "minimumRevision"),
        certification_level=_read_integer_assignment(source, "certificationLevel"),
        capabilities=_read_expression_assignment(source, "capabilities"),
        sha256=hashlib.sha256(raw).hexdigest(),
        copyright_notice=copyright_notice,
    )


def scan_cps_directory(directory: str | Path) -> list[PostProcessorInfo]:
    """Discover local .cps files; invalid files are skipped, never executed."""
    root = Path(directory).expanduser().resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Каталог постпроцессоров не найден: {root}")

    results = []
    for path in sorted(root.rglob("*.cps"), key=lambda item: str(item).casefold()):
        try:
            results.append(inspect_cps_file(path))
        except (OSError, ValueError):
            continue
    return results
