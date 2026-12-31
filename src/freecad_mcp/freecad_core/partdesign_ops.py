"""PartDesign parametric feature operations (incl. real rectangular_pattern)."""

from __future__ import annotations

from typing import Any

from .document_ops import get_active_document
from .selection import UniversalSelector, normalize_subelements


def _require_object(doc: Any, name: str) -> Any:
    obj = doc.getObject(name)
    if obj is None:
        raise ValueError(f"Object not found: {name}")
    return obj


def _find_body_for_object(doc: Any, obj: Any) -> Any:
    for item in getattr(doc, "Objects", ()):
        if getattr(item, "TypeId", "") == "PartDesign::Body":
            group = getattr(item, "Group", ()) or ()
            if obj in group:
                return item
    return None


def _get_or_create_body(doc: Any, obj: Any = None, body_name: str = "") -> Any:
    if body_name:
        existing = doc.getObject(body_name)
        if existing is not None:
            return existing
        body = doc.addObject("PartDesign::Body", body_name)
        return body

    if obj is not None:
        body = _find_body_for_object(doc, obj)
        if body is not None:
            return body

    for item in getattr(doc, "Objects", ()):
        if getattr(item, "TypeId", "") == "PartDesign::Body":
            return item

    return doc.addObject("PartDesign::Body", "Body")


def _ensure_in_body(body: Any, obj: Any) -> None:
    group = getattr(body, "Group", ()) or ()
    if obj not in group:
        body.addObject(obj)


def _find_origin_plane(body: Any, plane: str) -> Any:
    origin = getattr(body, "Origin", None)
    if origin is None:
        return None
    target = f"{plane.upper()}_Plane"
    for feat in getattr(origin, "OriginFeatures", ()):
        if getattr(feat, "Role", "") == target or getattr(feat, "Name", "").startswith(target):
            return feat
    return None


def _axis_ref(body: Any, sketch: Any, axis: str) -> tuple[Any, list[str]]:
    a = axis.strip().lower()
    origin = getattr(body, "Origin", None)
    if origin is not None:
        role = {"x": "X_Axis", "y": "Y_Axis", "z": "Z_Axis"}.get(a, "X_Axis")
        for feat in getattr(origin, "OriginFeatures", ()):
            if getattr(feat, "Role", "") == role or getattr(feat, "Name", "").startswith(role):
                return (feat, [""])
    if sketch is not None:
        return (sketch, ["H_Axis" if a == "x" else "V_Axis"])
    return (body, [f"{a.upper()}_Axis"])


