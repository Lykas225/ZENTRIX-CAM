import os
from pathlib import Path


_STEP_TRANSLATOR_ID = "{90AF7F40-0C01-11D5-8E83-0010B541CD80}"
_FILE_BROWSE_IO = 13059
_INVENTOR_EXTENSIONS = {".ipt", ".iam"}


def _normalized_document_path(path: str | Path) -> str:
    return os.path.normcase(os.path.abspath(os.fspath(path)))


def _find_open_document(documents, source_path: str | Path):
    """Find an already-open Inventor document without changing its state."""
    try:
        count = int(documents.Count)
    except Exception as exc:
        raise RuntimeError(
            "Не удалось безопасно проверить список открытых документов Inventor."
        ) from exc

    source_key = _normalized_document_path(source_path)
    for index in range(1, count + 1):
        try:
            candidate = documents.Item(index)
            candidate_path = str(candidate.FullFileName or "")
        except Exception as exc:
            raise RuntimeError(
                "Не удалось безопасно определить путь открытого документа Inventor."
            ) from exc
        if candidate_path and _normalized_document_path(candidate_path) == source_key:
            return candidate
    return None


def _open_or_reuse_document(documents, source_path: str | Path):
    """Return (document, opened_by_this_import) for safe Inventor cleanup."""
    existing = _find_open_document(documents, source_path)
    if existing is not None:
        return existing, False

    document = documents.Open(str(source_path), False)
    if document is None:
        raise RuntimeError("Autodesk Inventor не вернул открытый документ.")
    return document, True


def _close_import_document_if_owned(document, opened_by_bridge: bool) -> None:
    """Close only the document this import operation opened itself."""
    if document is None or not opened_by_bridge:
        return
    try:
        # SkipSave=True closes silently without saving; never use it on a user-owned document.
        document.Close(True)
    except Exception:
        pass


def convert_inventor_to_step(source_path: str | Path, target_path: str | Path) -> Path:
    """Export an Inventor IPT part or IAM assembly to a temporary STEP file.

    Inventor must be installed, activated and COM-registered on this Windows PC.
    The source document is not modified. The exporter closes only a document
    that it opened itself; documents already open in the user's Inventor session
    remain open. IAM exports are intended for a flattened mesh preview, not a
    preserved component hierarchy.
    """
    if os.name != "nt":
        raise RuntimeError("Импорт Inventor IPT/IAM через COM доступен только в Windows.")

    source = Path(source_path).expanduser().resolve()
    target = Path(target_path).expanduser().resolve()

    if source.suffix.lower() not in _INVENTOR_EXTENSIONS:
        raise ValueError("Поддерживаются только файлы Autodesk Inventor .ipt и .iam.")
    if not source.is_file():
        raise FileNotFoundError(f"Файл Inventor не найден: {source}")

    target.parent.mkdir(parents=True, exist_ok=True)

    try:
        import pythoncom
        import win32com.client
    except ImportError as exc:
        raise RuntimeError(
            "В сборке ZENTRIX CAM отсутствует мост Windows COM (pywin32). "
            "Нужна новая сборка приложения."
        ) from exc

    com_initialized = False
    document = None
    opened_by_bridge = False

    try:
        pythoncom.CoInitialize()
        com_initialized = True

        try:
            inventor = win32com.client.GetActiveObject("Inventor.Application")
        except Exception:
            try:
                inventor = win32com.client.Dispatch("Inventor.Application")
            except Exception as exc:
                raise RuntimeError(
                    "Autodesk Inventor не найден или не зарегистрирован в Windows. "
                    "Для открытия .ipt/.iam установите и активируйте Autodesk Inventor "
                    "на этом же компьютере. Если Inventor не установлен, "
                    "для деталей .ipt можно настроить FreeCAD Portable и внешний "
                    "InventorLoader через меню Файл → Настроить FreeCAD Portable для импорта IPT. "
                    "Для .iam-сборок этот альтернативный путь пока не поддерживается. "
                    "Один только ZENTRIX CAM не содержит движок Autodesk."
                ) from exc

        document, opened_by_bridge = _open_or_reuse_document(
            inventor.Documents, source
        )

        translator = inventor.ApplicationAddIns.ItemById(_STEP_TRANSLATOR_ID)
        if translator is None:
            raise RuntimeError("В Autodesk Inventor не найден STEP Translator.")
        translator.Activate()

        context = inventor.TransientObjects.CreateTranslationContext()
        context.Type = _FILE_BROWSE_IO

        options = inventor.TransientObjects.CreateNameValueMap()
        if not translator.HasSaveCopyAsOptions(document, context, options):
            raise RuntimeError("Inventor не предоставил параметры экспорта STEP.")

        data = inventor.TransientObjects.CreateDataMedium()
        data.FileName = str(target)
        translator.SaveCopyAs(document, context, options, data)

        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError("Inventor завершил экспорт, но STEP-файл не создан.")

        return target

    except Exception as exc:
        if isinstance(exc, (FileNotFoundError, RuntimeError)):
            raise
        raise RuntimeError(
            "Не удалось открыть или экспортировать документ Inventor в STEP. "
            f"Проверьте файл и наличие всех связанных компонентов. Подробности: {exc}"
        ) from exc
    finally:
        _close_import_document_if_owned(document, opened_by_bridge)
        if com_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass



def convert_ipt_to_step(source_path: str | Path, target_path: str | Path) -> Path:
    """Backward-compatible wrapper for the original IPT-only bridge API."""
    source = Path(source_path)
    if source.suffix.lower() != ".ipt":
        raise ValueError("Эта совместимая функция принимает только .ipt; используйте convert_inventor_to_step.")
    return convert_inventor_to_step(source, target_path)
