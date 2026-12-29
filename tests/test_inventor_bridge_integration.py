import os
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys

import pytest

import zentrix_cam.inventor_bridge as bridge


class FakeDocument:
    def __init__(self, path):
        self.FullFileName = str(path)
        self.close_calls = []

    def Close(self, skip_save):
        self.close_calls.append(skip_save)


class FakeDocuments:
    def __init__(self, documents=()):
        self.items = list(documents)
        self.open_calls = []

    @property
    def Count(self):
        return len(self.items)

    def Item(self, index):
        return self.items[index - 1]

    def Open(self, filename, visible):
        self.open_calls.append((filename, visible))
        document = FakeDocument(filename)
        self.items.append(document)
        return document


class FakeTranslator:
    def __init__(self, *, failure=None):
        self.failure = failure
        self.saved_documents = []
        self.activated = False

    def Activate(self):
        self.activated = True

    def HasSaveCopyAsOptions(self, document, context, options):
        return True

    def SaveCopyAs(self, document, context, options, data):
        self.saved_documents.append(document)
        if self.failure is not None:
            raise self.failure
        Path(data.FileName).write_bytes(b"temporary STEP")


def install_fake_inventor(monkeypatch, documents, *, translator_failure=None):
    translator = FakeTranslator(failure=translator_failure)
    inventor = SimpleNamespace(
        Documents=documents,
        ApplicationAddIns=SimpleNamespace(
            ItemById=lambda identifier: translator
        ),
        TransientObjects=SimpleNamespace(
            CreateTranslationContext=lambda: SimpleNamespace(Type=None),
            CreateNameValueMap=lambda: {},
            CreateDataMedium=lambda: SimpleNamespace(FileName=None),
        ),
    )
    pythoncom = SimpleNamespace(
        CoInitialize=lambda: None,
        CoUninitialize=lambda: None,
    )
    win32com = ModuleType("win32com")
    win32com.__path__ = []
    client = ModuleType("win32com.client")
    client.GetActiveObject = lambda _name: inventor
    client.Dispatch = lambda _name: pytest.fail("A live Inventor session was expected.")
    win32com.client = client

    monkeypatch.setattr(
        bridge,
        "os",
        SimpleNamespace(name="nt", path=os.path, fspath=os.fspath),
    )
    monkeypatch.setitem(sys.modules, "pythoncom", pythoncom)
    monkeypatch.setitem(sys.modules, "win32com", win32com)
    monkeypatch.setitem(sys.modules, "win32com.client", client)
    return translator


def test_ipt_export_reuses_open_document_and_leaves_it_open(monkeypatch, tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source")
    target = tmp_path / "temporary" / "part.step"
    existing_document = FakeDocument(source.resolve())
    documents = FakeDocuments([existing_document])
    translator = install_fake_inventor(monkeypatch, documents)

    result = bridge.convert_ipt_to_step(source, target)

    assert result == target.resolve()
    assert result.read_bytes() == b"temporary STEP"
    assert documents.open_calls == []
    assert translator.saved_documents == [existing_document]
    assert existing_document.close_calls == []


def test_ipt_export_closes_only_the_document_opened_by_this_import(monkeypatch, tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source")
    target = tmp_path / "temporary" / "part.step"
    documents = FakeDocuments()
    translator = install_fake_inventor(monkeypatch, documents)

    result = bridge.convert_ipt_to_step(source, target)

    assert result.is_file()
    assert documents.open_calls == [(str(source.resolve()), False)]
    assert len(documents.items) == 1
    assert translator.saved_documents == [documents.items[0]]
    assert documents.items[0].close_calls == [True]


def test_ipt_export_failure_does_not_close_a_user_open_document(monkeypatch, tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source")
    existing_document = FakeDocument(source.resolve())
    documents = FakeDocuments([existing_document])
    install_fake_inventor(
        monkeypatch, documents, translator_failure=RuntimeError("STEP export failed")
    )

    with pytest.raises(RuntimeError, match="STEP export failed"):
        bridge.convert_ipt_to_step(source, tmp_path / "temporary" / "part.step")

    assert documents.open_calls == []
    assert existing_document.close_calls == []


def test_ipt_export_failure_closes_the_temporary_document_it_opened(monkeypatch, tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source")
    documents = FakeDocuments()
    install_fake_inventor(
        monkeypatch, documents, translator_failure=RuntimeError("STEP export failed")
    )

    with pytest.raises(RuntimeError, match="STEP export failed"):
        bridge.convert_ipt_to_step(source, tmp_path / "temporary" / "part.step")

    assert len(documents.items) == 1
    assert documents.items[0].close_calls == [True]



def test_iam_export_reuses_open_assembly_document_and_leaves_it_open(monkeypatch, tmp_path):
    source = tmp_path / "assembly.iam"
    source.write_bytes(b"Inventor assembly source")
    target = tmp_path / "temporary" / "assembly.step"
    existing_document = FakeDocument(source.resolve())
    documents = FakeDocuments([existing_document])
    translator = install_fake_inventor(monkeypatch, documents)

    result = bridge.convert_inventor_to_step(source, target)

    assert result == target.resolve()
    assert result.read_bytes() == b"temporary STEP"
    assert documents.open_calls == []
    assert translator.saved_documents == [existing_document]
    assert existing_document.close_calls == []


def test_inventor_export_rejects_unsupported_source_extension(monkeypatch, tmp_path):
    source = tmp_path / "drawing.idw"
    source.write_bytes(b"Inventor drawing")
    monkeypatch.setattr(
        bridge,
        "os",
        SimpleNamespace(name="nt", path=os.path, fspath=os.fspath),
    )

    with pytest.raises(ValueError, match="только файлы Autodesk Inventor"):
        bridge.convert_inventor_to_step(source, tmp_path / "drawing.step")
