import numpy as np
import pyvista as pv
import pytest

from zentrix_cam.cam_setup import create_stock


def test_cylinder_stock_uses_actual_radial_envelope_not_xy_box_diagonal():
    model = pv.Cylinder(
        center=(5.0, -3.0, 20.0),
        direction=(0.0, 0.0, 1.0),
        radius=10.0,
        height=40.0,
        resolution=96,
    )

    stock = create_stock(model, kind="cylinder", allowance=2.0)

    assert stock.dimensions[0] == pytest.approx(24.0, abs=0.05)
    assert stock.dimensions[1] == pytest.approx(24.0, abs=0.05)
    assert stock.center == pytest.approx((5.0, -3.0, 20.0))


@pytest.mark.parametrize("allowance", [True, False, 10**400, float("inf"), float("nan"), "2"])
def test_create_stock_rejects_invalid_allowance(allowance):
    model = pv.Cube()
    with pytest.raises(ValueError, match="Припуск"):
        create_stock(model, allowance=allowance)


def test_create_stock_rejects_unknown_kind_before_geometry_work():
    with pytest.raises(ValueError, match="Неизвестный тип"):
        create_stock(pv.Cube(), kind="sphere")


def test_create_stock_rejects_overflowing_model_extent():
    class Model:
        n_points = 8
        bounds = (-1e308, 1e308, -1.0, 1.0, -1.0, 1.0)

    with pytest.raises(ValueError, match="числовой диапазон"):
        create_stock(Model())


def test_create_stock_rejects_non_numeric_bounds():
    class Model:
        n_points = 8
        bounds = (0, 1, 0, 1, 0, "bad")

    with pytest.raises(ValueError, match="габариты"):
        create_stock(Model())


def test_create_cylinder_stock_rejects_non_finite_model_points():
    class Model:
        n_points = 8
        bounds = (-1.0, 1.0, -1.0, 1.0, -1.0, 1.0)
        points = [(float("nan"), 0.0, 0.0)]

    with pytest.raises(ValueError, match="Координаты CAD-модели"):
        create_stock(Model(), kind="cylinder")


def test_get_wcs_origin_rejects_corrupted_stock_bounds():
    from dataclasses import replace
    from zentrix_cam.cam_setup import get_wcs_origin

    stock = create_stock(pv.Cube())
    corrupted = replace(stock, bounds=(0.0, float("inf"), 0.0, 1.0, 0.0, 1.0))
    with pytest.raises(ValueError, match="Габариты заготовки"):
        get_wcs_origin(corrupted)


@pytest.mark.parametrize("dtype", [np.float32, np.float64, np.int32, np.int64])
def test_create_cylinder_stock_accepts_numpy_point_scalars(dtype):
    model = pv.Cylinder(
        center=(5.0, -3.0, 20.0), direction=(0.0, 0.0, 1.0),
        radius=10.0, height=40.0, resolution=32,
    )
    model.points = model.points.astype(dtype)
    stock = create_stock(model, kind="cylinder", allowance=2.0)
    assert stock.dimensions[0] == pytest.approx(24.0, abs=0.1)