def handle_partdesign_operation(
    fc: Any,
    args: dict[str, Any],
    *,
    gui_module: Any = None,
    selector: UniversalSelector | None = None,
) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()
    doc = get_active_document(fc, auto_create=(op == "create_body"))
    body_name = str(args.get("body_name") or "").strip()

    if op == "create_body":
        name = str(args.get("name") or body_name or "Body")
        body = doc.addObject("PartDesign::Body", name)
        doc.recompute()
        return {"operation": op, "body_name": body.Name}

    if op in ("pad", "pocket"):
        sketch_name = str(args.get("sketch_name") or "")
        sketch = _require_object(doc, sketch_name)
        body = _get_or_create_body(doc, sketch, body_name)
        _ensure_in_body(body, sketch)
        default_name = "Pad" if op == "pad" else "Pocket"
        feat_type = "PartDesign::Pad" if op == "pad" else "PartDesign::Pocket"
        feat = body.newObject(feat_type, str(args.get("name") or default_name))
        feat.Profile = sketch
        feat.Length = float(args.get("length", args.get("depth", 10.0)))
        if "reversed" in args:
            feat.Reversed = bool(args["reversed"])
        if "midplane" in args:
            feat.Midplane = bool(args["midplane"])
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "body_name": body.Name, "length": feat.Length}

    if op in ("revolution", "groove"):
        sketch_name = str(args.get("sketch_name") or "")
        sketch = _require_object(doc, sketch_name)
        body = _get_or_create_body(doc, sketch, body_name)
        _ensure_in_body(body, sketch)
        feat_type = "PartDesign::Revolution" if op == "revolution" else "PartDesign::Groove"
        default_name = "Revolution" if op == "revolution" else "Groove"
        feat = body.newObject(feat_type, str(args.get("name") or default_name))
        feat.Profile = sketch
        feat.Angle = float(args.get("angle", 360.0))
        feat.ReferenceAxis = (sketch, [str(args.get("reference_axis", "V_Axis"))])
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "body_name": body.Name, "angle": feat.Angle}

    if op in ("loft", "subtractive_loft"):
        sketches = list(args.get("sketches") or [])
        if len(sketches) < 2:
            raise ValueError("sketches must contain at least 2 sketch names")
        objs = [_require_object(doc, s) for s in sketches]
        body = _get_or_create_body(doc, objs[0], body_name)
        for s_obj in objs:
            _ensure_in_body(body, s_obj)
        feat_type = "PartDesign::AdditiveLoft" if op == "loft" else "PartDesign::SubtractiveLoft"
        default_name = "AdditiveLoft" if op == "loft" else "SubtractiveLoft"
        feat = body.newObject(feat_type, str(args.get("name") or default_name))
        feat.Profile = objs[0]
        feat.Sections = objs[1:]
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "body_name": body.Name, "sections": sketches}

    if op in ("additive_pipe", "sweep", "subtractive_pipe", "subtractive_sweep"):
        profile_name = str(args.get("profile_sketch") or args.get("sketch_name") or "")
        path_name = str(args.get("path_sketch") or "")
        profile = _require_object(doc, profile_name)
        path = _require_object(doc, path_name)
        body = _get_or_create_body(doc, profile, body_name)
        _ensure_in_body(body, profile)
        _ensure_in_body(body, path)
        is_add = op in ("additive_pipe", "sweep")
        feat_type = "PartDesign::AdditivePipe" if is_add else "PartDesign::SubtractivePipe"
        default_name = "AdditivePipe" if is_add else "SubtractivePipe"
        feat = body.newObject(feat_type, str(args.get("name") or default_name))
        feat.Profile = profile
        feat.Spine = path
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "body_name": body.Name}

    if op in ("fillet", "chamfer"):
        obj_name = str(args.get("object_name") or args.get("feature_name") or "")
        obj = _require_object(doc, obj_name)
        body = _get_or_create_body(doc, obj, body_name)
        edge_names = normalize_subelements(args.get("edges"), "Edge")
        if not edge_names and bool(args.get("all_edges", False)):
            total = len(getattr(obj.Shape, "Edges", ()))
            edge_names = [f"Edge{i}" for i in range(1, total + 1)]
        size = float(args.get("radius", args.get("distance", 1.0)))
        if not edge_names:
            if gui_module is not None and selector is not None:
                return selector.request_selection(
                    tool_name="partdesign_operations",
                    selection_type="edges",
                    object_name=obj.Name,
                    message=f"Select edges on '{obj.Name}' to apply PartDesign {op} ({size} mm).",
                    gui_module=gui_module,
                    doc=doc,
                    original_args=args,
                )
            raise ValueError(f"edges or all_edges=true is required for PartDesign {op} in headless mode.")
        feat_type = "PartDesign::Fillet" if op == "fillet" else "PartDesign::Chamfer"
        default_name = "Fillet" if op == "fillet" else "Chamfer"
        feat = body.newObject(feat_type, str(args.get("name") or default_name))
        feat.Base = (obj, edge_names)
        if op == "fillet":
            feat.Radius = size
        else:
            feat.Size = size
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "edges": edge_names, "size": size}

    if op == "draft":
        obj_name = str(args.get("object_name") or args.get("feature_name") or "")
        obj = _require_object(doc, obj_name)
        body = _get_or_create_body(doc, obj, body_name)
        face_names = normalize_subelements(args.get("faces"), "Face")
        angle = float(args.get("angle", 3.0))
        if not face_names:
            if gui_module is not None and selector is not None:
                return selector.request_selection(
                    tool_name="partdesign_operations",
                    selection_type="faces",
                    object_name=obj.Name,
                    message=f"Select faces on '{obj.Name}' for Draft ({angle}°).",
                    gui_module=gui_module,
                    doc=doc,
                    original_args=args,
                )
            raise ValueError("faces is required for draft in headless mode.")
        feat = body.newObject("PartDesign::Draft", str(args.get("name") or "Draft"))
        feat.Base = (obj, face_names)
        feat.Angle = angle
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "faces": face_names, "angle": angle}

    if op == "thickness":
        obj_name = str(args.get("object_name") or args.get("feature_name") or "")
        obj = _require_object(doc, obj_name)
        body = _get_or_create_body(doc, obj, body_name)
        face_names = normalize_subelements(args.get("faces"), "Face")
        thickness = float(args.get("thickness", 2.0))
        if not face_names:
            if gui_module is not None and selector is not None:
                return selector.request_selection(
                    tool_name="partdesign_operations",
                    selection_type="faces",
                    object_name=obj.Name,
                    message=f"Select open face(s) on '{obj.Name}' for Thickness ({thickness} mm).",
                    gui_module=gui_module,
                    doc=doc,
                    original_args=args,
                )
            raise ValueError("faces is required for thickness in headless mode.")
        feat = body.newObject("PartDesign::Thickness", str(args.get("name") or "Thickness"))
        feat.Base = (obj, face_names)
        feat.Value = thickness
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "faces": face_names, "thickness": thickness}

    if op in ("hole", "counterbore", "countersink"):
        sketch_name = str(args.get("sketch_name") or "")
        sketch = _require_object(doc, sketch_name)
        body = _get_or_create_body(doc, sketch, body_name)
        _ensure_in_body(body, sketch)
        feat = body.newObject("PartDesign::Hole", str(args.get("name") or op.capitalize()))
        feat.Profile = sketch
        feat.Diameter = float(args.get("diameter", 6.0))
        feat.Depth = float(args.get("depth", 10.0))
        if op == "counterbore":
            feat.HoleCutType = "Counterbore"
            feat.HoleCutDiameter = float(args.get("cut_diameter", feat.Diameter * 1.8))
            feat.HoleCutDepth = float(args.get("cut_depth", feat.Diameter * 0.6))
        elif op == "countersink":
            feat.HoleCutType = "Countersink"
            feat.HoleCutDiameter = float(args.get("cut_diameter", feat.Diameter * 2.0))
            feat.HoleCutCountersinkAngle = float(args.get("countersink_angle", 90.0))
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "diameter": feat.Diameter, "depth": feat.Depth}

    if op == "mirror":
        feat_name = str(args.get("feature_name") or args.get("object_name") or "")
        target = _require_object(doc, feat_name)
        body = _get_or_create_body(doc, target, body_name)
        plane = str(args.get("plane") or "YZ").upper()
        feat = body.newObject("PartDesign::Mirrored", str(args.get("name") or "Mirrored"))
        feat.Originals = [target]
        origin_plane = _find_origin_plane(body, plane)
        if origin_plane is not None:
            feat.MirrorPlane = (origin_plane, [""])
        else:
            feat.MirrorPlane = (target, [f"{plane}_Plane"])
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "plane": plane}

    if op == "linear_pattern":
        feat_name = str(args.get("feature_name") or args.get("object_name") or "")
        target = _require_object(doc, feat_name)
        body = _get_or_create_body(doc, target, body_name)
        axis = str(args.get("axis") or "x").lower()
        count = max(2, int(args.get("count", 3)))
        spacing = float(args.get("spacing", 10.0))
        feat = body.newObject("PartDesign::LinearPattern", str(args.get("name") or "LinearPattern"))
        feat.Originals = [target]
        feat.Direction = _axis_ref(body, getattr(target, "Profile", None), axis)
        feat.Length = spacing * (count - 1)
        feat.Occurrences = count
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "axis": axis, "count": count, "spacing": spacing}

    if op == "polar_pattern":
        feat_name = str(args.get("feature_name") or args.get("object_name") or "")
        target = _require_object(doc, feat_name)
        body = _get_or_create_body(doc, target, body_name)
        axis = str(args.get("axis") or "z").lower()
        count = max(2, int(args.get("count", 4)))
        angle = float(args.get("angle", 360.0))
        feat = body.newObject("PartDesign::PolarPattern", str(args.get("name") or "PolarPattern"))
        feat.Originals = [target]
        feat.Axis = _axis_ref(body, getattr(target, "Profile", None), axis)
        feat.Angle = angle
        feat.Occurrences = count
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "axis": axis, "count": count, "angle": angle}

    if op == "rectangular_pattern":
        # Real MultiTransform implementation (replaces placeholder in contextform/freecad-mcp)
        feat_name = str(args.get("feature_name") or args.get("object_name") or "")
        target = _require_object(doc, feat_name)
        body = _get_or_create_body(doc, target, body_name)
        count_x = max(1, int(args.get("count_x", args.get("count", 3))))
        count_y = max(1, int(args.get("count_y", 2)))
        spacing_x = float(args.get("spacing_x", args.get("spacing", 10.0)))
        spacing_y = float(args.get("spacing_y", args.get("spacing", 10.0)))
        axis_x = str(args.get("axis_x", "x")).lower()
        axis_y = str(args.get("axis_y", "y")).lower()

        name = str(args.get("name") or "RectangularPattern")
        multi = body.newObject("PartDesign::MultiTransform", name)
        multi.Originals = [target]

        transforms = []
        if count_x > 1:
            lp_x = body.newObject("PartDesign::LinearPattern", f"{name}_X")
            lp_x.Direction = _axis_ref(body, getattr(target, "Profile", None), axis_x)
            lp_x.Length = spacing_x * (count_x - 1)
            lp_x.Occurrences = count_x
            transforms.append(lp_x)
        if count_y > 1:
            lp_y = body.newObject("PartDesign::LinearPattern", f"{name}_Y")
            lp_y.Direction = _axis_ref(body, getattr(target, "Profile", None), axis_y)
            lp_y.Length = spacing_y * (count_y - 1)
            lp_y.Occurrences = count_y
            transforms.append(lp_y)

        multi.Transformations = transforms
        doc.recompute()
        return {
            "operation": op,
            "object_name": multi.Name,
            "count_x": count_x,
            "count_y": count_y,
            "spacing_x": spacing_x,
            "spacing_y": spacing_y,
        }

    raise ValueError(f"Unknown PartDesign operation: {op!r}")
