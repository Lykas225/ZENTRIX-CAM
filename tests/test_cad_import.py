import numpy as np
import pyvista as pv
import pytest

from zentrix_cam.cad_import import (
    _validate_surface_mesh,
    cad_scale_to_mm,
    cad_units_are_embedded,
    load_cad,
)


def _triangle_mesh(points):
    return pv.PolyData(
        np.asarray(points, dtype=float),
        np.asarray([3, 0, 1, 2], dtype=np.int64),
    )


def test_stl_import_returns_validated_triangular_surface(tmp_path):
    source = tmp_path / "valid.stl"
    pv.Cube().triangulate().save(source)

    mesh = load_cad(str(source))

    assert mesh.n_points >= 8
    assert mesh.n_cells >= 12
    assert mesh.is_all_triangles
    assert np.isfinite(mesh.points).all()


def test_surface_validation_rejects_non_finite_coordinates():
    mesh = _triangle_mesh(((0, 0, 0), (1, 0, 0), (0, float("nan"), 1)))

    with pytest.raises(RuntimeError, match="некорректные или бесконечные координаты"):
        _validate_surface_mesh(mesh, "bad.stl")


def test_surface_validation_rejects_degenerate_triangles():
    mesh = _triangle_mesh(((0, 0, 0), (1, 0, 0), (2, 0, 0)))

    with pytest.raises(RuntimeError, match="вырожденные"):
        _validate_surface_mesh(mesh, "flat.stl")


def test_surface_validation_rejects_empty_surface():
    with pytest.raises(RuntimeError, match="не найдена поверхность"):
        _validate_surface_mesh(pv.PolyData(), "empty.stl")


@pytest.mark.parametrize("suffix", [".ipt", ".iam"])
def test_inventor_import_converts_to_temporary_step_and_cleans_up(monkeypatch, tmp_path, suffix):
    source = tmp_path / f"part{suffix}"
    source.write_bytes(b"Inventor source placeholder")
    expected_mesh = pv.Cube().triangulate()
    observed = {}

    def fake_convert_inventor_to_step(source_path, target_path):
        assert source_path == source
        target_path.write_text("temporary STEP")
        observed["step_path"] = target_path
        return target_path

    def fake_read_ocp_shape(step_path, kind):
        assert kind == "step"
        assert step_path.is_file()
        assert step_path.read_text() == "temporary STEP"
        observed["shape_read"] = True
        return object()

    def fake_shape_to_mesh(shape):
        assert observed["shape_read"]
        return expected_mesh

    monkeypatch.setattr(
        "zentrix_cam.cad_import.convert_inventor_to_step", fake_convert_inventor_to_step
    )
    monkeypatch.setattr(
        "zentrix_cam.cad_import._read_ocp_shape", fake_read_ocp_shape
    )
    monkeypatch.setattr(
        "zentrix_cam.cad_import._shape_to_mesh", fake_shape_to_mesh
    )

    result = load_cad(str(source))

    assert result is expected_mesh
    assert observed["step_path"].name == "part.step"
    assert not observed["step_path"].exists()



@pytest.mark.parametrize(
    "suffix",
    [".step", ".stp", ".iges", ".igs", ".ipt", ".iam"],
)
def test_unit_aware_cad_formats_do_not_get_scaled_twice(suffix):
    source = f"part{suffix}"

    assert cad_units_are_embedded(source)
    assert cad_scale_to_mm(source, "mm") == 1.0
    assert cad_scale_to_mm(source, "inch") == 1.0


def test_stl_uses_the_user_selected_unit_scale():
    assert not cad_units_are_embedded("part.stl")
    assert cad_scale_to_mm("part.stl", "mm") == 1.0
    assert cad_scale_to_mm("part.stl", "inch") == 25.4


def test_cad_scale_rejects_unknown_units_and_extensions():
    with pytest.raises(ValueError, match="mm или inch"):
        cad_scale_to_mm("part.stl", "cm")
    with pytest.raises(ValueError, match="не поддерживается"):
        cad_scale_to_mm("part.dwg", "mm")


