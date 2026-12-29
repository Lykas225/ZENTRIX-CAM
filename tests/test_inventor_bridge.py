from pathlib import Path

import pytest

from zentrix_cam.inventor_bridge import (
    _find_open_document,
    _open_or_reuse_document,
)


class FakeDocument:
    def __init__(self, path):
        self.FullFileName = str(path)
        self.closed = False

    def Close(self, skip_save):
        self.closed = bool(skip_save)


class FakeDocuments:
    def __init__(self, documents=()):
        self._documents = list(documents)
        self.open_calls = []
        self.new_document = None

    @property
    def Count(self):
        return len(self._documents)

    def Item(self, index):
        return self._documents[index - 1]

    def Open(self, filename, visible):
        self.open_calls.append((filename, visible))
        self.new_document = FakeDocument(filename)
        self._documents.append(self.new_document)
        return self.new_document


def test_find_open_document_matches_normalized_absolute_path(tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source")
    open_document = FakeDocument(source.resolve())
    documents = FakeDocuments([open_document])

    assert _find_open_document(documents, source) is open_document


def test_open_or_reuse_does_not_reopen_or_mark_existing_document_as_owned(tmp_path):
    source = tmp_path / "part.ipt"
    open_document = FakeDocument(source.resolve())
    documents = FakeDocuments([open_document])

    result, opened_by_bridge = _open_or_reuse_document(documents, source)

    assert result is open_document
    assert opened_by_bridge is False
    assert documents.open_calls == []
    assert open_document.closed is False


def test_open_or_reuse_opens_missing_document_invisibly_and_marks_it_owned(tmp_path):
    source = tmp_path / "part.ipt"
    documents = FakeDocuments()

    result, opened_by_bridge = _open_or_reuse_document(documents, source)

    assert result is documents.new_document
    assert opened_by_bridge is True
    assert documents.open_calls == [(str(source), False)]


def test_open_document_lookup_fails_closed_if_collection_cannot_be_inspected(tmp_path):
    class BrokenDocuments:
        @property
        def Count(self):
            raise RuntimeError("COM collection unavailable")

    with pytest.raises(RuntimeError, match="список открытых документов"):
        _find_open_document(BrokenDocuments(), tmp_path / "part.ipt")
