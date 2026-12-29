from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyvista as pv

from zentrix_cam.inventor_bridge import convert_inventor_to_step
from zentrix_cam.freecad_bridge import convert_ipt_to_step_with_freecad


CAD_FORMATS_WITH_EMBEDDED_UNITS = frozenset({
    ".step", ".stp", ".iges", ".igs", ".ipt", ".iam",
})


def cad_units_are_embedded(filename: str) -> bool:
    """Return whether the CAD exchange format carries units that OCCT normalizes to mm."""
    return Path(filename).suffix.casefold() in CAD_FORMATS_WITH_EMBEDDED_UNITS


def cad_scale_to_mm(filename: str, source_units: str) -> float:
    """Return the additional scale needed after CAD import to obtain millimeters.

    STEP and IGES readers convert their declared source units into the Open CASCADE
    system unit (millimeters). Inventor IPT/IAM files pass through that same STEP
    route. STL does not declare units, so its scale remains a user choice.
    """
    if source_units not in {"mm", "inch"}:
        raise ValueError("Единицы исходной CAD-модели должны быть mm или inch.")
    suffix = Path(filename).suffix.casefold()
    if cad_units_are_embedded(filename):
        return 1.0
    if suffix == ".stl":
        return 25.4 if source_units == "inch" else 1.0
    raise ValueError(f"Формат {suffix} не поддерживается.")


def _validate_surface_mesh(mesh: pv.DataSet, source: str) -> pv.PolyData:
    """Return a finite, non-degenerate triangular surface suitable for CAM."""
    if mesh is None or mesh.n_points < 3 or mesh.n_cells < 1:
        raise RuntimeError(f"В файле {source} не найдена поверхность для обработки.")

    points = np.asarray(mesh.points, dtype=float)
    if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
        raise RuntimeError(f"Файл {source} содержит некорректные или бесконечные координаты.")

    with np.errstate(over="ignore", invalid="ignore"):
        extents = np.ptp(points, axis=0)
    if not np.isfinite(extents).all() or not np.any(extents > 0):
        raise RuntimeError(f"Файл {source} содержит некорректные габариты модели.")

    surface = mesh.extract_surface().triangulate()
    if surface.n_points < 3 or surface.n_cells < 1:
        raise RuntimeError(f"В файле {source} нет треугольных граней для обработки.")

    faces = np.asarray(surface.faces, dtype=np.int64)
    if faces.size == 0 or faces.size % 4:
        raise RuntimeError(f"Файл {source} содержит некорректную структуру полигонов.")

    triangles = faces.reshape((-1, 4))
    if not np.all(triangles[:, 0] == 3):
        raise RuntimeError(f"Не удалось триангулировать поверхность файла {source}.")

    triangle_points = np.asarray(surface.points, dtype=float)[triangles[:, 1:]]
    if not np.isfinite(triangle_points).all():
        raise RuntimeError(f"Файл {source} содержит некорректные координаты граней.")

    with np.errstate(over="ignore", invalid="ignore"):
        cross = np.cross(
            triangle_points[:, 1] - triangle_points[:, 0],
            triangle_points[:, 2] - triangle_points[:, 0],
        )
        doubled_areas = np.sqrt(np.sum(cross * cross, axis=1))
        scale = float(np.max(extents))
        minimum_area_measure = scale * scale * np.finfo(float).eps * 32.0

    if (
        not np.isfinite(doubled_areas).all()
        or not np.isfinite(minimum_area_measure)
        or np.any(doubled_areas <= minimum_area_measure)
    ):
        raise RuntimeError(
            f"Файл {source} содержит вырожденные или слишком малые грани. "
            "Проверьте исходную CAD-геометрию."
        )

    return surface


def _read_ocp_shape(filename: str, kind: str):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IGESControl import IGESControl_Reader

    reader = STEPControl_Reader() if kind == "step" else IGESControl_Reader()
    status = reader.ReadFile(str(filename))
    if status != IFSelect_RetDone:
        raise RuntimeError(f"Open CASCADE не смог прочитать файл: {filename}")
    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise RuntimeError("В CAD-файле не найдена геометрия.")
    return shape


def _shape_to_mesh(shape):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRep import BRep_Tool
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.TopLoc import TopLoc_Location

    mesher = BRepMesh_IncrementalMesh(shape, 0.2, False, 0.35, True)
    mesher.Perform()
    if not mesher.IsDone():
        raise RuntimeError("Open CASCADE не смог триангулировать CAD-геометрию.")

    points, faces = [], []
    offset = 0
    explorer = TopExp_Explorer(shape, TopAbs_FACE)

    while explorer.More():
        face = TopoDS.Face_s(explorer.Current())
        location = TopLoc_Location()
        triangulation = BRep_Tool.Triangulation_s(face, location)

        if triangulation is not None:
            transform = location.Transformation()
            local_points = []
            for index in range(1, triangulation.NbNodes() + 1):
                point = triangulation.Node(index).Transformed(transform)
                local_points.append((point.X(), point.Y(), point.Z()))

            points.extend(local_points)
            for index in range(1, triangulation.NbTriangles() + 1):
                triangle = triangulation.Triangle(index)
                a, b, c = triangle.Get()
                faces.extend([3, offset + a - 1, offset + b - 1, offset + c - 1])
            offset += len(local_points)

        explorer.Next()

    if not points or not faces:
        raise RuntimeError("Не удалось построить сетку для отображения модели.")

    mesh = pv.PolyData(
        np.asarray(points, dtype=float),
        np.asarray(faces, dtype=np.int64),
    )
    return _validate_surface_mesh(mesh, "CAD-модели")


def load_cad(
    filename: str,
    *,
    freecad_executable: str | Path | None = None,
    inventor_loader_dir: str | Path | None = None,
) -> pv.PolyData:
    path = Path(filename)
    suffix = path.suffix.lower()

    if suffix == ".stl":
        return _validate_surface_mesh(pv.read(str(path)), path.name)

    if suffix in (".step", ".stp"):
        shape = _read_ocp_shape(path, "step")
    elif suffix in (".iges", ".igs"):
        shape = _read_ocp_shape(path, "iges")
    elif suffix in {".ipt", ".iam"}:
        # FreeCAD InventorLoader is an optional IPT-only route. IAM assemblies
        # remain on the existing Autodesk Inventor COM path.
        with TemporaryDirectory(prefix="zentrix_inventor_") as temp_dir:
            step_path = Path(temp_dir) / f"{path.stem}.step"
            if suffix == ".ipt" and (freecad_executable or inventor_loader_dir):
                if not freecad_executable or not inventor_loader_dir:
                    raise ValueError(
                        "Для импорта IPT через FreeCAD укажите и FreeCAD.exe, и каталог InventorLoader."
                    )
                convert_ipt_to_step_with_freecad(
                    path, step_path,
                    freecad_executable=freecad_executable,
                    inventor_loader_dir=inventor_loader_dir,
                )
            else:
                convert_inventor_to_step(path, step_path)
            shape = _read_ocp_shape(step_path, "step")
            return _shape_to_mesh(shape)
    else:
        raise ValueError(f"Формат {suffix} не поддерживается.")

    return _shape_to_mesh(shape)
