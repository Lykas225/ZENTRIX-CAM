from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pyvista as pv

from zentrix_cam.inventor_bridge import convert_ipt_to_step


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

    return pv.PolyData(
        np.asarray(points, dtype=float),
        np.asarray(faces, dtype=np.int64)
    )


def load_cad(filename: str) -> pv.PolyData:
    path = Path(filename)
    suffix = path.suffix.lower()

    if suffix == ".stl":
        mesh = pv.read(str(path))
        if mesh.n_points == 0:
            raise RuntimeError("STL пуст или повреждён.")
        return mesh

    if suffix in (".step", ".stp"):
        shape = _read_ocp_shape(path, "step")
    elif suffix in (".iges", ".igs"):
        shape = _read_ocp_shape(path, "iges")
    elif suffix == ".ipt":
        # Convert IPT to a temporary STEP file using the local Inventor API.
        # The temporary conversion is deleted after the shape has been read.
        with TemporaryDirectory(prefix="zentrix_ipt_") as temp_dir:
            step_path = Path(temp_dir) / f"{path.stem}.step"
            convert_ipt_to_step(path, step_path)
            shape = _read_ocp_shape(step_path, "step")
            return _shape_to_mesh(shape)
    else:
        raise ValueError(f"Формат {suffix} не поддерживается.")

    return _shape_to_mesh(shape)
