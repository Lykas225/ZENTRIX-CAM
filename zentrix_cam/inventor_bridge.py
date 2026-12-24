from pathlib import Path


_STEP_TRANSLATOR_ID = "{90AF7F40-0C01-11D5-8E83-0010B541CD80}"
_FILE_BROWSE_IO = 13059
_STEP_AP214 = 3


def convert_ipt_to_step(source_path: str | Path, target_path: str | Path) -> Path:
    """
    Export an Inventor .ipt part to STEP through the local Inventor COM API.

    Autodesk Inventor must be installed and activated on this Windows computer.
    The original IPT file is opened read-only/invisibly and is never modified.
    """
    import os

    if os.name != "nt":
        raise RuntimeError("Импорт IPT через Autodesk Inventor доступен только в Windows.")

    source = Path(source_path).expanduser().resolve()
    target = Path(target_path).expanduser().resolve()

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
                    "Для открытия .ipt установите и активируйте Autodesk Inventor "
                    "на этом же компьютере. Один только ZENTRIX CAM не содержит "
                    "движок Autodesk."
                ) from exc

        document = inventor.Documents.Open(str(source), False)

        translator = inventor.ApplicationAddIns.ItemById(_STEP_TRANSLATOR_ID)
        if translator is None:
            raise RuntimeError("В Autodesk Inventor не найден STEP Translator.")
        translator.Activate()

        context = inventor.TransientObjects.CreateTranslationContext()
        context.Type = _FILE_BROWSE_IO

        options = inventor.TransientObjects.CreateNameValueMap()
        if not translator.HasSaveCopyAsOptions(document, context, options):
            raise RuntimeError("Inventor не предоставил параметры экспорта STEP.")

        # AP214 preserves common product/face color information where available.
        try:
            options.Value("ApplicationProtocolType") = _STEP_AP214
        except Exception:
            pass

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
            "Не удалось открыть или экспортировать IPT через Autodesk Inventor. "
            f"Проверьте файл и наличие всех связанных компонентов. Подробности: {exc}"
        ) from exc
    finally:
        if document is not None:
            try:
                # SkipSave=True closes only the document opened by this import.
                document.Close(True)
            except Exception:
                pass
        if com_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass
