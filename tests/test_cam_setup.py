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
