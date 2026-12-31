"""Export and import operations (STEP, STL, OBJ, IGES, BREP, 3MF, SVG, FCStd)."""

from __future__ import annotations

import importlib
import math
from pathlib import Path
from typing import Any

from .document_ops import get_active_document


def _resolve_objects(doc: Any, object_names: list[str] | None) -> list[Any]:
    if object_names:
        objs = []
        for name in object_names:
            obj = doc.getObject(name)
            if obj is None:
                raise ValueError(f"Object not found: {name}")
            objs.append(obj)
        return objs
    return [o for o in getattr(doc, "Objects", ()) if hasattr(o, "Shape")]


def _project_point(pt: tuple[float, float, float], view: str) -> tuple[float, float]:
    x, y, z = pt
    v = view.lower()
    if v == "top":
        return (x, -y)
    if v == "front":
        return (x, -z)
    if v == "right":
        return (y, -z)
    if v == "left":
        return (-y, -z)
    if v == "rear" or v == "back":
        return (-x, -z)
    if v == "bottom":
        return (x, y)
    # Isometric projection
    cos30 = math.cos(math.radians(30.0))
    sin30 = math.sin(math.radians(30.0))
    return ((x - y) * cos30, (x + y) * sin30 - z)


def render_shapes_to_svg(
    objects: list[Any],
    *,
    width: int = 800,
    height: int = 600,
    view: str = "isometric",
    background: str = "#f8fafc",
) -> str:
    """Render shapes to a clean SVG wireframe preview without requiring FreeCADGui."""
    segments: list[tuple[tuple[float, float], tuple[float, float]]] = []
    all_pts: list[tuple[float, float]] = []

    for obj in objects:
        shape = getattr(obj, "Shape", None)
        if shape is None:
            continue
        used_edges = False
        edges = getattr(shape, "Edges", ()) or ()
        for edge in edges:
            try:
                pts3d = edge.discretize(Number=10)
            except Exception:
                try:
                    pts3d = [v.Point for v in getattr(edge, "Vertexes", ())]
                except Exception:
                    pts3d = []
            if len(pts3d) >= 2:
                used_edges = True
                pts2d = [_project_point((float(p.x), float(p.y), float(p.z)), view) for p in pts3d]
                all_pts.extend(pts2d)
                for a, b in zip(pts2d, pts2d[1:]):
                    segments.append((a, b))

        if not used_edges and getattr(shape, "BoundBox", None) is not None:
            bb = shape.BoundBox
            corners = [
                (bb.XMin, bb.YMin, bb.ZMin),
                (bb.XMax, bb.YMin, bb.ZMin),
                (bb.XMax, bb.YMax, bb.ZMin),
                (bb.XMin, bb.YMax, bb.ZMin),
                (bb.XMin, bb.YMin, bb.ZMax),
                (bb.XMax, bb.YMin, bb.ZMax),
                (bb.XMax, bb.YMax, bb.ZMax),
                (bb.XMin, bb.YMax, bb.ZMax),
            ]
            proj = [_project_point(c, view) for c in corners]
            all_pts.extend(proj)
            box_edges = [
                (0, 1), (1, 2), (2, 3), (3, 0),
                (4, 5), (5, 6), (6, 7), (7, 4),
                (0, 4), (1, 5), (2, 6), (3, 7),
            ]
            for i, j in box_edges:
                segments.append((proj[i], proj[j]))

    if not all_pts:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
            f'<rect width="100%" height="100%" fill="{background}"/>'
            f'<text x="{width // 2}" y="{height // 2}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="16" fill="#475569">'
            f'Empty FreeCAD document (headless SVG preview)</text></svg>'
        )

    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    span_x = max(max_x - min_x, 1e-6)
    span_y = max(max_y - min_y, 1e-6)
    pad = 40.0
    scale = min((width - 2 * pad) / span_x, (height - 2 * pad) / span_y)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0

    def map_pt(p: tuple[float, float]) -> tuple[float, float]:
        return (width / 2.0 + (p[0] - cx) * scale, height / 2.0 + (p[1] - cy) * scale)

    lines = []
    for a, b in segments:
        ax, ay = map_pt(a)
        bx, by = map_pt(b)
        lines.append(
            f'<line x1="{ax:.2f}" y1="{ay:.2f}" x2="{bx:.2f}" y2="{by:.2f}" '
            f'stroke="#1e293b" stroke-width="1.2" stroke-linecap="round"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">'
        f'<rect width="100%" height="100%" fill="{background}"/>'
        + "".join(lines)
        + f'<text x="16" y="{height - 14}" font-family="sans-serif" font-size="12" fill="#64748b">'
        f'View: {view} (headless SVG wireframe preview, {len(objects)} object(s))</text>'
        "</svg>"
    )


