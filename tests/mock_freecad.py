"""Realistic in-memory mock FreeCAD / Part / Sketcher / Mesh / FreeCADGui modules for testing."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class MockVector:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    def __repr__(self) -> str:
        return f"Vector({self.x}, {self.y}, {self.z})"


class MockRotation:
    def __init__(self, *args: Any) -> None:
        self.args = args

    def multiply(self, other: "MockRotation") -> "MockRotation":
        return MockRotation(("mul", self.args, other.args))


class MockPlacement:
    def __init__(
        self,
        base: MockVector | None = None,
        rotation: MockRotation | None = None,
        center: MockVector | None = None,
    ) -> None:
        self.Base = base or MockVector()
        self.Rotation = rotation or MockRotation()
        self.Center = center

    def multiply(self, other: "MockPlacement") -> "MockPlacement":
        return MockPlacement(
            MockVector(
                self.Base.x + other.Base.x,
                self.Base.y + other.Base.y,
                self.Base.z + other.Base.z,
            ),
            self.Rotation,
        )


class MockMatrix:
    def __init__(self) -> None:
        self.scale_factors = (1.0, 1.0, 1.0)

    def scale(self, sx: float, sy: float, sz: float) -> None:
        self.scale_factors = (sx, sy, sz)


class MockBoundBox:
    def __init__(
        self,
        xmin: float = 0.0,
        ymin: float = 0.0,
        zmin: float = 0.0,
        xmax: float = 10.0,
        ymax: float = 10.0,
        zmax: float = 10.0,
    ) -> None:
        self.XMin, self.YMin, self.ZMin = xmin, ymin, zmin
        self.XMax, self.YMax, self.ZMax = xmax, ymax, zmax
        self.XLength = xmax - xmin
        self.YLength = ymax - ymin
        self.ZLength = zmax - zmin


class MockEdge:
    def __init__(self, p1: MockVector, p2: MockVector) -> None:
        self.p1, self.p2 = p1, p2
        self.Vertexes = [type("V", (), {"Point": p1})(), type("V", (), {"Point": p2})()]

    def discretize(self, Number: int = 10) -> list[MockVector]:
        return [self.p1, self.p2]


class MockShape:
    def __init__(self, lx: float = 10.0, ly: float = 10.0, lz: float = 10.0) -> None:
        self.lx, self.ly, self.lz = lx, ly, lz
        self.BoundBox = MockBoundBox(0.0, 0.0, 0.0, lx, ly, lz)
        self.Volume = lx * ly * lz
        self.Area = 2 * (lx * ly + lx * lz + ly * lz)
        self.CenterOfMass = MockVector(lx / 2.0, ly / 2.0, lz / 2.0)
        self.Solids = [self]
        self.Shells = [self]
        self.Faces = [f"F{i}" for i in range(6)]
        self.Edges = [
            MockEdge(MockVector(0, 0, 0), MockVector(lx, 0, 0)),
            MockEdge(MockVector(lx, 0, 0), MockVector(lx, ly, 0)),
            MockEdge(MockVector(lx, ly, 0), MockVector(0, ly, 0)),
            MockEdge(MockVector(0, ly, 0), MockVector(0, 0, 0)),
            MockEdge(MockVector(0, 0, lz), MockVector(lx, 0, lz)),
            MockEdge(MockVector(lx, 0, lz), MockVector(lx, ly, lz)),
            MockEdge(MockVector(lx, ly, lz), MockVector(0, ly, lz)),
            MockEdge(MockVector(0, ly, lz), MockVector(0, 0, lz)),
            MockEdge(MockVector(0, 0, 0), MockVector(0, 0, lz)),
            MockEdge(MockVector(lx, 0, 0), MockVector(lx, 0, lz)),
            MockEdge(MockVector(lx, ly, 0), MockVector(lx, ly, lz)),
            MockEdge(MockVector(0, ly, 0), MockVector(0, ly, lz)),
        ]
        self.Vertexes = [MockVector() for _ in range(8)]

    def isNull(self) -> bool:
        return False

    def isValid(self) -> bool:
        return True

    def copy(self) -> "MockShape":
        return MockShape(self.lx, self.ly, self.lz)

    def section(self, other: "MockShape") -> "MockShape":
        return MockShape(min(self.lx, other.lx), min(self.ly, other.ly), 0.0)

    def transformGeometry(self, mat: MockMatrix) -> "MockShape":
        sx, sy, sz = mat.scale_factors
        return MockShape(self.lx * sx, self.ly * sy, self.lz * sz)

    def mirror(self, _base: MockVector, _normal: MockVector) -> "MockShape":
        return self.copy()

    def distToShape(self, other: "MockShape") -> tuple[float, list[Any], list[Any]]:
        d = math.dist(
            (self.CenterOfMass.x, self.CenterOfMass.y, self.CenterOfMass.z),
            (other.CenterOfMass.x, other.CenterOfMass.y, other.CenterOfMass.z),
        )
        return (d, [(self.CenterOfMass, other.CenterOfMass)], [])

    def exportBrep(self, path: str) -> None:
        Path(path).write_text("BREP_DATA", encoding="utf-8")

    def read(self, path: str) -> None:
        self.read_from = path


class MockViewObject:
    def __init__(self) -> None:
        self.Visibility = True
        self.ShapeColor = (0.8, 0.8, 0.8)
        self.Transparency = 0


class MockObject:
    def __init__(self, type_id: str, name: str, doc: "MockDocument") -> None:
        self.TypeId = type_id
        self.Name = name
        self.Label = name
        self._doc = doc
        self.Placement = MockPlacement()
        self.ViewObject = MockViewObject()
        self.Group: list[MockObject] = []
        self.Geometry: list[Any] = []
        self.Constraints: list[Any] = []
        self.Length = 10.0
        self.Width = 10.0
        self.Height = 10.0
        self.Shape = MockShape(10.0, 10.0, 10.0)

        if type_id == "PartDesign::Body":
            self.Origin = type(
                "Origin",
                (),
                {
                    "OriginFeatures": [
                        type("OF", (), {"Role": "XY_Plane", "Name": "XY_Plane"})(),
                        type("OF", (), {"Role": "XZ_Plane", "Name": "XZ_Plane"})(),
                        type("OF", (), {"Role": "YZ_Plane", "Name": "YZ_Plane"})(),
                        type("OF", (), {"Role": "X_Axis", "Name": "X_Axis"})(),
                        type("OF", (), {"Role": "Y_Axis", "Name": "Y_Axis"})(),
                        type("OF", (), {"Role": "Z_Axis", "Name": "Z_Axis"})(),
                    ]
                },
            )()

    def newObject(self, type_id: str, name: str) -> "MockObject":
        obj = self._doc.addObject(type_id, name)
        self.Group.append(obj)
        return obj

    def addObject(self, obj: "MockObject") -> None:
        if obj not in self.Group:
            self.Group.append(obj)

    def addGeometry(self, geom: Any, construction: bool = False) -> int:
        self.Geometry.append((geom, construction))
        return len(self.Geometry) - 1

    def addConstraint(self, constraint: Any) -> int:
        self.Constraints.append(constraint)
        return len(self.Constraints) - 1

    @property
    def GeometryCount(self) -> int:
        return len(self.Geometry)

    @property
    def ConstraintCount(self) -> int:
        return len(self.Constraints)

    @property
    def FullyConstrained(self) -> bool:
        return len(self.Constraints) >= len(self.Geometry) and len(self.Geometry) > 0


class MockDocument:
    def __init__(self, name: str) -> None:
        self.Name = name
        self.Label = name
        self.FileName = ""
        self.Objects: list[MockObject] = []
        self.undo_count = 0
        self.redo_count = 0

    def addObject(self, type_id: str, name: str) -> MockObject:
        unique = name
        idx = 1
        existing = {o.Name for o in self.Objects}
        while unique in existing:
            unique = f"{name}{idx:03d}"
            idx += 1
        obj = MockObject(type_id, unique, self)
        self.Objects.append(obj)
        return obj

    def getObject(self, name: str) -> MockObject | None:
        for obj in self.Objects:
            if obj.Name == name:
                return obj
        return None

    def removeObject(self, name: str) -> None:
        self.Objects = [o for o in self.Objects if o.Name != name]

    def recompute(self) -> None:
        for obj in self.Objects:
            if obj.TypeId == "Part::Box":
                obj.Shape = MockShape(float(obj.Length), float(obj.Width), float(obj.Height))

    def save(self) -> None:
        if not self.FileName:
            raise RuntimeError("No filename set")
        Path(self.FileName).write_text("FCSTD", encoding="utf-8")

    def saveAs(self, filename: str) -> None:
        self.FileName = filename
        Path(filename).write_text("FCSTD", encoding="utf-8")

    def undo(self) -> None:
        self.undo_count += 1

    def redo(self) -> None:
        self.redo_count += 1


class MockFreeCAD:
    Vector = MockVector
    Rotation = MockRotation
    Placement = MockPlacement
    Matrix = MockMatrix

    def __init__(self) -> None:
        self._docs: dict[str, MockDocument] = {}
        self.ActiveDocument: MockDocument | None = None

    def Version(self) -> list[str]:
        return ["1", "0", "0"]

    def newDocument(self, name: str = "Unnamed") -> MockDocument:
        doc = MockDocument(name)
        self._docs[name] = doc
        self.ActiveDocument = doc
        return doc

    def openDocument(self, filename: str) -> MockDocument:
        name = Path(filename).stem or "Opened"
        doc = MockDocument(name)
        doc.FileName = filename
        self._docs[name] = doc
        self.ActiveDocument = doc
        return doc

    def closeDocument(self, name: str) -> None:
        self._docs.pop(name, None)
        if self.ActiveDocument and self.ActiveDocument.Name == name:
            self.ActiveDocument = next(iter(self._docs.values()), None)

    def listDocuments(self) -> dict[str, MockDocument]:
        return dict(self._docs)

    def setActiveDocument(self, name: str) -> MockDocument:
        doc = self._docs[name]
        self.ActiveDocument = doc
        return doc


class MockPart:
    Shape = MockShape

    class LineSegment:
        def __init__(self, p1: Any, p2: Any) -> None:
            self.p1, self.p2 = p1, p2

    class Circle:
        def __init__(self, center: Any, normal: Any, radius: float) -> None:
            self.center, self.normal, self.radius = center, normal, radius

    class ArcOfCircle:
        def __init__(self, circle: Any, start: float, end: float) -> None:
            self.circle, self.start, self.end = circle, start, end

    @staticmethod
    def export(objects: list[Any], path: str) -> None:
        Path(path).write_text("STEP:" + ",".join(o.Name for o in objects), encoding="utf-8")

    @staticmethod
    def makeCompound(shapes: list[Any]) -> MockShape:
        return shapes[0]


class MockSketcher:
    class Constraint:
        def __init__(self, kind: str, *args: Any) -> None:
            self.kind = kind
            self.args = args


class MockCameraNode:
    def __init__(self) -> None:
        self.scale_history: list[float] = []

    def scaleHeight(self, factor: float) -> None:
        self.scale_history.append(factor)


class MockActiveView:
    def __init__(self) -> None:
        self.cam = MockCameraNode()
        self.fit_called = False

    def fitAll(self) -> None:
        self.fit_called = True

    def getCameraNode(self) -> MockCameraNode:
        return self.cam

    def saveImage(self, path: str, width: int, height: int, background: str) -> None:
        # Minimal valid 1x1 PNG bytes
        png = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
            b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        Path(path).write_bytes(png)


class MockSelection:
    def __init__(self) -> None:
        self.items: list[Any] = []

    def clearSelection(self) -> None:
        self.items.clear()

    def addSelection(self, obj: Any) -> None:
        self.items.append(
            type(
                "SelEx",
                (),
                {"DocumentName": "Doc", "ObjectName": obj.Name, "SubElementNames": ("Edge1", "Edge2")},
            )()
        )

    def getSelectionEx(self) -> list[Any]:
        return list(self.items)


class MockFreeCADGui:
    def __init__(self) -> None:
        self.view = MockActiveView()
        self.ActiveDocument = type("GuiDoc", (), {"ActiveView": self.view})()
        self.Selection = MockSelection()
        self.commands: list[str] = []
        self.workbenches: list[str] = []

    def runCommand(self, cmd: str, _idx: int = 0) -> None:
        self.commands.append(cmd)

    def activateWorkbench(self, name: str) -> None:
        self.workbenches.append(name)
