"""Document lifecycle and object inspection operations for FreeCAD."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def get_active_document(fc: Any, *, auto_create: bool = False, default_name: str = "Unnamed") -> Any:
    doc = getattr(fc, "ActiveDocument", None)
    if doc is None and auto_create:
        doc = fc.newDocument(default_name)
    if doc is None:
        raise RuntimeError(
            "No active FreeCAD document. Call document_operations(operation='create') first."
        )
    return doc


def _shape_bbox_dict(obj: Any) -> dict[str, float] | None:
    shape = getattr(obj, "Shape", None)
    if shape is None:
        return None
    bb = getattr(shape, "BoundBox", None)
    if bb is None:
        return None
    try:
        return {
            "x_min": round(float(bb.XMin), 4),
            "y_min": round(float(bb.YMin), 4),
            "z_min": round(float(bb.ZMin), 4),
            "x_max": round(float(bb.XMax), 4),
            "y_max": round(float(bb.YMax), 4),
            "z_max": round(float(bb.ZMax), 4),
            "x_length": round(float(bb.XLength), 4),
            "y_length": round(float(bb.YLength), 4),
            "z_length": round(float(bb.ZLength), 4),
        }
    except Exception:
        return None


def serialize_object(obj: Any) -> dict[str, Any]:
    view_obj = getattr(obj, "ViewObject", None)
    visibility = None
    if view_obj is not None and hasattr(view_obj, "Visibility"):
        try:
            visibility = bool(view_obj.Visibility)
        except Exception:
            visibility = None

    info: dict[str, Any] = {
        "name": getattr(obj, "Name", ""),
        "label": getattr(obj, "Label", getattr(obj, "Name", "")),
        "type_id": getattr(obj, "TypeId", ""),
        "visibility": visibility,
    }
    bbox = _shape_bbox_dict(obj)
    if bbox is not None:
        info["bounding_box"] = bbox
    return info


def handle_document_operation(fc: Any, args: dict[str, Any]) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()

    if op == "create":
        name = str(args.get("document_name") or args.get("name") or "Unnamed")
        doc = fc.newDocument(name)
        if hasattr(doc, "recompute"):
            doc.recompute()
        return {
            "operation": "create",
            "document_name": doc.Name,
            "label": getattr(doc, "Label", doc.Name),
        }

    if op == "open":
        filename = str(args.get("filename") or "").strip()
        if not filename:
            raise ValueError("filename is required for open")
        doc = fc.openDocument(filename)
        if hasattr(doc, "recompute"):
            doc.recompute()
        return {
            "operation": "open",
            "document_name": doc.Name,
            "filename": filename,
            "object_count": len(getattr(doc, "Objects", [])),
        }

    if op in ("save", "save_as"):
        doc = get_active_document(fc)
        filename = str(args.get("filename") or "").strip()
        if op == "save_as" and not filename:
            raise ValueError("filename is required for save_as")
        if filename:
            parent = Path(filename).expanduser().parent
            if str(parent):
                parent.mkdir(parents=True, exist_ok=True)
            doc.saveAs(filename)
            return {"operation": op, "document_name": doc.Name, "filename": filename}
        doc.save()
        return {
            "operation": "save",
            "document_name": doc.Name,
            "filename": getattr(doc, "FileName", ""),
        }

    if op == "close":
        name = str(args.get("document_name") or args.get("name") or "").strip()
        if not name:
            doc = get_active_document(fc)
            name = doc.Name
        fc.closeDocument(name)
        return {"operation": "close", "document_name": name}

    if op == "list_documents":
        docs = fc.listDocuments()
        active = getattr(fc, "ActiveDocument", None)
        active_name = active.Name if active is not None else None
        return {
            "operation": "list_documents",
            "active_document": active_name,
            "documents": [
                {
                    "name": d.Name,
                    "label": getattr(d, "Label", d.Name),
                    "filename": getattr(d, "FileName", ""),
                    "object_count": len(getattr(d, "Objects", [])),
                    "is_active": d.Name == active_name,
                }
                for d in docs.values()
            ],
        }

    if op == "set_active":
        name = str(args.get("document_name") or args.get("name") or "").strip()
        if not name:
            raise ValueError("document_name is required for set_active")
        doc = fc.setActiveDocument(name)
        return {
            "operation": "set_active",
            "document_name": doc.Name if doc is not None else name,
        }

    if op == "list_objects":
        doc = get_active_document(fc)
        objects = [serialize_object(o) for o in getattr(doc, "Objects", [])]
        return {
            "operation": "list_objects",
            "document_name": doc.Name,
            "count": len(objects),
            "objects": objects,
        }

    if op == "get_object_info":
        doc = get_active_document(fc)
        obj_name = str(args.get("object_name") or args.get("name") or "").strip()
        if not obj_name:
            raise ValueError("object_name is required for get_object_info")
        obj = doc.getObject(obj_name)
        if obj is None:
            raise ValueError(f"Object not found: {obj_name}")
        info = serialize_object(obj)
        placement = getattr(obj, "Placement", None)
        if placement is not None and hasattr(placement, "Base"):
            base = placement.Base
            info["position"] = {
                "x": round(float(base.x), 4),
                "y": round(float(base.y), 4),
                "z": round(float(base.z), 4),
            }
        shape = getattr(obj, "Shape", None)
        if shape is not None:
            for attr, key in (
                ("Volume", "volume_mm3"),
                ("Area", "surface_area_mm2"),
            ):
                if hasattr(shape, attr):
                    try:
                        info[key] = round(float(getattr(shape, attr)), 4)
                    except Exception:
                        pass
            for attr, key in (
                ("Solids", "solids"),
                ("Faces", "faces"),
                ("Edges", "edges"),
                ("Vertexes", "vertices"),
            ):
                if hasattr(shape, attr):
                    try:
                        info[key] = len(getattr(shape, attr))
                    except Exception:
                        pass
        return {"operation": "get_object_info", "object": info}

    if op == "delete_object":
        doc = get_active_document(fc)
        obj_name = str(args.get("object_name") or args.get("name") or "").strip()
        if not obj_name:
            raise ValueError("object_name is required for delete_object")
        obj = doc.getObject(obj_name)
        if obj is None:
            raise ValueError(f"Object not found: {obj_name}")
        doc.removeObject(obj_name)
        doc.recompute()
        return {"operation": "delete_object", "deleted": obj_name}

    if op == "undo":
        doc = get_active_document(fc)
        if hasattr(doc, "undo"):
            doc.undo()
            doc.recompute()
            return {"operation": "undo", "document_name": doc.Name}
        raise RuntimeError("Undo is not supported in this FreeCAD document mode.")

    if op == "redo":
        doc = get_active_document(fc)
        if hasattr(doc, "redo"):
            doc.redo()
            doc.recompute()
            return {"operation": "redo", "document_name": doc.Name}
        raise RuntimeError("Redo is not supported in this FreeCAD document mode.")

    if op == "recompute":
        doc = get_active_document(fc)
        doc.recompute()
        return {
            "operation": "recompute",
            "document_name": doc.Name,
            "object_count": len(getattr(doc, "Objects", [])),
        }

    raise ValueError(f"Unknown document operation: {op!r}")
