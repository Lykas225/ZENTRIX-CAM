from dataclasses import replace
from pathlib import Path
import subprocess

import pytest

from zentrix_cam.autodesk_post_engine import (
    AutodeskPostError,
    generate_autodesk_apt,
    run_autodesk_post_engine,
)
from zentrix_cam.cam_library import MACHINE_LIBRARY, TOOL_LIBRARY
from zentrix_cam.cam_setup import create_stock
from zentrix_cam.operations_2d import generate_linear_slot_toolpath
from zentrix_cam.toolpath_engine import ToolpathMove, ToolpathResult


def make_stock():
    from types import SimpleNamespace
    model = SimpleNamespace(
        n_points=8,
        bounds=(-10.0, 10.0, -8.0, 8.0, 0.0, 20.0),
    )
    return create_stock(model, kind="block", allowance=2.0)


def make_path():
    stock = make_stock()
    path = generate_linear_slot_toolpath(
        stock,
        TOOL_LIBRARY["em6"],
        start_x_mm=-4.0,
        end_x_mm=4.0,
        total_depth_mm=0.5,
        depth_per_pass_mm=0.5,
        feed_rate_mm_min=400.0,
        safe_clearance_mm=5.0,
    )
    return path, stock


def make_manual_path(moves):
    return ToolpathResult(
        name="manual",
        moves=tuple(moves),
        pass_levels_mm=(19.0,),
        lane_count=1,
        stepover_mm=0.0,
        estimated_time_seconds=1.0,
        warnings=(),
    )


def test_apt_writer_emits_documented_iso_apt_records_and_wcs_coordinates():
    path, _stock = make_path()
    apt = generate_autodesk_apt(
        path,
        TOOL_LIBRARY["em6"],
        MACHINE_LIBRARY["mill"],
        (10.0, 20.0, 5.0),
        tool_number=7,
        spindle_rpm=1500,
        part_name="APT Test Part",
    )
    assert apt.startswith(
        "MODE/MILL\n"
        "PARTNO/'APT Test Part'\n"
        "PPRINT/'ZENTRIX CAM limited 3-axis APT adapter'\n"
        "UNITS/MM\n"
        "MULTAX/OFF\n"
    )
    assert "CUTTER/6.000, 0., 0., 0., 0., 0., 22.000\n" in apt
    assert "LOADTL/7, 0, 22.000, 1\n" in apt
    assert "SPINDL/1500, RPM, CLW\n" in apt
    assert "RAPID\nGOTO/" in apt
    assert "FEDRAT/400.000, MMPM\nGOTO/" in apt
    assert apt.endswith("END\nFINI\n")
    assert "-14.000, -20.000" in apt


def test_apt_writer_rejects_non_milling_machine_and_unknown_tool_geometry():
    path, _stock = make_path()
    with pytest.raises(ValueError, match="фрезерный станок"):
        generate_autodesk_apt(
            path, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["lathe"], (0, 0, 0)
        )
    ball = replace(TOOL_LIBRARY["em6"], kind="ball_end_mill")
    with pytest.raises(ValueError, match="концевую/торцевую фрезу"):
        generate_autodesk_apt(
            path, ball, MACHINE_LIBRARY["mill"], (0, 0, 0)
        )


def test_apt_writer_rejects_disconnected_or_diagonal_rapid_moves():
    broken = make_manual_path((
        ToolpathMove((0, 0, 25), (0, 0, 20), "rapid"),
        ToolpathMove((1, 0, 20), (1, 0, 19), "cut", 100),
    ))
    with pytest.raises(ValueError, match="разорвана"):
        generate_autodesk_apt(
            broken, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, 0)
        )

    diagonal_rapid = make_manual_path((
        ToolpathMove((0, 0, 25), (1, 0, 20), "rapid"),
        ToolpathMove((1, 0, 20), (1, 0, 19), "cut", 100),
    ))
    with pytest.raises(ValueError, match="одновременно меняет XY и Z"):
        generate_autodesk_apt(
            diagonal_rapid, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, 0)
        )


def test_apt_writer_rejects_invalid_feeds_rpm_wcs_and_part_name():
    path, _stock = make_path()
    excessive_feed_path = replace(
        path,
        moves=tuple(
            replace(move, feed_rate_mm_min=999999)
            if move.motion == "cut" else move
            for move in path.moves
        ),
    )
    with pytest.raises(ValueError, match="Подача движения"):
        generate_autodesk_apt(
            excessive_feed_path,
            TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, 0),
        )
    with pytest.raises(ValueError, match="Обороты шпинделя"):
        generate_autodesk_apt(
            path, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, 0),
            spindle_rpm=999999,
        )
    with pytest.raises(ValueError, match="Имя детали"):
        generate_autodesk_apt(
            path, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, 0),
            part_name="Bad'Name",
        )
    with pytest.raises(ValueError, match="Начало G54"):
        generate_autodesk_apt(
            path, TOOL_LIBRARY["em6"], MACHINE_LIBRARY["mill"], (0, 0, float("nan")),
        )


