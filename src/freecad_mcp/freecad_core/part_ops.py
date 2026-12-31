"""Part workbench operations: primitives, booleans (incl. section), transforms, dress-ups."""

from __future__ import annotations

import math
from typing import Any

from .document_ops import get_active_document
from .selection import UniversalSelector, normalize_subelements


def _vector(fc: Any, x: float, y: float, z: float) -> Any:
    return fc.Vector(float(x), float(y), float(z))


def _placement(fc: Any, x: float, y: float, z: float) -> Any:
    return fc.Placement(_vector(fc, x, y, z), fc.Rotation(0, 0, 0))


def _axis_vector(fc: Any, axis: str) -> Any:
    a = axis.strip().lower()
    if a == "x":
        return _vector(fc, 1, 0, 0)
    if a == "y":
        return _vector(fc, 0, 1, 0)
    return _vector(fc, 0, 0, 1)


def _plane_normal(fc: Any, plane: str) -> Any:
    p = plane.strip().upper()
    if p == "XY":
        return _vector(fc, 0, 0, 1)
    if p == "XZ":
        return _vector(fc, 0, 1, 0)
    if p == "YZ":
        return _vector(fc, 1, 0, 0)
    raise ValueError(f"Invalid plane {plane!r}. Expected XY, XZ, or YZ.")


def _require_object(doc: Any, name: str) -> Any:
    obj = doc.getObject(name)
    if obj is None:
        raise ValueError(f"Object not found: {name}")
    return obj


