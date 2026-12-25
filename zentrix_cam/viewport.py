"""Safe PyVista viewport creation with a graceful no-OpenGL fallback."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QOpenGLContext, QSurfaceFormat
from PySide6.QtWidgets import QLabel
from pyvistaqt import QtInteractor


class UnavailablePlotter:
    """No-op plotter that keeps the CAM workspace usable without OpenGL."""

    def __init__(self, parent=None):
        self.interactor = QLabel(
            "3D-просмотр недоступен\n"
            "Для отображения модели требуется видеодрайвер с OpenGL 3.2 или выше.\n"
            "Операции CAM и формирование NC-кода остаются доступны."
        )
        self.interactor.setParent(parent)
        self.interactor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.interactor.setWordWrap(True)
        self.interactor.setObjectName("viewportUnavailable")
        self.available = False

    def set_background(self, *_args, **_kwargs):
        return None

    def clear(self):
        return None

    def add_mesh(self, *_args, **_kwargs):
        return None

    def reset_camera(self):
        return None

    def close(self):
        self.interactor.close()
        return None


def has_usable_opengl():
    """Return whether Qt can create the OpenGL 3.2 context required by VTK."""
    try:
        surface_format = QSurfaceFormat()
        surface_format.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
        surface_format.setVersion(3, 2)
        surface_format.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)

        context = QOpenGLContext()
        context.setFormat(surface_format)
        if not context.create() or not context.isValid():
            return False

        actual_format = context.format()
        version = (actual_format.majorVersion(), actual_format.minorVersion())
        return version >= (3, 2)
    except Exception:
        return False


def create_plotter(parent=None, opengl_available=None):
    """Create the VTK plotter only when a compatible OpenGL context exists."""
    if opengl_available is None:
        opengl_available = has_usable_opengl()

    if not opengl_available:
        return UnavailablePlotter(parent)

    plotter = QtInteractor(parent)
    plotter.available = True
    return plotter
