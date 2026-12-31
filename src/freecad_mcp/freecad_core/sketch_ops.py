"""Sketcher operations for parametric 2D profiles."""

from __future__ import annotations

import math
from typing import Any

from .document_ops import get_active_document


def _plane_placement(fc: Any, plane: str, offset: float = 0.0) -> Any:
    p = plane.strip().upper()
    if p == "XY":
        return fc.Placement(fc.Vector(0.0, 0.0, offset), fc.Rotation(0.0, 0.0, 0.0))
    if p == "XZ":
        return fc.Placement(
            fc.Vector(0.0, offset, 0.0), fc.Rotation(fc.Vector(1.0, 0.0, 0.0), 90.0)
        )
    if p == "YZ":
        rot1 = fc.Rotation(fc.Vector(1.0, 0.0, 0.0), 90.0)
        rot2 = fc.Rotation(fc.Vector(0.0, 0.0, 1.0), 90.0)
        return fc.Placement(fc.Vector(offset, 0.0, 0.0), rot2.multiply(rot1))
    raise ValueError(f"Invalid plane {plane!r}. Expected XY, XZ, or YZ.")


def _find_or_get_sketch(doc: Any, sketch_name: str) -> Any:
    if not sketch_name:
        raise ValueError("sketch_name is required")
    obj = doc.getObject(sketch_name)
    if obj is None:
        raise ValueError(f"Sketch not found: {sketch_name}")
    return obj


def _find_body_plane(body: Any, plane_name: str) -> Any:
    origin = getattr(body, "Origin", None)
    if origin is None:
        return None
    target = f"{plane_name.upper()}_Plane"
    for feat in getattr(origin, "OriginFeatures", ()):
        if getattr(feat, "Role", "") == target or getattr(feat, "Name", "").startswith(target):
            return feat
    return None


