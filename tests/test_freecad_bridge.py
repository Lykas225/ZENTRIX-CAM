from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from zentrix_cam import freecad_bridge


def _configured_bridge(monkeypatch, tmp_path):
    executable = tmp_path / "FreeCAD.exe"
    executable.write_bytes(b"test executable")
    addon = tmp_path / "InventorLoader"
    addon.mkdir()
    for name in ("importerIL.py", "Import_IPT.py", "importerUtils.py"):
        (addon / name).write_text("# test", encoding="utf-8")

    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor part")
    target = tmp_path / "out" / "part.step"

    # Isolate the Windows-only guard without changing the process-wide os module.
    monkeypatch.setattr(
        freecad_bridge,
        "os",
        SimpleNamespace(name="nt", environ={"PATH": "test-path"}),
    )
    return executable, addon, source, target


class _Process:
    def __init__(self, return_code=None):
        self.return_code = return_code
        self.terminated = False
        self.killed = False
        self.waited = False

    def poll(self):
        return self.return_code

    def terminate(self):
        self.terminated = True

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        self.waited = True
        return 0


def test_freecad_bridge_runs_macro_and_accepts_nonempty_step(monkeypatch, tmp_path):
    executable, addon, source, target = _configured_bridge(monkeypatch, tmp_path)
    process = _Process()
    captured = {}

    def fake_popen(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        request = json.loads(
            Path(kwargs["env"]["ZENTRIX_IPT_REQUEST"]).read_text(encoding="utf-8")
        )
        assert request["source"] == str(source)
        assert request["inventor_loader_dir"] == str(addon)
        Path(request["output"]).write_bytes(b"STEP")
        Path(kwargs["env"]["ZENTRIX_IPT_RESULT"]).write_text(
            json.dumps({"ok": True, "freecad_version": "1.0", "object_count": 1}),
            encoding="utf-8",
        )
        return process

    monkeypatch.setattr(freecad_bridge.subprocess, "Popen", fake_popen)

    result = freecad_bridge.convert_ipt_to_step_with_freecad(
        source,
        target,
        freecad_executable=executable,
        inventor_loader_dir=addon,
    )

    assert result == target
    assert target.read_bytes() == b"STEP"
    assert captured["args"] == [str(executable.resolve()), captured["args"][1]]
    assert captured["args"][1].endswith("convert_ipt.FCMacro")
    assert captured["kwargs"]["shell"] is False
    assert captured["kwargs"]["cwd"] == str(executable.parent.resolve())
    assert process.terminated
    assert process.waited


def test_freecad_bridge_stops_process_after_timeout(monkeypatch, tmp_path):
    executable, addon, source, target = _configured_bridge(monkeypatch, tmp_path)
    process = _Process()
    monkeypatch.setattr(freecad_bridge.subprocess, "Popen", lambda *_a, **_k: process)
    clock = iter((0.0, 31.0))
    monkeypatch.setattr(
        freecad_bridge,
        "time",
        SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda _delay: None),
    )

    with pytest.raises(TimeoutError, match="превысил 30 секунд"):
        freecad_bridge.convert_ipt_to_step_with_freecad(
            source,
            target,
            freecad_executable=executable,
            inventor_loader_dir=addon,
            timeout_seconds=30,
        )

    assert process.terminated
    assert process.waited


def test_freecad_bridge_reports_process_exit_without_result(monkeypatch, tmp_path):
    executable, addon, source, target = _configured_bridge(monkeypatch, tmp_path)
    process = _Process(return_code=17)
    monkeypatch.setattr(freecad_bridge.subprocess, "Popen", lambda *_a, **_k: process)

    with pytest.raises(RuntimeError, match="кодом 17 без результата"):
        freecad_bridge.convert_ipt_to_step_with_freecad(
            source,
            target,
            freecad_executable=executable,
            inventor_loader_dir=addon,
        )


def test_freecad_bridge_reports_process_launch_failure(monkeypatch, tmp_path):
    executable, addon, source, target = _configured_bridge(monkeypatch, tmp_path)

    def fail_to_start(*_args, **_kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr(freecad_bridge.subprocess, "Popen", fail_to_start)

    with pytest.raises(RuntimeError, match="Не удалось запустить FreeCAD Portable"):
        freecad_bridge.convert_ipt_to_step_with_freecad(
            source,
            target,
            freecad_executable=executable,
            inventor_loader_dir=addon,
        )


def test_freecad_bridge_rejects_empty_step_even_when_macro_reports_success(
    monkeypatch, tmp_path
):
    executable, addon, source, target = _configured_bridge(monkeypatch, tmp_path)
    process = _Process()

    def fake_popen(_args, **kwargs):
        Path(kwargs["env"]["ZENTRIX_IPT_RESULT"]).write_text(
            json.dumps({"ok": True, "freecad_version": "1.0", "object_count": 1}),
            encoding="utf-8",
        )
        return process

    monkeypatch.setattr(freecad_bridge.subprocess, "Popen", fake_popen)

    with pytest.raises(RuntimeError, match="STEP-файл не создан"):
        freecad_bridge.convert_ipt_to_step_with_freecad(
            source,
            target,
            freecad_executable=executable,
            inventor_loader_dir=addon,
        )
