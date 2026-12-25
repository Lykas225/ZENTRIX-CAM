from PySide6.QtWidgets import QApplication, QLabel, QWidget

from zentrix_cam.viewport import create_plotter


def test_create_plotter_uses_safe_placeholder_without_opengl():
    app = QApplication.instance() or QApplication([])
    parent = QWidget()

    plotter = create_plotter(parent, opengl_available=False)

    assert isinstance(plotter.interactor, QLabel)
    assert "OpenGL" in plotter.interactor.text()
    assert plotter.add_mesh(object()) is None
    assert plotter.clear() is None
    assert plotter.reset_camera() is None
    assert plotter.close() is None

    parent.close()
    app.processEvents()
