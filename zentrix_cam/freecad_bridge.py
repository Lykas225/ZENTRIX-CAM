from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path


_REQUIRED_ADDON_FILES = ("importerIL.py", "Import_IPT.py", "importerUtils.py")
_MAX_STEP_BYTES = 500 * 1024 * 1024


def validate_freecad_bridge_configuration(
    freecad_executable: str | Path,
    inventor_loader_dir: str | Path,
) -> tuple[Path, Path]:
    """Validate a user-selected FreeCAD GUI executable and external InventorLoader folder."""
    executable = Path(freecad_executable).expanduser().resolve()
    addon = Path(inventor_loader_dir).expanduser().resolve()
    if executable.suffix.casefold() != ".exe" or executable.name.casefold() != "freecad.exe":
        raise ValueError("Для импорта IPT выберите GUI-приложение FreeCAD.exe.")
    if not executable.is_file():
        raise FileNotFoundError(f"FreeCAD.exe не найден: {executable}")
    if not addon.is_dir():
        raise NotADirectoryError(f"Каталог InventorLoader не найден: {addon}")
    missing = [name for name in _REQUIRED_ADDON_FILES if not (addon / name).is_file()]
    if missing:
        raise ValueError("В выбранной папке не найдены файлы InventorLoader: " + ", ".join(missing))
    return executable, addon


def _macro_source() -> str:
    """Generate a macro that invokes the separately installed add-on; no add-on source is bundled."""
    return r'''import json
import os
import sys
import traceback
from pathlib import Path

request_path = os.environ.get("ZENTRIX_IPT_REQUEST")
result_path = os.environ.get("ZENTRIX_IPT_RESULT")

def write_result(payload):
    target = Path(result_path)
    temporary = target.with_suffix(target.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False)
        stream.flush()
    os.replace(str(temporary), str(target))

document = None
try:
    if not request_path or not result_path:
        raise RuntimeError("ZENTRIX bridge request/result environment is missing.")
    with Path(request_path).open("r", encoding="utf-8") as stream:
        request = json.load(stream)

    addon = Path(request["inventor_loader_dir"]).resolve()
    sys.path.insert(0, str(addon))
    for candidate in (addon / "libs", addon / "libs.zip"):
        if candidate.exists():
            sys.path.insert(0, str(candidate))

    import FreeCAD
    import FreeCADGui
    import Part
    import importerUtils

    # Import_IPT calls chooseImportStrategy() at module import time.
    # Patch the function before importing it, or FreeCAD opens a modal dialog.
    importerUtils.setStrategy(importerUtils.STRATEGY_STEP)
    importerUtils.chooseImportStrategy = lambda: importerUtils.STRATEGY_STEP

    import Import_IPT
    Import_IPT.chooseImportStrategy = lambda: importerUtils.STRATEGY_STEP
    import importerIL

    importerIL.open(str(Path(request["source"]).resolve()))

    document = FreeCAD.ActiveDocument
    if document is None:
        raise RuntimeError("InventorLoader did not create an active FreeCAD document.")
    shapes = []
    for obj in document.Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull():
            shapes.append(obj)
    if not shapes:
        raise RuntimeError("InventorLoader imported no exportable geometry.")

    output = Path(request["output"]).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    Part.export(shapes, str(output))
    if not output.is_file() or output.stat().st_size <= 0:
        raise RuntimeError("FreeCAD did not create a non-empty STEP file.")
    if output.stat().st_size > 524288000:
        raise RuntimeError("The converted STEP file exceeds the 500 MiB safety limit.")
    version = ".".join(str(item) for item in FreeCAD.Version()[:3])
    write_result({"ok": True, "freecad_version": version, "object_count": len(shapes)})
except BaseException as exc:
    write_result({"ok": False, "error": str(exc), "traceback": traceback.format_exc()})
finally:
    if document is not None:
        try:
            FreeCAD.closeDocument(document.Name)
        except Exception:
            pass
'''


def _log_tail(path: Path, limit: int = 4000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-limit:].strip()
    except OSError:
        return ""