def handle_sketch_operation(
    fc: Any,
    part_mod: Any,
    sketcher_mod: Any,
    args: dict[str, Any],
) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()
    doc = get_active_document(fc, auto_create=(op == "create_sketch"))

    if op == "create_sketch":
        name = str(args.get("name") or "Sketch")
        plane = str(args.get("plane") or "XY").upper()
        offset = float(args.get("offset", 0.0))
        body_name = str(args.get("body_name") or "").strip()

        if body_name:
            body = doc.getObject(body_name)
            if body is None:
                body = doc.addObject("PartDesign::Body", body_name)
            sketch = body.newObject("Sketcher::SketchObject", name)
            plane_feat = _find_body_plane(body, plane)
            if plane_feat is not None:
                if hasattr(sketch, "AttachmentSupport"):
                    sketch.AttachmentSupport = [(plane_feat, "")]
                elif hasattr(sketch, "Support"):
                    sketch.Support = (plane_feat, [""])
                sketch.MapMode = "FlatFace"
                if offset:
                    sketch.AttachmentOffset = fc.Placement(
                        fc.Vector(0.0, 0.0, offset), fc.Rotation(0.0, 0.0, 0.0)
                    )
            else:
                sketch.Placement = _plane_placement(fc, plane, offset)
        else:
            sketch = doc.addObject("Sketcher::SketchObject", name)
            sketch.Placement = _plane_placement(fc, plane, offset)

        doc.recompute()
        return {
            "operation": op,
            "sketch_name": sketch.Name,
            "plane": plane,
            "offset": offset,
            "body_name": body_name or None,
        }

    sketch = _find_or_get_sketch(doc, str(args.get("sketch_name") or args.get("name") or ""))

    if op == "add_rectangle":
        x = float(args.get("x", 0.0))
        y = float(args.get("y", 0.0))
        w = float(args.get("width", 10.0))
        h = float(args.get("height", 10.0))
        centered = bool(args.get("centered", False))
        x0 = x - w / 2.0 if centered else x
        y0 = y - h / 2.0 if centered else y
        p1 = fc.Vector(x0, y0, 0.0)
        p2 = fc.Vector(x0 + w, y0, 0.0)
        p3 = fc.Vector(x0 + w, y0 + h, 0.0)
        p4 = fc.Vector(x0, y0 + h, 0.0)
        idx = [
            sketch.addGeometry(part_mod.LineSegment(p1, p2), False),
            sketch.addGeometry(part_mod.LineSegment(p2, p3), False),
            sketch.addGeometry(part_mod.LineSegment(p3, p4), False),
            sketch.addGeometry(part_mod.LineSegment(p4, p1), False),
        ]
        # Connect corners with Coincident constraints
        sketch.addConstraint(sketcher_mod.Constraint("Coincident", idx[0], 2, idx[1], 1))
        sketch.addConstraint(sketcher_mod.Constraint("Coincident", idx[1], 2, idx[2], 1))
        sketch.addConstraint(sketcher_mod.Constraint("Coincident", idx[2], 2, idx[3], 1))
        sketch.addConstraint(sketcher_mod.Constraint("Coincident", idx[3], 2, idx[0], 1))
        sketch.addConstraint(sketcher_mod.Constraint("Horizontal", idx[0]))
        sketch.addConstraint(sketcher_mod.Constraint("Horizontal", idx[2]))
        sketch.addConstraint(sketcher_mod.Constraint("Vertical", idx[1]))
        sketch.addConstraint(sketcher_mod.Constraint("Vertical", idx[3]))
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_indices": idx, "width": w, "height": h}

    if op == "add_circle":
        cx = float(args.get("x", 0.0))
        cy = float(args.get("y", 0.0))
        radius = float(args.get("radius", 5.0))
        circle = part_mod.Circle(fc.Vector(cx, cy, 0.0), fc.Vector(0.0, 0.0, 1.0), radius)
        idx = sketch.addGeometry(circle, False)
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_index": idx, "radius": radius}

    if op == "add_line":
        x1 = float(args.get("x1", args.get("x", 0.0)))
        y1 = float(args.get("y1", args.get("y", 0.0)))
        x2 = float(args.get("x2", x1 + 10.0))
        y2 = float(args.get("y2", y1))
        idx = sketch.addGeometry(
            part_mod.LineSegment(fc.Vector(x1, y1, 0.0), fc.Vector(x2, y2, 0.0)),
            bool(args.get("construction", False)),
        )
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_index": idx}

    if op == "add_arc":
        cx = float(args.get("x", 0.0))
        cy = float(args.get("y", 0.0))
        radius = float(args.get("radius", 5.0))
        start_deg = float(args.get("start_angle", 0.0))
        end_deg = float(args.get("end_angle", 180.0))
        circle = part_mod.Circle(fc.Vector(cx, cy, 0.0), fc.Vector(0.0, 0.0, 1.0), radius)
        arc = part_mod.ArcOfCircle(circle, math.radians(start_deg), math.radians(end_deg))
        idx = sketch.addGeometry(arc, False)
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_index": idx}

    if op == "add_polygon":
        cx = float(args.get("x", 0.0))
        cy = float(args.get("y", 0.0))
        radius = float(args.get("radius", 10.0))
        sides = max(3, int(args.get("sides", 6)))
        pts = [
            fc.Vector(
                cx + radius * math.cos(2.0 * math.pi * i / sides),
                cy + radius * math.sin(2.0 * math.pi * i / sides),
                0.0,
            )
            for i in range(sides)
        ]
        idx = []
        for i in range(sides):
            idx.append(sketch.addGeometry(part_mod.LineSegment(pts[i], pts[(i + 1) % sides]), False))
        for i in range(sides):
            sketch.addConstraint(
                sketcher_mod.Constraint("Coincident", idx[i], 2, idx[(i + 1) % sides], 1)
            )
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_indices": idx, "sides": sides}

    if op == "add_slot":
        x = float(args.get("x", 0.0))
        y = float(args.get("y", 0.0))
        length = float(args.get("length", 20.0))
        width = float(args.get("width", 6.0))
        r = width / 2.0
        half = max(0.0, (length - width) / 2.0)
        p_tl = fc.Vector(x - half, y + r, 0.0)
        p_tr = fc.Vector(x + half, y + r, 0.0)
        p_br = fc.Vector(x + half, y - r, 0.0)
        p_bl = fc.Vector(x - half, y - r, 0.0)
        c_left = part_mod.Circle(fc.Vector(x - half, y, 0.0), fc.Vector(0, 0, 1), r)
        c_right = part_mod.Circle(fc.Vector(x + half, y, 0.0), fc.Vector(0, 0, 1), r)
        idx = [
            sketch.addGeometry(part_mod.LineSegment(p_tl, p_tr), False),
            sketch.addGeometry(part_mod.ArcOfCircle(c_right, -math.pi / 2.0, math.pi / 2.0), False),
            sketch.addGeometry(part_mod.LineSegment(p_br, p_bl), False),
            sketch.addGeometry(part_mod.ArcOfCircle(c_left, math.pi / 2.0, 3.0 * math.pi / 2.0), False),
        ]
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "geometry_indices": idx}

    if op == "add_constraint":
        constraint_type = str(args.get("constraint_type") or "").strip()
        if not constraint_type:
            raise ValueError("constraint_type is required")
        constraint_args = list(args.get("constraint_args") or [])
        c_idx = sketch.addConstraint(sketcher_mod.Constraint(constraint_type, *constraint_args))
        doc.recompute()
        return {"operation": op, "sketch_name": sketch.Name, "constraint_index": c_idx, "type": constraint_type}

    if op == "close_and_recompute":
        doc.recompute()
        return {
            "operation": op,
            "sketch_name": sketch.Name,
            "geometry_count": getattr(sketch, "GeometryCount", 0),
            "constraint_count": getattr(sketch, "ConstraintCount", 0),
            "fully_constrained": getattr(sketch, "FullyConstrained", None),
        }

    raise ValueError(f"Unknown Sketcher operation: {op!r}")
