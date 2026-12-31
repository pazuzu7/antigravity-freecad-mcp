"""Real subprocess tests for HeadlessBackend + headless_worker.py with mock FreeCAD."""

from __future__ import annotations

import os
import signal
import sys
from pathlib import Path

from freecad_mcp.backends import HeadlessBackend
from freecad_mcp.config import ServerConfig


def _create_fake_freecad_site(tmp_path: Path) -> Path:
    site = tmp_path / "fake_site"
    site.mkdir(parents=True, exist_ok=True)
    tests_dir = Path(__file__).resolve().parent

    # Emit noisy startup banner to stdout (just like real freecadcmd!)
    (site / "FreeCAD.py").write_text(
        f"""
import sys
sys.path.insert(0, {str(tests_dir)!r})
from mock_freecad import MockFreeCAD

print("FreeCAD 1.0.0, Libs: 1.0.0R39109 (Git)")
print("(c) 2001-2026 FreeCAD contributors")
sys.stdout.flush()

_instance = MockFreeCAD()
Vector = _instance.Vector
Rotation = _instance.Rotation
Placement = _instance.Placement
Matrix = _instance.Matrix

def __getattr__(name):
    return getattr(_instance, name)

def Version():
    return _instance.Version()

def newDocument(name="Unnamed"):
    doc = _instance.newDocument(name)
    global ActiveDocument
    ActiveDocument = _instance.ActiveDocument
    return doc

def openDocument(filename):
    doc = _instance.openDocument(filename)
    global ActiveDocument
    ActiveDocument = _instance.ActiveDocument
    return doc

def closeDocument(name):
    _instance.closeDocument(name)
    global ActiveDocument
    ActiveDocument = _instance.ActiveDocument

def listDocuments():
    return _instance.listDocuments()

def setActiveDocument(name):
    doc = _instance.setActiveDocument(name)
    global ActiveDocument
    ActiveDocument = _instance.ActiveDocument
    return doc

ActiveDocument = None
""",
        encoding="utf-8",
    )

    (site / "Part.py").write_text(
        f"""
import sys
sys.path.insert(0, {str(tests_dir)!r})
from mock_freecad import MockPart
Shape = MockPart.Shape
LineSegment = MockPart.LineSegment
Circle = MockPart.Circle
ArcOfCircle = MockPart.ArcOfCircle
export = MockPart.export
makeCompound = MockPart.makeCompound
""",
        encoding="utf-8",
    )

    (site / "Sketcher.py").write_text(
        f"""
import sys
sys.path.insert(0, {str(tests_dir)!r})
from mock_freecad import MockSketcher
Constraint = MockSketcher.Constraint
""",
        encoding="utf-8",
    )
    return site


async def test_headless_worker_stateful_and_crash_recovery(tmp_path: Path) -> None:
    site = _create_fake_freecad_site(tmp_path)
    existing_pp = os.environ.get("PYTHONPATH", "")
    pp = str(site) if not existing_pp else f"{site}{os.pathsep}{existing_pp}"

    cfg = ServerConfig(mode="headless", freecad_cmd=sys.executable, timeout=15.0)
    backend = HeadlessBackend(cfg, extra_env={"PYTHONPATH": pp}, startup_timeout=15.0)

    try:
        ping = await backend.execute("ping", {})
        assert ping.ok is True
        assert ping.result["alive"] is True
        assert ping.result["gui_available"] is False
        assert ping.result["freecad_version"] == "1.0.0"

        # Stateful multi-step workflow in same persistent process
        doc_resp = await backend.execute(
            "document_operations", {"operation": "create", "document_name": "BracketDoc"}
        )
        assert doc_resp.ok is True
        assert doc_resp.result["document_name"] == "BracketDoc"

        box_resp = await backend.execute(
            "part_operations",
            {"operation": "box", "name": "Plate", "length": 40, "width": 20, "height": 5},
        )
        assert box_resp.ok is True
        assert box_resp.result["object_name"] == "Plate"

        vol_resp = await backend.execute(
            "measure_operations", {"operation": "volume", "object_name": "Plate"}
        )
        assert vol_resp.ok is True
        assert vol_resp.result["volume_mm3"] == 4000.0

        list_resp = await backend.execute("document_operations", {"operation": "list_objects"})
        assert list_resp.ok is True
        assert list_resp.result["count"] == 1

        # Crash recovery: kill worker and verify next call auto-restarts
        assert backend._process is not None
        old_pid = backend._process.pid
        os.kill(old_pid, signal.SIGKILL)
        await backend._process.wait()

        ping2 = await backend.execute("ping", {})
        assert ping2.ok is True
        assert backend._process is not None
        assert backend._process.pid != old_pid
    finally:
        await backend.close()
        assert backend._process is None