def handle_part_operation(
    fc: Any,
    part_mod: Any,
    args: dict[str, Any],
    *,
    gui_module: Any = None,
    selector: UniversalSelector | None = None,
) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()
    doc = get_active_document(fc, auto_create=op in ("box", "cylinder", "sphere", "cone", "torus", "wedge"))

    x = float(args.get("x", 0.0))
    y = float(args.get("y", 0.0))
    z = float(args.get("z", 0.0))

    # --- Primitives ---
    if op == "box":
        name = str(args.get("name") or "Box")
        obj = doc.addObject("Part::Box", name)
        obj.Length = float(args.get("length", 10.0))
        obj.Width = float(args.get("width", 10.0))
        obj.Height = float(args.get("height", 10.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "dimensions": [obj.Length, obj.Width, obj.Height]}

    if op == "cylinder":
        name = str(args.get("name") or "Cylinder")
        obj = doc.addObject("Part::Cylinder", name)
        obj.Radius = float(args.get("radius", 5.0))
        obj.Height = float(args.get("height", 10.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "radius": obj.Radius, "height": obj.Height}

    if op == "sphere":
        name = str(args.get("name") or "Sphere")
        obj = doc.addObject("Part::Sphere", name)
        obj.Radius = float(args.get("radius", 5.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "radius": obj.Radius}

    if op == "cone":
        name = str(args.get("name") or "Cone")
        obj = doc.addObject("Part::Cone", name)
        obj.Radius1 = float(args.get("radius1", 5.0))
        obj.Radius2 = float(args.get("radius2", 2.0))
        obj.Height = float(args.get("height", 10.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "radius1": obj.Radius1, "radius2": obj.Radius2, "height": obj.Height}

    if op == "torus":
        name = str(args.get("name") or "Torus")
        obj = doc.addObject("Part::Torus", name)
        obj.Radius1 = float(args.get("radius1", 10.0))
        obj.Radius2 = float(args.get("radius2", 3.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "radius1": obj.Radius1, "radius2": obj.Radius2}

    if op == "wedge":
        name = str(args.get("name") or "Wedge")
        obj = doc.addObject("Part::Wedge", name)
        obj.Xmin = float(args.get("xmin", 0.0))
        obj.Ymin = float(args.get("ymin", 0.0))
        obj.Zmin = float(args.get("zmin", 0.0))
        obj.X2min = float(args.get("x2min", 2.0))
        obj.Z2min = float(args.get("z2min", 2.0))
        obj.Xmax = float(args.get("xmax", args.get("length", 10.0)))
        obj.Ymax = float(args.get("ymax", args.get("width", 10.0)))
        obj.Zmax = float(args.get("zmax", args.get("height", 10.0)))
        obj.X2max = float(args.get("x2max", 8.0))
        obj.Z2max = float(args.get("z2max", 8.0))
        obj.Placement = _placement(fc, x, y, z)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name}

    # --- Booleans ---
    if op == "fuse":
        names = list(args.get("objects") or [])
        if len(names) < 2:
            raise ValueError("objects must contain at least 2 object names for fuse")
        objs = [_require_object(doc, n) for n in names]
        name = str(args.get("name") or "Fusion")
        if len(objs) == 2:
            feat = doc.addObject("Part::Fuse", name)
            feat.Base = objs[0]
            feat.Tool = objs[1]
        else:
            feat = doc.addObject("Part::MultiFuse", name)
            feat.Shapes = objs
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "sources": names}

    if op == "cut":
        base_name = str(args.get("base") or "").strip()
        tool_names = list(args.get("tools") or [])
        if not base_name or not tool_names:
            names = list(args.get("objects") or [])
            if len(names) >= 2:
                base_name = base_name or names[0]
                tool_names = tool_names or names[1:]
        if not base_name or not tool_names:
            raise ValueError("base and tools (or objects with >=2 entries) are required for cut")
        current = _require_object(doc, base_name)
        name = str(args.get("name") or "Cut")
        for idx, tname in enumerate(tool_names):
            tool_obj = _require_object(doc, tname)
            feat_name = name if idx == len(tool_names) - 1 else f"{name}_step{idx + 1}"
            cut_obj = doc.addObject("Part::Cut", feat_name)
            cut_obj.Base = current
            cut_obj.Tool = tool_obj
            current = cut_obj
        doc.recompute()
        return {"operation": op, "object_name": current.Name, "base": base_name, "tools": tool_names}

    if op == "common":
        names = list(args.get("objects") or [])
        if len(names) < 2:
            raise ValueError("objects must contain at least 2 object names for common")
        objs = [_require_object(doc, n) for n in names]
        name = str(args.get("name") or "Common")
        if len(objs) == 2:
            feat = doc.addObject("Part::Common", name)
            feat.Base = objs[0]
            feat.Tool = objs[1]
        else:
            feat = doc.addObject("Part::MultiCommon", name)
            feat.Shapes = objs
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "sources": names}

    if op == "section":
        # Real implementation (replaces placeholder in contextform/freecad-mcp)
        base_name = str(args.get("base") or "").strip()
        tool_names = list(args.get("tools") or [])
        names = list(args.get("objects") or [])
        if not base_name and len(names) >= 2:
            base_name = names[0]
            tool_obj_name = names[1]
        elif base_name and tool_names:
            tool_obj_name = tool_names[0]
        else:
            raise ValueError("Provide base & tools (or objects=[obj1, obj2]) for section")
        obj1 = _require_object(doc, base_name)
        obj2 = _require_object(doc, tool_obj_name)
        name = str(args.get("name") or "Section")
        section_shape = obj1.Shape.section(obj2.Shape)
        feat = doc.addObject("Part::Feature", name)
        feat.Shape = section_shape
        doc.recompute()
        return {
            "operation": op,
            "object_name": feat.Name,
            "sources": [base_name, tool_obj_name],
            "edges": len(getattr(section_shape, "Edges", ())),
        }

    # --- Transforms ---
    if op == "move":
        obj_name = str(args.get("object_name") or args.get("name") or "")
        obj = _require_object(doc, obj_name)
        relative = bool(args.get("relative", False))
        delta = _vector(fc, x, y, z)
        if relative:
            base = obj.Placement.Base
            obj.Placement.Base = _vector(fc, base.x + x, base.y + y, base.z + z)
        else:
            obj.Placement.Base = delta
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "position": [obj.Placement.Base.x, obj.Placement.Base.y, obj.Placement.Base.z]}

    if op == "rotate":
        obj_name = str(args.get("object_name") or args.get("name") or "")
        obj = _require_object(doc, obj_name)
        axis = _axis_vector(fc, str(args.get("axis", "z")))
        angle = float(args.get("angle", 90.0))
        center = _vector(fc, x, y, z)
        rot_placement = fc.Placement(_vector(fc, 0, 0, 0), fc.Rotation(axis, angle), center)
        obj.Placement = rot_placement.multiply(obj.Placement)
        doc.recompute()
        return {"operation": op, "object_name": obj.Name, "axis": args.get("axis", "z"), "angle": angle}

    if op == "scale":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        factor = float(args.get("scale_factor", 1.5))
        sx = float(args.get("scale_x", factor))
        sy = float(args.get("scale_y", factor))
        sz = float(args.get("scale_z", factor))
        mat = fc.Matrix()
        mat.scale(sx, sy, sz)
        scaled = obj.Shape.transformGeometry(mat)
        name = str(args.get("name") or f"{obj.Name}_Scaled")
        feat = doc.addObject("Part::Feature", name)
        feat.Shape = scaled
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "scale": [sx, sy, sz]}

    if op == "mirror":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        plane = str(args.get("plane", "YZ")).upper()
        normal = _plane_normal(fc, plane)
        base_pt = _vector(fc, x, y, z)
        mirrored = obj.Shape.mirror(base_pt, normal)
        name = str(args.get("name") or f"{obj.Name}_Mirror_{plane}")
        feat = doc.addObject("Part::Feature", name)
        feat.Shape = mirrored
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "plane": plane}

    if op == "copy":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        name = str(args.get("name") or f"{obj.Name}_Copy")
        feat = doc.addObject("Part::Feature", name)
        feat.Shape = obj.Shape.copy()
        feat.Placement = _placement(fc, x, y, z) if any(k in args for k in ("x", "y", "z")) else obj.Placement
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "source": obj.Name}

    if op == "linear_array":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        count = max(1, int(args.get("count", 3)))
        spacing = float(args.get("spacing", 10.0))
        axis_name = str(args.get("axis", "x")).lower()
        dx, dy, dz = (spacing, 0.0, 0.0) if axis_name == "x" else (0.0, spacing, 0.0) if axis_name == "y" else (0.0, 0.0, spacing)
        created = []
        base_name = str(args.get("name") or f"{obj.Name}_LinArr")
        for i in range(count):
            copy_obj = doc.addObject("Part::Feature", f"{base_name}_{i + 1}")
            copy_obj.Shape = obj.Shape.copy()
            copy_obj.Placement = _placement(fc, i * dx, i * dy, i * dz).multiply(obj.Placement)
            created.append(copy_obj.Name)
        doc.recompute()
        return {"operation": op, "objects": created, "count": count, "spacing": spacing, "axis": axis_name}

    if op == "polar_array":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        count = max(1, int(args.get("count", 4)))
        total_angle = float(args.get("angle", 360.0))
        axis_name = str(args.get("axis", "z")).lower()
        axis = _axis_vector(fc, axis_name)
        step = total_angle / count if math.isclose(total_angle % 360.0, 0.0) else total_angle / max(1, count - 1)
        center = _vector(fc, x, y, z)
        created = []
        base_name = str(args.get("name") or f"{obj.Name}_PolArr")
        for i in range(count):
            copy_obj = doc.addObject("Part::Feature", f"{base_name}_{i + 1}")
            copy_obj.Shape = obj.Shape.copy()
            rot = fc.Placement(_vector(fc, 0, 0, 0), fc.Rotation(axis, i * step), center)
            copy_obj.Placement = rot.multiply(obj.Placement)
            created.append(copy_obj.Name)
        doc.recompute()
        return {"operation": op, "objects": created, "count": count, "angle": total_angle, "axis": axis_name}

    # --- Advanced Shape Creation ---
    if op == "extrude":
        source_name = str(args.get("sketch_name") or args.get("object_name") or "")
        source = _require_object(doc, source_name)
        length = float(args.get("length", 10.0))
        axis_name = str(args.get("axis", "z")).lower()
        vec = _axis_vector(fc, axis_name)
        name = str(args.get("name") or f"{source.Name}_Extrude")
        ext = doc.addObject("Part::Extrusion", name)
        ext.Base = source
        ext.Dir = _vector(fc, vec.x * length, vec.y * length, vec.z * length)
        ext.Solid = bool(args.get("solid", True))
        doc.recompute()
        return {"operation": op, "object_name": ext.Name, "length": length, "axis": axis_name}

    if op == "revolve":
        source_name = str(args.get("sketch_name") or args.get("object_name") or "")
        source = _require_object(doc, source_name)
        angle = float(args.get("angle", 360.0))
        axis_name = str(args.get("axis", "z")).lower()
        name = str(args.get("name") or f"{source.Name}_Revolve")
        rev = doc.addObject("Part::Revolution", name)
        rev.Source = source
        rev.Axis = _axis_vector(fc, axis_name)
        rev.Base = _vector(fc, x, y, z)
        rev.Angle = angle
        rev.Solid = bool(args.get("solid", True))
        doc.recompute()
        return {"operation": op, "object_name": rev.Name, "angle": angle, "axis": axis_name}

    if op == "loft":
        sketches = list(args.get("sketches") or [])
        if len(sketches) < 2:
            raise ValueError("sketches must contain at least 2 objects for loft")
        objs = [_require_object(doc, n) for n in sketches]
        name = str(args.get("name") or "Loft")
        feat = doc.addObject("Part::Loft", name)
        feat.Sections = objs
        feat.Solid = bool(args.get("solid", True))
        feat.Ruled = bool(args.get("ruled", False))
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "sections": sketches}

    if op == "sweep":
        profile_name = str(args.get("profile_sketch") or "")
        path_name = str(args.get("path_sketch") or "")
        profile = _require_object(doc, profile_name)
        path = _require_object(doc, path_name)
        name = str(args.get("name") or "Sweep")
        feat = doc.addObject("Part::Sweep", name)
        feat.Sections = [profile]
        feat.Spine = path
        feat.Solid = bool(args.get("solid", True))
        feat.Frenet = bool(args.get("frenet", True))
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "profile": profile_name, "path": path_name}

    # --- Dress-ups (explicit edges, all_edges, or GUI interactive selection) ---
    if op in ("fillet", "chamfer"):
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        radius = float(args.get("radius", args.get("distance", 1.0)))
        edge_names = normalize_subelements(args.get("edges"), "Edge")
        all_edges = bool(args.get("all_edges", False))

        if not edge_names and all_edges:
            total = len(getattr(obj.Shape, "Edges", ()))
            edge_names = [f"Edge{i}" for i in range(1, total + 1)]

        if not edge_names:
            if gui_module is not None and selector is not None:
                return selector.request_selection(
                    tool_name="part_operations",
                    selection_type="edges",
                    object_name=obj.Name,
                    message=f"Select edges on '{obj.Name}' to apply {op} ({radius} mm).",
                    hints="Hold Ctrl/Cmd to select multiple edges.",
                    gui_module=gui_module,
                    doc=doc,
                    original_args=args,
                )
            raise ValueError(
                f"edges or all_edges=true is required for {op} in headless mode."
            )

        edge_indices = [int(name[4:]) for name in edge_names]
        name = str(args.get("name") or f"{obj.Name}_{op.capitalize()}")
        if op == "fillet":
            feat = doc.addObject("Part::Fillet", name)
            feat.Base = obj
            feat.Edges = [(idx, radius, radius) for idx in edge_indices]
        else:
            feat = doc.addObject("Part::Chamfer", name)
            feat.Base = obj
            feat.Edges = [(idx, radius, radius) for idx in edge_indices]
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "edges": edge_names, "size": radius}

    if op == "thickness":
        obj_name = str(args.get("object_name") or "")
        obj = _require_object(doc, obj_name)
        thickness = float(args.get("thickness", 2.0))
        face_names = normalize_subelements(args.get("faces"), "Face")
        if not face_names:
            if gui_module is not None and selector is not None:
                return selector.request_selection(
                    tool_name="part_operations",
                    selection_type="faces",
                    object_name=obj.Name,
                    message=f"Select open face(s) on '{obj.Name}' for thickness ({thickness} mm).",
                    gui_module=gui_module,
                    doc=doc,
                    original_args=args,
                )
            raise ValueError("faces is required for thickness in headless mode.")
        name = str(args.get("name") or f"{obj.Name}_Thickness")
        feat = doc.addObject("Part::Thickness", name)
        feat.Faces = (obj, face_names)
        feat.Value = thickness
        feat.Mode = 0
        feat.Join = 2
        doc.recompute()
        return {"operation": op, "object_name": feat.Name, "faces": face_names, "thickness": thickness}

    raise ValueError(f"Unknown Part operation: {op!r}")
