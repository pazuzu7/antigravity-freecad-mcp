"""View control, screenshots (GUI PNG + headless SVG fallback), visibility, color, and selection."""

from __future__ import annotations

import base64
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .document_ops import get_active_document, serialize_object
from .io_ops import render_shapes_to_svg

_VIEW_COMMANDS = {
    "top": "Std_ViewTop",
    "bottom": "Std_ViewBottom",
    "front": "Std_ViewFront",
    "rear": "Std_ViewRear",
    "back": "Std_ViewRear",
    "left": "Std_ViewLeft",
    "right": "Std_ViewRight",
    "isometric": "Std_ViewIsometric",
    "iso": "Std_ViewIsometric",
    "axonometric": "Std_ViewAxonometric",
    "axo": "Std_ViewAxonometric",
}


def _zoom_camera(view: Any, factor: float) -> dict[str, Any]:
    """Scale camera zoom via Coin3D camera node (replaces legacy placeholder)."""
    cam = view.getCameraNode() if hasattr(view, "getCameraNode") else None
    if cam is not None and hasattr(cam, "scaleHeight"):
        cam.scaleHeight(factor)
        return {"zoom_factor": factor, "method": "scaleHeight"}
    if cam is not None and hasattr(cam, "height"):
        current = float(cam.height.getValue())
        new_height = current * factor
        cam.height.setValue(new_height)
        return {"zoom_factor": factor, "camera_height": new_height, "method": "height"}
    if hasattr(view, "zoomIn") and factor < 1.0:
        view.zoomIn()
        return {"zoom_factor": factor, "method": "zoomIn"}
    if hasattr(view, "zoomOut") and factor > 1.0:
        view.zoomOut()
        return {"zoom_factor": factor, "method": "zoomOut"}
    raise RuntimeError("Active FreeCAD view does not expose a controllable camera node.")


