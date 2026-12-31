"""Unit tests for FreeCADDispatcher and all freecad_core operation modules."""

from __future__ import annotations

from pathlib import Path

from freecad_mcp.freecad_core import FreeCADDispatcher

from .mock_freecad import MockFreeCAD, MockFreeCADGui, MockPart, MockSketcher


def _make_dispatcher(gui: bool = False) -> tuple[FreeCADDispatcher, MockFreeCAD, MockFreeCADGui | None]:
    fc = MockFreeCAD()
    gui_mod = MockFreeCADGui() if gui else None
    disp = FreeCADDispatcher(
        gui_available=gui,
        freecad_module=fc,
        part_module=MockPart,
        sketcher_module=MockSketcher,
        gui_module=gui_mod,
    )
    return disp, fc, gui_mod


def test_document_part_measure_and_io(tmp_path: Path) -> None:
    disp, _fc, _ = _make_dispatcher(gui=False)

    assert disp.dispatch("document_operations", {"operation": "create", "document_name": "D1"})["ok"]
    b1 = disp.dispatch(
        "part_operations", {"operation": "box", "name": "B1", "length": 30, "width": 20, "height": 10}
    )
    b2 = disp.dispatch(
        "part_operations", {"operation": "box", "name": "B2", "length": 15, "width": 15, "height": 10}
    )
    assert b1["ok"] and b2["ok"]

    # Real section (no longer placeholder!)
    sec = disp.dispatch("part_operations", {"operation": "section", "objects": ["B1", "B2"], "name": "Sec"})
    assert sec["ok"] is True
    assert sec["result"]["object_name"] == "Sec"

    # Check geometry & mass properties
    chk = disp.dispatch("measure_operations", {"operation": "check_geometry", "object_name": "B1"})
    assert chk["ok"] and chk["result"]["is_valid"] is True

    mp = disp.dispatch(
        "measure_operations",
        {"operation": "mass_properties", "object_name": "B1", "density_g_cm3": 2.7},
    )
    assert mp["ok"] and mp["result"]["mass_g"] == round(6.0 * 2.7, 4)

    # Export STEP & SVG (headless projection works without GUI!)
    step_path = tmp_path / "out.step"
    svg_path = tmp_path / "out.svg"
    exp_step = disp.dispatch(
        "export_import_operations", {"operation": "export_step", "filename": str(step_path), "objects": ["B1"]}
    )
    exp_svg = disp.dispatch(
        "export_import_operations", {"operation": "export_svg", "filename": str(svg_path), "objects": ["B1"]}
    )
    assert exp_step["ok"] and step_path.is_file()
    assert exp_svg["ok"] and "<svg" in svg_path.read_text(encoding="utf-8")


def test_sketch_and_partdesign_incl_rectangular_pattern() -> None:
    disp, _fc, _ = _make_dispatcher(gui=False)

    disp.dispatch("document_operations", {"operation": "create", "document_name": "ParamDoc"})
    body = disp.dispatch("partdesign_operations", {"operation": "create_body", "name": "MainBody"})
    assert body["ok"] is True

    sk = disp.dispatch(
        "sketch_operations",
        {"operation": "create_sketch", "name": "BaseSketch", "body_name": "MainBody", "plane": "XY"},
    )
    assert sk["ok"] is True
    rect = disp.dispatch(
        "sketch_operations",
        {"operation": "add_rectangle", "sketch_name": "BaseSketch", "width": 50, "height": 30, "centered": True},
    )
    assert rect["ok"] is True and len(rect["result"]["geometry_indices"]) == 4

    pad = disp.dispatch(
        "partdesign_operations",
        {"operation": "pad", "sketch_name": "BaseSketch", "length": 12, "name": "BasePad"},
    )
    assert pad["ok"] is True

    # Real rectangular_pattern (MultiTransform, no longer placeholder!)
    rp = disp.dispatch(
        "partdesign_operations",
        {
            "operation": "rectangular_pattern",
            "feature_name": "BasePad",
            "count_x": 3,
            "count_y": 2,
            "spacing_x": 20,
            "spacing_y": 15,
        },
    )
    assert rp["ok"] is True
    assert rp["result"]["count_x"] == 3 and rp["result"]["count_y"] == 2

    # Explicit fillet in headless mode succeeds
    fil = disp.dispatch(
        "partdesign_operations",
        {"operation": "fillet", "object_name": "BasePad", "edges": [1, 2], "radius": 2.0},
    )
    assert fil["ok"] is True and fil["result"]["edges"] == ["Edge1", "Edge2"]

    # Missing edges in headless mode returns clear error
    fil_err = disp.dispatch("partdesign_operations", {"operation": "fillet", "object_name": "BasePad", "radius": 2.0})
    assert fil_err["ok"] is False
    assert "headless" in fil_err["error"].lower()


def test_gui_screenshot_zoom_and_interactive_selection() -> None:
    disp, fc, gui_mod = _make_dispatcher(gui=True)
    assert gui_mod is not None

    disp.dispatch("document_operations", {"operation": "create", "document_name": "GuiDoc"})
    disp.dispatch("part_operations", {"operation": "box", "name": "MyBox", "length": 10, "width": 10, "height": 10})

    # GUI PNG screenshot lifts base64 to envelope
    shot = disp.dispatch("view_control", {"operation": "screenshot", "width": 320, "height": 240})
    assert shot["ok"] is True
    assert shot["image_mime"] == "image/png"
    assert shot["image_base64"].startswith("iVBORw0KGgo")

    # Real zoom_in / zoom_out via Coin3D camera node
    zi = disp.dispatch("view_control", {"operation": "zoom_in"})
    zo = disp.dispatch("view_control", {"operation": "zoom_out"})
    assert zi["ok"] is True and zo["ok"] is True
    assert len(gui_mod.view.cam.scale_history) == 2

    # Interactive selection workflow
    awaiting = disp.dispatch("part_operations", {"operation": "fillet", "object_name": "MyBox", "radius": 1.5})
    assert awaiting["ok"] is True
    assert awaiting["result"]["status"] == "awaiting_selection"
    op_id = awaiting["result"]["operation_id"]

    # Simulate user selecting edges on MyBox in FreeCAD
    obj = fc.ActiveDocument.getObject("MyBox")
    gui_mod.Selection.addSelection(obj)
    resumed = disp.dispatch("continue_selection", {"operation_id": op_id})
    assert resumed["ok"] is True
    assert resumed["result"]["edges"] == ["Edge1", "Edge2"]


def test_headless_screenshot_returns_svg_and_execute_python_captures_stdout() -> None:
    disp, _fc, _ = _make_dispatcher(gui=False)
    disp.dispatch("document_operations", {"operation": "create", "document_name": "HL"})
    disp.dispatch("part_operations", {"operation": "box", "name": "Cube", "length": 10, "width": 10, "height": 10})

    shot = disp.dispatch("view_control", {"operation": "screenshot"})
    assert shot["ok"] is True
    assert shot["result"]["format"] == "svg"
    assert "<svg" in shot["result"]["svg"]

    py = disp.dispatch(
        "execute_python",
        {"code": "print('hello from fc')\nresult = {'objects': len(doc.Objects)}"},
    )
    assert py["ok"] is True
    assert "hello from fc" in py["result"]["stdout"]
    assert py["result"]["result"] == {"objects": 1}
