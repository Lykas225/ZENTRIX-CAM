"""Limited ISO APT adapter and safe Autodesk post-engine runner.

The adapter intentionally supports only connected 3-axis XYZ linear toolpaths.
It does not generate CNC binary intermediate data and does not execute CPS code
inside the application process.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from zentrix_cam.cam_library import MachinePreset, ToolDefinition
from zentrix_cam.post_library import inspect_cps_file
from zentrix_cam.toolpath_engine import ToolpathResult


_TOL = 1e-7
_SUPPORTED_TOOL_KINDS = frozenset({"end_mill", "face_mill", "drill"})
_MAX_APT_CHARS = 5_000_000
_MAX_TIMEOUT_SECONDS = 900
_EXTENSION_RE = re.compile(r"^[A-Za-z0-9]{1,8}$")
_PART_NAME_RE = re.compile(r"^[A-Za-z0-9 _.-]{1,60}$")


class AutodeskPostError(RuntimeError):
    """Raised when the external Autodesk post engine cannot produce an NC file."""


@dataclass(frozen=True)
class AutodeskPostRunResult:
    """Successful external post-engine output and diagnostics."""

    output_path: Path
    engine_exit_code: int
    command: tuple[str, ...]
    stdout: str
    stderr: str
    log_text: str


def _finite_number(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label}: требуется числовое значение.")
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        raise ValueError(f"{label}: требуется конечное число.") from None
    if not math.isfinite(number):
        raise ValueError(f"{label}: требуется конечное число.")
    return number


def _finite_point(point, label: str) -> tuple[float, float, float]:
    try:
        if len(point) != 3:
            raise ValueError(f"{label}: ожидаются координаты XYZ.")
        return tuple(
            _finite_number(value, label)
            for value in point
        )
    except TypeError:
        raise ValueError(f"{label}: ожидаются координаты XYZ.") from None


def _fmt(value: float) -> str:
    rounded = round(float(value), 3)
    if abs(rounded) < 0.0005:
        rounded = 0.0
    return f"{rounded:.3f}"


def generate_autodesk_apt(
    toolpath: ToolpathResult,
    tool: ToolDefinition,
    machine: MachinePreset,
    wcs_origin: tuple[float, float, float],
    *,
    tool_number: int = 1,
    spindle_rpm: int = 1000,
    part_name: str = "ZENTRIX CAM",
) -> str:
    """Translate a connected 3-axis linear path into a deliberately small APT subset.

    Records used are the common ISO APT forms MODE/MILL, PARTNO, UNITS/MM,
    MULTAX/OFF, CUTTER, LOADTL, SPINDL, RAPID, FEDRAT, GOTO, END and FINI.
    No arcs, rotary axes, probing, canned cycles, cutter compensation or
    controller-specific records are generated.
    """
    if not isinstance(toolpath, ToolpathResult):
        raise ValueError("Для APT нужен рассчитанный результат ToolpathResult.")
    tool.validate()
    if tool.kind not in _SUPPORTED_TOOL_KINDS:
        raise ValueError(
            "APT-предпросмотр поддерживает только концевую/торцевую фрезу или сверло."
        )
    if machine.machine_id != "mill":
        raise ValueError("Первая версия APT-адаптера поддерживает только фрезерный станок.")
    if not isinstance(part_name, str) or not _PART_NAME_RE.fullmatch(part_name):
        raise ValueError(
            "Имя детали для APT должно содержать 1–60 латинских букв, цифр, пробелов, точек, дефисов или подчёркиваний."
        )
    if isinstance(tool_number, bool) or not isinstance(tool_number, int) or not 1 <= tool_number <= 999:
        raise ValueError("Номер инструмента для APT должен быть целым числом от 1 до 999.")
    if isinstance(spindle_rpm, bool) or not isinstance(spindle_rpm, int):
        raise ValueError("Обороты шпинделя для APT должны быть целым числом.")
    rpm_limit = min(int(tool.max_rpm), int(machine.max_spindle_rpm))
    if not 1 <= spindle_rpm <= rpm_limit:
        raise ValueError(f"Обороты шпинделя превышают допустимый предел ({rpm_limit} об/мин).")

    if not toolpath.moves:
        raise ValueError("Траектория для APT пуста.")
    origin = _finite_point(wcs_origin, "Начало G54")
    max_feed = min(
        _finite_number(tool.max_feed_mm_min, "Предел подачи инструмента"),
        _finite_number(machine.max_feed_mm_min, "Предел подачи станка"),
    )
    if max_feed <= 0:
        raise ValueError("Предел подачи инструмента/станка должен быть положительным.")

    validated_moves = []
    previous_end = None
    cut_count = 0
    for index, move in enumerate(toolpath.moves, start=1):
        start = _finite_point(move.start, f"Движение {index}, начало")
        end = _finite_point(move.end, f"Движение {index}, конец")
        if move.motion not in {"rapid", "cut"}:
            raise ValueError(f"Движение {index}: неизвестный тип перемещения.")
        if previous_end is not None and math.dist(previous_end, start) > 1e-6:
            raise ValueError(f"Траектория разорвана перед движением {index}.")
        if math.dist(start, end) <= _TOL:
            # Existing CAM generators may include no-op rapid records at the
            # start of a pass. They carry no APT motion and are safely omitted.
            previous_end = end
            continue
        if move.motion == "rapid":
            changed_xy = (
                abs(end[0] - start[0]) > _TOL
                or abs(end[1] - start[1]) > _TOL
            )
            changed_z = abs(end[2] - start[2]) > _TOL
            if changed_xy and changed_z:
                raise ValueError(
                    f"Быстрое движение {index} одновременно меняет XY и Z; APT-адаптер это запрещает."
                )
            feed = 0.0
        else:
            feed = _finite_number(
                move.feed_rate_mm_min,
                f"Подача движения {index}",
            )
            if feed <= 0 or feed > max_feed + _TOL:
                raise ValueError(
                    f"Подача движения {index} должна быть положительной и не превышать {max_feed:.1f} мм/мин."
                )
            cut_count += 1
        validated_moves.append((start, end, move.motion, feed))
        previous_end = end

    if cut_count == 0:
        raise ValueError("APT-траектория не содержит движений резания.")

    def relative(point):
        return tuple(point[axis] - origin[axis] for axis in range(3))

    first_start = relative(validated_moves[0][0])
    cutter = _fmt(tool.diameter_mm)
    stickout = _fmt(tool.stickout_mm)
    lines = [
        "MODE/MILL",
        f"PARTNO/'{part_name}'",
        "PPRINT/'ZENTRIX CAM limited 3-axis APT adapter'",
        "UNITS/MM",
        "MULTAX/OFF",
        f"CUTTER/{cutter}, 0., 0., 0., 0., 0., {stickout}",
        f"LOADTL/{tool_number}, 0, {stickout}, 1",
        f"SPINDL/{spindle_rpm}, RPM, CLW",
        "RAPID",
        "GOTO/" + ", ".join(_fmt(value) for value in first_start),
    ]
    for _start, end, motion, feed in validated_moves:
        target = relative(end)
        if motion == "rapid":
            lines.append("RAPID")
        else:
            lines.append(f"FEDRAT/{_fmt(feed)}, MMPM")
        lines.append("GOTO/" + ", ".join(_fmt(value) for value in target))
    lines.extend(("END", "FINI"))
    result = "\n".join(lines) + "\n"
    if len(result) > _MAX_APT_CHARS:
        raise ValueError("APT-программа превышает допустимый размер 5 МБ.")
    return result


def run_autodesk_post_engine(
    engine_executable: str | Path,
    cps_file: str | Path,
    apt_source: str,
    output_path: str | Path,
    *,
    timeout_seconds: int = 300,
    expected_cps_sha256: str | None = None,
) -> AutodeskPostRunResult:
    """Run a local Autodesk post executable without shell expansion.

    The engine and CPS file are user-selected local files. The CPS JavaScript
    is external executable code; callers must obtain explicit user consent
    before invoking this function. Input APT and engine diagnostics are kept
    in a temporary working directory. Output is copied only after exit code 0,
    a non-empty NC file, and absence of Autodesk's .failed/error markers.
    Existing destinations are never overwritten.
    """
    engine = Path(engine_executable).expanduser().resolve()
    cps = Path(cps_file).expanduser().resolve()
    destination = Path(output_path).expanduser().resolve()
    if engine.suffix.casefold() != ".exe" or not engine.is_file():
        raise ValueError("Укажите существующий Autodesk post.exe.")
    if not cps.is_file() or cps.suffix.casefold() != ".cps":
        raise ValueError("Укажите существующий файл постпроцессора .cps.")
    if not isinstance(apt_source, str) or not apt_source.strip():
        raise ValueError("Содержимое APT должно быть непустым текстом.")
    if len(apt_source) > _MAX_APT_CHARS:
        raise ValueError("APT-программа превышает допустимый размер 5 МБ.")
    info = inspect_cps_file(cps)
    if expected_cps_sha256 is not None and info.sha256.casefold() != str(expected_cps_sha256).casefold():
        raise ValueError(
            "Файл .cps изменился после выбора. Повторно выберите и проверьте постпроцессор."
        )
    extension = info.extension.strip().lstrip(".")
    if not _EXTENSION_RE.fullmatch(extension):
        raise ValueError("CPS содержит недопустимое расширение выходного NC-файла.")
    if destination.suffix.casefold() != f".{extension}".casefold():
        raise ValueError(
            f"Для выбранного CPS требуется выходное расширение .{extension}."
        )
    if destination.exists():
        raise FileExistsError(
            f"Файл уже существует; автоматическая перезапись запрещена: {destination}"
        )
    if not destination.parent.is_dir():
        raise NotADirectoryError(
            f"Каталог для сохранения NC не найден: {destination.parent}"
        )
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 1 <= timeout_seconds <= _MAX_TIMEOUT_SECONDS
    ):
        raise ValueError(
            f"Тайм-аут Autodesk Post Engine должен быть целым числом от 1 до {_MAX_TIMEOUT_SECONDS} секунд."
        )

    timeout_minutes = max(1, math.ceil(timeout_seconds / 60))
    with tempfile.TemporaryDirectory(prefix="zentrix_autodesk_post_") as temporary:
        work = Path(temporary)
        apt_path = work / "job.apt"
        log_path = work / "post.log"
        generated_path = work / f"job.{extension}"
        failed_path = work / "job.failed"
        apt_path.write_text(apt_source, encoding="ascii", errors="strict")

        command = (
            str(engine),
            "--nobackup",
            "--noeditor",
            "--nointeraction",
            "--timeout",
            str(timeout_minutes),
            "--format",
            "APT",
            "--log",
            str(log_path),
            "--include",
            str(cps.parent),
            str(cps),
            str(apt_path),
        )
        try:
            completed = subprocess.run(
                list(command),
                cwd=str(work),
                shell=False,
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise AutodeskPostError(
                f"Autodesk Post Engine превысил тайм-аут {timeout_seconds} секунд."
            ) from exc
        except OSError as exc:
            raise AutodeskPostError(
                f"Не удалось запустить Autodesk Post Engine: {exc}"
            ) from exc

        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
        error_markers = [
            line.strip()
            for line in (stdout + "\n" + stderr + "\n" + log_text).splitlines()
            if line.strip().startswith("!")
        ]
        if completed.returncode != 0:
            details = "\n".join(error_markers[:8]) or stderr.strip() or stdout.strip()
            raise AutodeskPostError(
                f"Autodesk Post Engine завершился с кодом {completed.returncode}. {details}"
            )
        if failed_path.exists():
            raise AutodeskPostError(
                "Autodesk создал файл .failed; NC-результат отклонён. "
                + ("\n".join(error_markers[:8]) if error_markers else "")
            )
        if error_markers:
            raise AutodeskPostError(
                "В журнале Autodesk обнаружены сообщения об ошибках:\n"
                + "\n".join(error_markers[:8])
            )
        if not generated_path.is_file() or generated_path.stat().st_size <= 0:
            raise AutodeskPostError(
                "Post Engine завершился без ошибки, но непустой NC-файл не создан."
            )
        generated_bytes = generated_path.read_bytes()
        destination.write_bytes(generated_bytes)

    return AutodeskPostRunResult(
        output_path=destination,
        engine_exit_code=completed.returncode,
        command=command,
        stdout=stdout,
        stderr=stderr,
        log_text=log_text,
    )
