import numpy as np
import pyvista as pv
import pytest

from zentrix_cam.cad_import import _validate_surface_mesh, load_cad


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
