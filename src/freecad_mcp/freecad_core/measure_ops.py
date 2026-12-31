"""Geometry measurement, mass properties, and validity inspection operations."""

from __future__ import annotations

from typing import Any

from .document_ops import get_active_document


def _require_shape(doc: Any, name: str) -> tuple[Any, Any]:
    obj = doc.getObject(name)
    if obj is None:
        raise ValueError(f"Object not found: {name}")
    shape = getattr(obj, "Shape", None)
    if shape is None:
        raise ValueError(f"Object '{name}' has no geometry Shape")
    return obj, shape


def handle_measure_operation(fc: Any, args: dict[str, Any]) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()
    doc = get_active_document(fc)

    if op == "distance":
        obj1_name = str(args.get("object1") or args.get("object_name") or "")
        obj2_name = str(args.get("object2") or "")
        if not obj1_name or not obj2_name:
            objs = list(args.get("objects") or [])
            if len(objs) >= 2:
                obj1_name, obj2_name = objs[0], objs[1]
        if not obj1_name or not obj2_name:
            raise ValueError("object1 and object2 (or objects=[a, b]) are required for distance")
        _, shape1 = _require_shape(doc, obj1_name)
        _, shape2 = _require_shape(doc, obj2_name)
        dist, points, _info = shape1.distToShape(shape2)
        closest = []
        if points:
            p1, p2 = points[0]
            closest = [
                {"x": round(float(p1.x), 4), "y": round(float(p1.y), 4), "z": round(float(p1.z), 4)},
                {"x": round(float(p2.x), 4), "y": round(float(p2.y), 4), "z": round(float(p2.z), 4)},
            ]
        return {
            "operation": op,
            "object1": obj1_name,
            "object2": obj2_name,
            "distance_mm": round(float(dist), 6),
            "closest_points": closest,
        }

    obj_name = str(args.get("object_name") or args.get("object1") or args.get("name") or "")
    if not obj_name:
        raise ValueError("object_name is required")
    obj, shape = _require_shape(doc, obj_name)

    if op == "volume":
        vol = float(shape.Volume)
        return {
            "operation": op,
            "object_name": obj.Name,
            "volume_mm3": round(vol, 4),
            "volume_cm3": round(vol / 1000.0, 6),
        }

    if op == "surface_area":
        area = float(shape.Area)
        return {
            "operation": op,
            "object_name": obj.Name,
            "surface_area_mm2": round(area, 4),
            "surface_area_cm2": round(area / 100.0, 6),
        }

    if op == "bounding_box":
        bb = shape.BoundBox
        return {
            "operation": op,
            "object_name": obj.Name,
            "bounding_box": {
                "x_min": round(float(bb.XMin), 4),
                "y_min": round(float(bb.YMin), 4),
                "z_min": round(float(bb.ZMin), 4),
                "x_max": round(float(bb.XMax), 4),
                "y_max": round(float(bb.YMax), 4),
                "z_max": round(float(bb.ZMax), 4),
                "x_length": round(float(bb.XLength), 4),
                "y_length": round(float(bb.YLength), 4),
                "z_length": round(float(bb.ZLength), 4),
            },
        }

    if op == "center_of_mass":
        com = shape.CenterOfMass
        return {
            "operation": op,
            "object_name": obj.Name,
            "center_of_mass_mm": {
                "x": round(float(com.x), 4),
                "y": round(float(com.y), 4),
                "z": round(float(com.z), 4),
            },
        }

    if op == "mass_properties":
        vol = float(shape.Volume)
        area = float(shape.Area)
        bb = shape.BoundBox
        com = shape.CenterOfMass
        density = args.get("density_g_cm3")
        data: dict[str, Any] = {
            "operation": op,
            "object_name": obj.Name,
            "volume_mm3": round(vol, 4),
            "volume_cm3": round(vol / 1000.0, 6),
            "surface_area_mm2": round(area, 4),
            "center_of_mass_mm": {
                "x": round(float(com.x), 4),
                "y": round(float(com.y), 4),
                "z": round(float(com.z), 4),
            },
            "bounding_box": {
                "x_length": round(float(bb.XLength), 4),
                "y_length": round(float(bb.YLength), 4),
                "z_length": round(float(bb.ZLength), 4),
            },
        }
        if density is not None:
            d = float(density)
            data["density_g_cm3"] = d
            data["mass_g"] = round((vol / 1000.0) * d, 4)
        return data

    if op == "check_geometry":
        is_null = bool(shape.isNull()) if hasattr(shape, "isNull") else False
        is_valid = bool(shape.isValid()) if hasattr(shape, "isValid") else not is_null
        return {
            "operation": op,
            "object_name": obj.Name,
            "is_valid": is_valid,
            "is_null": is_null,
            "solids": len(getattr(shape, "Solids", ())),
            "shells": len(getattr(shape, "Shells", ())),
            "faces": len(getattr(shape, "Faces", ())),
            "edges": len(getattr(shape, "Edges", ())),
            "vertices": len(getattr(shape, "Vertexes", ())),
            "volume_mm3": round(float(getattr(shape, "Volume", 0.0)), 4),
        }

    raise ValueError(f"Unknown measure operation: {op!r}")