def write_fake_post_files(tmp_path):
    engine = tmp_path / "post.exe"
    engine.write_bytes(b"fake engine executable")
    cps = tmp_path / "doosan_vmc.cps"
    cps.write_text(
        'description = "DN Solutions Doosan VMC FANUC";\n'
        'vendor = "Autodesk";\n'
        'extension = "nc";\n'
        'minimumRevision = 45917;\n',
        encoding="utf-8",
    )
    return engine, cps


def test_autodesk_runner_uses_safe_args_and_copies_only_successful_output(tmp_path, monkeypatch):
    engine, cps = write_fake_post_files(tmp_path)
    destination = tmp_path / "result.nc"
    observed = {}

    def fake_run(command, **kwargs):
        observed["command"] = command
        observed["kwargs"] = kwargs
        apt_path = Path(command[-1])
        apt_path.with_suffix(".nc").write_bytes(b"O1000\nM30\n")
        Path(kwargs["cwd"], "post.log").write_text("Post completed\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    monkeypatch.setattr("zentrix_cam.autodesk_post_engine.subprocess.run", fake_run)
    result = run_autodesk_post_engine(
        engine, cps, "MODE/MILL\nEND\nFINI\n", destination,
    )
    assert destination.read_bytes() == b"O1000\nM30\n"
    assert result.engine_exit_code == 0
    assert result.log_text == "Post completed\n"
    assert "--noeditor" in observed["command"]
    assert "--nointeraction" in observed["command"]
    assert "--nobackup" in observed["command"]
    assert observed["command"][observed["command"].index("--format") + 1] == "APT"
    assert observed["kwargs"]["shell"] is False
    assert observed["kwargs"]["timeout"] == 300


def test_autodesk_runner_rejects_nonzero_exit_failed_marker_and_error_log(tmp_path, monkeypatch):
    engine, cps = write_fake_post_files(tmp_path)

    def failed_run(command, **kwargs):
        Path(kwargs["cwd"], "job.failed").write_text("failed", encoding="utf-8")
        return subprocess.CompletedProcess(command, 100, stdout="", stderr="bad post")

    monkeypatch.setattr("zentrix_cam.autodesk_post_engine.subprocess.run", failed_run)
    with pytest.raises(AutodeskPostError, match="кодом 100"):
        run_autodesk_post_engine(
            engine, cps, "APT\n", tmp_path / "failed.nc",
        )

    def marker_run(command, **kwargs):
        Path(kwargs["cwd"], "job.nc").write_text("O1000\n", encoding="utf-8")
        Path(kwargs["cwd"], "post.log").write_text("! fatal post error\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("zentrix_cam.autodesk_post_engine.subprocess.run", marker_run)
    with pytest.raises(AutodeskPostError, match="сообщения об ошибках"):
        run_autodesk_post_engine(
            engine, cps, "APT\n", tmp_path / "marker.nc",
        )


def test_autodesk_runner_rejects_missing_output_wrong_extension_and_existing_file(
    tmp_path, monkeypatch
):
    engine, cps = write_fake_post_files(tmp_path)
    with pytest.raises(ValueError, match="расширение .nc"):
        run_autodesk_post_engine(
            engine, cps, "APT\n", tmp_path / "wrong.tap",
        )

    def missing_output(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr("zentrix_cam.autodesk_post_engine.subprocess.run", missing_output)
    with pytest.raises(AutodeskPostError, match="NC-файл не создан"):
        run_autodesk_post_engine(
            engine, cps, "APT\n", tmp_path / "missing.nc",
        )

    existing = tmp_path / "existing.nc"
    existing.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError, match="перезапись запрещена"):
        run_autodesk_post_engine(engine, cps, "APT\n", existing)


def test_autodesk_runner_times_out_without_emitting_output(tmp_path, monkeypatch):
    engine, cps = write_fake_post_files(tmp_path)

    def timeout_run(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs["timeout"])

    monkeypatch.setattr("zentrix_cam.autodesk_post_engine.subprocess.run", timeout_run)
    with pytest.raises(AutodeskPostError, match="тайм-аут"):
        run_autodesk_post_engine(
            engine, cps, "APT\n", tmp_path / "timeout.nc", timeout_seconds=30,
        )

def test_autodesk_runner_rejects_cps_file_changed_after_user_selection(tmp_path, monkeypatch):
    engine, cps = write_fake_post_files(tmp_path)
    with pytest.raises(ValueError, match="изменился после выбора"):
        run_autodesk_post_engine(
            engine,
            cps,
            "MODE/MILL\nFINI\n",
            tmp_path / "changed.nc",
            expected_cps_sha256="not-the-current-hash",
        )
