"""Windows GUI startup probe used by the CI workflow to isolate native crashes."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


def run_import_probe():
    print("PROBE: importing pyvista", flush=True)
    import pyvista  # noqa: F401
    print("PROBE: importing vtk", flush=True)
    import vtk  # noqa: F401
    print("PROBE: importing PySide6", flush=True)
    from PySide6 import QtCore, QtWidgets  # noqa: F401
    print("PROBE: importing pyvistaqt", flush=True)
    from pyvistaqt import QtInteractor  # noqa: F401
    print("PROBE: importing ZENTRIX CAM main module", flush=True)
    from zentrix_cam.main import MainWindow  # noqa: F401
    print("PROBE: all application imports completed", flush=True)


def run_vtk_probe():
    import pyvista as pv

    print("PROBE: creating VTK sphere", flush=True)
    sphere = pv.Sphere()
    print(f"PROBE: VTK sphere created with {sphere.n_points} points", flush=True)


def run_qt_interactor_probe():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMainWindow
    from pyvistaqt import QtInteractor
    from zentrix_cam.viewport import has_usable_opengl

    print("PROBE: creating QApplication", flush=True)
    app = QApplication([])
    if not has_usable_opengl():
        print("PROBE: OpenGL 3.2 is unavailable; VTK interactor is safely skipped", flush=True)
        return
    print("PROBE: creating QMainWindow", flush=True)
    window = QMainWindow()
    window.resize(900, 600)
    print("PROBE: creating QtInteractor", flush=True)
    plotter = QtInteractor(window)
    print("PROBE: QtInteractor created", flush=True)
    window.setCentralWidget(plotter.interactor)
    window.show()
    print("PROBE: Qt window shown; running event loop", flush=True)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    print("PROBE: QtInteractor event loop completed", flush=True)
    plotter.close()


def run_main_window_probe():
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from zentrix_cam.main import MainWindow

    print("PROBE: creating QApplication for MainWindow", flush=True)
    app = QApplication([])
    print("PROBE: constructing MainWindow", flush=True)
    window = MainWindow()
    print("PROBE: MainWindow constructed", flush=True)
    window.show()
    print("PROBE: MainWindow shown; running event loop", flush=True)
    QTimer.singleShot(5000, app.quit)
    app.exec()
    print("PROBE: MainWindow event loop completed", flush=True)
    window.close()


if __name__ == "__main__":
    probes = {
        "imports": run_import_probe,
        "vtk": run_vtk_probe,
        "qt": run_qt_interactor_probe,
        "window": run_main_window_probe,
    }
    selected = sys.argv[1] if len(sys.argv) > 1 else ""
    if selected not in probes:
        raise SystemExit(f"Usage: {sys.argv[0]} <{'|'.join(probes)}>")
    probes[selected]()