def _stop_process(process) -> None:
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=5)
    except Exception:
        try:
            process.kill()
            process.wait(timeout=5)
        except Exception:
            pass


def convert_ipt_to_step_with_freecad(
    source_path: str | Path,
    target_path: str | Path,
    *,
    freecad_executable: str | Path,
    inventor_loader_dir: str | Path,
    timeout_seconds: int = 180,
) -> Path:
    """Convert one IPT part with a user-installed FreeCAD + InventorLoader pair."""
    if os.name != "nt":
        raise RuntimeError("Экспериментальный мост FreeCAD Portable доступен только в Windows.")
    source = Path(source_path).expanduser().resolve()
    target = Path(target_path).expanduser().resolve()
    if source.suffix.casefold() != ".ipt":
        raise ValueError("Мост FreeCAD InventorLoader поддерживает только детали .ipt; IAM не поддерживается.")
    if not source.is_file():
        raise FileNotFoundError(f"Файл IPT не найден: {source}")
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, int)
        or not 30 <= timeout_seconds <= 600
    ):
        raise ValueError("Тайм-аут FreeCAD должен быть целым числом от 30 до 600 секунд.")

    executable, addon = validate_freecad_bridge_configuration(
        freecad_executable, inventor_loader_dir
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    process = None

    with tempfile.TemporaryDirectory(prefix="zentrix_freecad_ipt_") as temporary_dir:
        work = Path(temporary_dir)
        request_path = work / "request.json"
        result_path = work / "result.json"
        macro_path = work / "convert_ipt.FCMacro"
        log_path = work / "freecad.log"
        request_path.write_text(json.dumps({
            "source": str(source),
            "output": str(target),
            "inventor_loader_dir": str(addon),
        }, ensure_ascii=False), encoding="utf-8")
        macro_path.write_text(_macro_source(), encoding="utf-8")

        environment = os.environ.copy()
        environment["ZENTRIX_IPT_REQUEST"] = str(request_path)
        environment["ZENTRIX_IPT_RESULT"] = str(result_path)
        try:
            with log_path.open("w", encoding="utf-8", errors="replace") as log_stream:
                try:
                    process = subprocess.Popen(
                        [str(executable), str(macro_path)],
                        cwd=str(executable.parent),
                        env=environment,
                        stdout=log_stream,
                        stderr=subprocess.STDOUT,
                        shell=False,
                    )
                except OSError as exc:
                    raise RuntimeError(f"Не удалось запустить FreeCAD Portable: {exc}") from exc

                deadline = time.monotonic() + timeout_seconds
                while time.monotonic() < deadline:
                    if result_path.is_file():
                        try:
                            result = json.loads(result_path.read_text(encoding="utf-8"))
                        except (OSError, json.JSONDecodeError):
                            result = None
                        if result is not None:
                            if result.get("ok") is not True:
                                detail = str(result.get("error") or "неизвестная ошибка")
                                trace = str(result.get("traceback") or "")[-2500:]
                                raise RuntimeError(
                                    "FreeCAD/InventorLoader не смог импортировать IPT. "
                                    f"{detail}\n{trace}\n{_log_tail(log_path)}"
                                )
                            if not target.is_file() or target.stat().st_size <= 0:
                                raise RuntimeError("FreeCAD сообщил об успехе, но STEP-файл не создан.")
                            if target.stat().st_size > _MAX_STEP_BYTES:
                                raise RuntimeError("Преобразованный STEP превышает ограничение 500 МиБ.")
                            return target

                    return_code = process.poll()
                    if return_code is not None:
                        raise RuntimeError(
                            f"FreeCAD завершился с кодом {return_code} без результата импорта. "
                            f"{_log_tail(log_path)}"
                        )
                    time.sleep(0.25)

                raise TimeoutError(
                    f"Импорт IPT через FreeCAD превысил {timeout_seconds} секунд. "
                    "Проверьте окно FreeCAD, версию InventorLoader и его зависимости. "
                    f"{_log_tail(log_path)}"
                )
        finally:
            _stop_process(process)