def handle_view_operation(
    fc: Any,
    args: dict[str, Any],
    *,
    gui_module: Any = None,
) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()

    # Keep compatibility aliases for document operations exposed under view_control
    if op == "create_document":
        name = str(args.get("document_name") or args.get("name") or "Unnamed")
        doc = fc.newDocument(name)
        doc.recompute()
        return {"operation": op, "document_name": doc.Name}
    if op == "save_document":
        doc = get_active_document(fc)
        filename = str(args.get("filename") or "").strip()
        if filename:
            doc.saveAs(filename)
            return {"operation": op, "document_name": doc.Name, "filename": filename}
        doc.save()
        return {"operation": op, "document_name": doc.Name}
    if op == "list_objects":
        doc = get_active_document(fc)
        objs = [serialize_object(o) for o in getattr(doc, "Objects", ())]
        return {"operation": op, "count": len(objs), "objects": objs}
    if op == "delete_object":
        doc = get_active_document(fc)
        name = str(args.get("object_name") or args.get("name") or "")
        doc.removeObject(name)
        doc.recompute()
        return {"operation": op, "deleted": name}
    if op == "undo":
        doc = get_active_document(fc)
        doc.undo()
        doc.recompute()
        return {"operation": op}
    if op == "redo":
        doc = get_active_document(fc)
        doc.redo()
        doc.recompute()
        return {"operation": op}

    if op == "screenshot":
        width = max(100, int(args.get("width", 800)))
        height = max(100, int(args.get("height", 600)))
        background = str(args.get("background") or "White")
        view_type = str(args.get("view_type") or "isometric").lower()
        save_path = str(args.get("save_path") or args.get("filename") or "").strip()

        if gui_module is not None and getattr(gui_module, "ActiveDocument", None) is not None:
            active_view = gui_module.ActiveDocument.ActiveView
            if view_type in _VIEW_COMMANDS and hasattr(gui_module, "runCommand"):
                try:
                    gui_module.runCommand(_VIEW_COMMANDS[view_type], 0)
                except Exception:
                    pass
            if hasattr(active_view, "fitAll"):
                try:
                    active_view.fitAll()
                except Exception:
                    pass
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                active_view.saveImage(str(tmp_path), width, height, background)
                png_bytes = tmp_path.read_bytes()
                if save_path:
                    dest = Path(save_path).expanduser()
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(tmp_path, dest)
                return {
                    "operation": op,
                    "format": "png",
                    "width": width,
                    "height": height,
                    "view_type": view_type,
                    "saved_to": save_path or None,
                    "_image_base64": base64.b64encode(png_bytes).decode("ascii"),
                    "_image_mime": "image/png",
                }
            finally:
                tmp_path.unlink(missing_ok=True)

        # Headless fallback: clean SVG wireframe preview
        doc = get_active_document(fc, auto_create=False)
        objects = [o for o in getattr(doc, "Objects", ()) if hasattr(o, "Shape")]
        svg = render_shapes_to_svg(objects, width=width, height=height, view=view_type)
        saved_to = None
        if save_path:
            dest = Path(save_path).expanduser()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(svg, encoding="utf-8")
            saved_to = str(dest)
        return {
            "operation": op,
            "format": "svg",
            "mode": "headless_preview",
            "note": "FreeCAD GUI is not active; returning an SVG wireframe projection instead of a shaded PNG.",
            "view_type": view_type,
            "width": width,
            "height": height,
            "saved_to": saved_to,
            "svg": svg,
        }

    # Operations requiring GUI
    if gui_module is None:
        raise RuntimeError(f"view_control operation '{op}' requires FreeCAD GUI mode.")

    if op == "set_view":
        view_type = str(args.get("view_type") or "isometric").lower()
        cmd = _VIEW_COMMANDS.get(view_type)
        if not cmd:
            raise ValueError(f"Unknown view_type: {view_type!r}. Valid: {sorted(_VIEW_COMMANDS)}")
        gui_module.runCommand(cmd, 0)
        return {"operation": op, "view_type": view_type}

    if op == "fit_all":
        gui_module.ActiveDocument.ActiveView.fitAll()
        return {"operation": op}

    if op in ("zoom_in", "zoom_out"):
        active_view = gui_module.ActiveDocument.ActiveView
        factor = float(args.get("factor", 0.75 if op == "zoom_in" else 1.333))
        if op == "zoom_in" and factor > 1.0:
            factor = 1.0 / factor
        if op == "zoom_out" and factor < 1.0:
            factor = 1.0 / factor
        info = _zoom_camera(active_view, factor)
        return {"operation": op, **info}

    if op == "select_object":
        doc = get_active_document(fc)
        obj_name = str(args.get("object_name") or args.get("name") or "")
        obj = doc.getObject(obj_name)
        if obj is None:
            raise ValueError(f"Object not found: {obj_name}")
        gui_module.Selection.addSelection(obj)
        return {"operation": op, "object_name": obj_name}

    if op == "clear_selection":
        gui_module.Selection.clearSelection()
        return {"operation": op}

    if op == "get_selection":
        sel = gui_module.Selection.getSelectionEx()
        items = [
            {
                "document": getattr(s, "DocumentName", ""),
                "object": getattr(s, "ObjectName", ""),
                "sub_elements": list(getattr(s, "SubElementNames", ()) or ()),
            }
            for s in sel
        ]
        return {"operation": op, "count": len(items), "selection": items}

    if op in ("hide_object", "show_object"):
        doc = get_active_document(fc)
        obj_name = str(args.get("object_name") or args.get("name") or "")
        obj = doc.getObject(obj_name)
        if obj is None:
            raise ValueError(f"Object not found: {obj_name}")
        visible = op == "show_object"
        obj.ViewObject.Visibility = visible
        return {"operation": op, "object_name": obj_name, "visibility": visible}

    if op == "set_color":
        doc = get_active_document(fc)
        obj_name = str(args.get("object_name") or args.get("name") or "")
        obj = doc.getObject(obj_name)
        if obj is None:
            raise ValueError(f"Object not found: {obj_name}")
        color = args.get("color") or [0.7, 0.75, 0.85]
        if len(color) != 3:
            raise ValueError("color must be [r, g, b] with values in 0.0..1.0")
        rgb = tuple(max(0.0, min(1.0, float(c))) for c in color)
        obj.ViewObject.ShapeColor = rgb
        if "transparency" in args and args["transparency"] is not None:
            obj.ViewObject.Transparency = max(0, min(100, int(args["transparency"])))
        return {
            "operation": op,
            "object_name": obj_name,
            "color": list(rgb),
            "transparency": getattr(obj.ViewObject, "Transparency", None),
        }

    if op == "activate_workbench":
        wb_name = str(args.get("workbench_name") or "").strip()
        if not wb_name:
            raise ValueError("workbench_name is required")
        gui_module.activateWorkbench(wb_name)
        return {"operation": op, "workbench_name": wb_name}

    raise ValueError(f"Unknown view_control operation: {op!r}")