def handle_io_operation(fc: Any, part_mod: Any, args: dict[str, Any]) -> dict[str, Any]:
    op = str(args.get("operation", "")).strip().lower()
    filename = str(args.get("filename") or args.get("path") or "").strip()
    if not filename:
        raise ValueError("filename is required for export/import operations")

    target = Path(filename).expanduser()

    if op == "import_file":
        ext = target.suffix.lower()
        if ext == ".fcstd":
            doc = fc.openDocument(str(target))
            doc.recompute()
            return {"operation": op, "filename": str(target), "document_name": doc.Name}

        doc = get_active_document(fc, auto_create=True)
        if ext in (".step", ".stp", ".iges", ".igs", ".brep", ".brp"):
            shape = part_mod.Shape()
            shape.read(str(target))
            name = str(args.get("name") or target.stem or "Imported")
            obj = doc.addObject("Part::Feature", name)
            obj.Shape = shape
            doc.recompute()
            return {"operation": op, "filename": str(target), "object_name": obj.Name}

        if ext in (".stl", ".obj"):
            mesh_mod = importlib.import_module("Mesh")
            before = {o.Name for o in getattr(doc, "Objects", ())}
            mesh_mod.insert(str(target), doc.Name)
            doc.recompute()
            created = [o.Name for o in getattr(doc, "Objects", ()) if o.Name not in before]
            return {"operation": op, "filename": str(target), "created_objects": created}

        raise ValueError(f"Unsupported import extension: {ext!r}")

    doc = get_active_document(fc)
    objects = _resolve_objects(doc, args.get("objects"))
    if not objects:
        raise ValueError("No exportable objects found in document")

    target.parent.mkdir(parents=True, exist_ok=True)

    if op == "export_step":
        part_mod.export(objects, str(target))
    elif op == "export_iges":
        part_mod.export(objects, str(target))
    elif op == "export_brep":
        if len(objects) == 1:
            objects[0].Shape.exportBrep(str(target))
        else:
            compound = part_mod.makeCompound([o.Shape for o in objects])
            compound.exportBrep(str(target))
    elif op in ("export_stl", "export_obj", "export_3mf"):
        mesh_mod = importlib.import_module("Mesh")
        mesh_mod.export(objects, str(target))
    elif op == "export_svg":
        view = str(args.get("view_type") or "isometric")
        width = int(args.get("width", 800))
        height = int(args.get("height", 600))
        svg_text = None
        for mod_name in ("TechDraw", "Drawing"):
            try:
                proj_mod = importlib.import_module(mod_name)
                if hasattr(proj_mod, "projectToSVG") and len(objects) == 1:
                    direction = fc.Vector(1, 1, 1) if view == "isometric" else fc.Vector(0, 0, 1)
                    body = proj_mod.projectToSVG(objects[0].Shape, direction)
                    svg_text = (
                        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">'
                        f"{body}</svg>"
                    )
                    break
            except Exception:
                continue
        if svg_text is None:
            svg_text = render_shapes_to_svg(objects, width=width, height=height, view=view)
        target.write_text(svg_text, encoding="utf-8")
    else:
        raise ValueError(f"Unknown export/import operation: {op!r}")

    return {
        "operation": op,
        "filename": str(target),
        "exported_objects": [o.Name for o in objects],
        "size_bytes": target.stat().st_size if target.exists() else 0,
    }