def test_step_reader_normalizes_inch_source_to_millimeters(tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    source = tmp_path / "inch-part.step"
    previous_unit = Interface_Static.CVal_s("write.step.unit")
    try:
        Interface_Static.SetCVal_s("write.step.unit", "INCH")
        writer = STEPControl_Writer()
        shape = BRepPrimAPI_MakeBox(25.4, 50.8, 76.2).Shape()
        assert writer.Transfer(shape, STEPControl_AsIs).name == "IFSelect_RetDone"
        assert writer.Write(str(source)).name == "IFSelect_RetDone"
    finally:
        Interface_Static.SetCVal_s("write.step.unit", previous_unit or "MM")

    mesh = load_cad(str(source))
    extents = (
        mesh.bounds[1] - mesh.bounds[0],
        mesh.bounds[3] - mesh.bounds[2],
        mesh.bounds[5] - mesh.bounds[4],
    )
    assert extents == pytest.approx((25.4, 50.8, 76.2), abs=0.01)


def test_iges_reader_normalizes_inch_source_to_millimeters(tmp_path):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.IGESControl import IGESControl_Writer

    source = tmp_path / "inch-part.igs"
    writer = IGESControl_Writer("INCH", 0)
    shape = BRepPrimAPI_MakeBox(25.4, 50.8, 76.2).Shape()
    assert writer.AddShape(shape)
    assert writer.Write(str(source))

    mesh = load_cad(str(source))
    extents = (
        mesh.bounds[1] - mesh.bounds[0],
        mesh.bounds[3] - mesh.bounds[2],
        mesh.bounds[5] - mesh.bounds[4],
    )
    assert extents == pytest.approx((25.4, 50.8, 76.2), abs=0.01)



def test_freecad_bridge_is_used_only_for_configured_ipt(monkeypatch, tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source placeholder")
    executable = tmp_path / "FreeCAD.exe"
    executable.write_bytes(b"exe")
    addon = tmp_path / "InventorLoader"
    addon.mkdir()
    for name in ("importerIL.py", "Import_IPT.py", "importerUtils.py"):
        (addon / name).write_text("# test addon", encoding="utf-8")

    expected_mesh = pv.Cube().triangulate()
    observed = {}

    def fake_freecad_convert(source_path, target_path, **options):
        observed["source"] = source_path
        observed["options"] = options
        target_path.write_text("temporary STEP", encoding="utf-8")
        return target_path

    def fake_read_ocp_shape(step_path, kind):
        assert kind == "step"
        assert step_path.read_text(encoding="utf-8") == "temporary STEP"
        return object()

    monkeypatch.setattr(
        "zentrix_cam.cad_import.convert_ipt_to_step_with_freecad", fake_freecad_convert
    )
    monkeypatch.setattr("zentrix_cam.cad_import._read_ocp_shape", fake_read_ocp_shape)
    monkeypatch.setattr(
        "zentrix_cam.cad_import._shape_to_mesh", lambda _shape: expected_mesh
    )

    result = load_cad(
        str(source),
        freecad_executable=executable,
        inventor_loader_dir=addon,
    )

    assert result is expected_mesh
    assert observed["source"] == source
    assert observed["options"] == {
        "freecad_executable": executable,
        "inventor_loader_dir": addon,
    }


def test_freecad_bridge_rejects_partial_configuration_for_ipt(tmp_path):
    source = tmp_path / "part.ipt"
    source.write_bytes(b"Inventor source placeholder")
    with pytest.raises(ValueError, match="FreeCAD.exe"):
        load_cad(str(source), freecad_executable=tmp_path / "FreeCAD.exe")


def test_freecad_bridge_configuration_requires_external_addon_files(tmp_path):
    from zentrix_cam.freecad_bridge import validate_freecad_bridge_configuration

    executable = tmp_path / "FreeCAD.exe"
    executable.write_bytes(b"exe")
    addon = tmp_path / "InventorLoader"
    addon.mkdir()
    with pytest.raises(ValueError, match="InventorLoader"):
        validate_freecad_bridge_configuration(executable, addon)


def test_freecad_bridge_macro_uses_step_strategy_without_bundling_addon_source():
    from zentrix_cam.freecad_bridge import _macro_source

    macro = _macro_source()
    assert "importerUtils.STRATEGY_STEP" in macro
    assert "importerUtils.chooseImportStrategy = lambda" in macro
    assert "Import_IPT.chooseImportStrategy = lambda" in macro
    assert "importerIL.open" in macro
    assert macro.index("importerUtils.chooseImportStrategy = lambda") < macro.index("import Import_IPT")
    assert macro.index("importerUtils.setStrategy") < macro.index("import Import_IPT")
    assert "Part.export" in macro
    assert "Part.export" in macro


def test_iam_never_uses_optional_freecad_ipt_bridge(monkeypatch, tmp_path):
    source = tmp_path / "assembly.iam"
    source.write_bytes(b"Inventor assembly placeholder")
    executable = tmp_path / "FreeCAD.exe"
    addon = tmp_path / "InventorLoader"
    expected_mesh = pv.Cube().triangulate()
    observed = {}

    def fake_inventor_convert(source_path, target_path):
        observed["source"] = source_path
        target_path.write_text("temporary STEP", encoding="utf-8")
        return target_path

    def unexpected_freecad_convert(*_args, **_kwargs):
        pytest.fail("The optional FreeCAD bridge must remain IPT-only.")

    def fake_read_ocp_shape(step_path, kind):
        assert kind == "step"
        assert step_path.read_text(encoding="utf-8") == "temporary STEP"
        return object()

    monkeypatch.setattr(
        "zentrix_cam.cad_import.convert_inventor_to_step", fake_inventor_convert
    )
    monkeypatch.setattr(
        "zentrix_cam.cad_import.convert_ipt_to_step_with_freecad",
        unexpected_freecad_convert,
    )
    monkeypatch.setattr("zentrix_cam.cad_import._read_ocp_shape", fake_read_ocp_shape)
    monkeypatch.setattr(
        "zentrix_cam.cad_import._shape_to_mesh", lambda _shape: expected_mesh
    )

    result = load_cad(
        str(source),
        freecad_executable=executable,
        inventor_loader_dir=addon,
    )

    assert result is expected_mesh
    assert observed["source"] == source
