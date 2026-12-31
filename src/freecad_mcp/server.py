"""Antigravity FreeCAD MCP server built on the official MCP Python SDK v2."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Literal

from mcp import types
from mcp.server import MCPServer

from . import __version__
from .backends import AutoBackend, FreeCADBackend, GuiSocketBackend, HeadlessBackend
from .config import ServerConfig
from .protocol import EngineResponse

logger = logging.getLogger(__name__)


def _build_default_backend(config: ServerConfig) -> AutoBackend:
    return AutoBackend(
        config=config,
        gui_backend=GuiSocketBackend(config),
        headless_backend=HeadlessBackend(config),
    )


def _format_response(resp: EngineResponse) -> list[types.TextContent | types.ImageContent]:
    items: list[types.TextContent | types.ImageContent] = [
        types.TextContent(type="text", text=resp.to_json_text())
    ]
    if resp.image_base64:
        items.append(
            types.ImageContent(
                type="image",
                data=resp.image_base64,
                mime_type=resp.image_mime or "image/png",
            )
        )
    return items


def create_server(
    config: ServerConfig | None = None,
    backend: FreeCADBackend | None = None,
) -> MCPServer:
    """Create and configure the FreeCAD MCPServer v2 instance."""
    cfg = config or ServerConfig.from_env()
    active_backend = backend or _build_default_backend(cfg)

    @asynccontextmanager
    async def lifespan(_app: MCPServer) -> AsyncIterator[None]:
        logger.info("Starting antigravity-freecad-mcp v%s (mode=%s)", __version__, cfg.mode)
        try:
            yield
        finally:
            await active_backend.close()
            logger.info("Stopped antigravity-freecad-mcp cleanly")

    mcp = MCPServer(
        name="freecad",
        title="FreeCAD MCP (Dual-Mode)",
        description=(
            "Dual-mode FreeCAD automation server supporting live GUI workbench sockets "
            "and persistent headless freecadcmd execution, inspired by contextform/freecad-mcp."
        ),
        instructions=(
            "Units are millimeters (mm) and degrees by default. Start by calling "
            "`check_connection` to see whether FreeCAD is running in GUI or headless mode. "
            "Prefer `sketch_operations` + `partdesign_operations` for parametric CAD parts "
            "and validate solids with `measure_operations(operation='check_geometry')` before exporting."
        ),
        version=__version__,
        lifespan=lifespan,
    )

    @mcp.tool(
        name="check_connection",
        description=(
            "Check FreeCAD connectivity and report configured mode (auto/gui/headless), "
            "active backend, FreeCAD version, GUI availability, and open documents."
        ),
    )
    async def check_connection() -> str:
        status = await active_backend.get_status()
        return json.dumps(status, ensure_ascii=False, indent=2)

    @mcp.tool(
        name="document_operations",
        description=(
            "Manage FreeCAD documents and inspect objects: create, open, save, save_as, close, "
            "list_documents, set_active, list_objects, get_object_info, delete_object, undo, redo, recompute."
        ),
    )
    async def document_operations(
        operation: Literal[
            "create",
            "open",
            "save",
            "save_as",
            "close",
            "list_documents",
            "set_active",
            "list_objects",
            "get_object_info",
            "delete_object",
            "undo",
            "redo",
            "recompute",
        ],
        document_name: str | None = None,
        filename: str | None = None,
        object_name: str | None = None,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {"operation": operation}
        if document_name is not None:
            args["document_name"] = document_name
        if filename is not None:
            args["filename"] = filename
        if object_name is not None:
            args["object_name"] = object_name
        return _format_response(await active_backend.execute("document_operations", args))

    @mcp.tool(
        name="part_operations",
        description=(
            "Create and manipulate Part workbench solids: primitives (box, cylinder, sphere, cone, "
            "torus, wedge), booleans (fuse, cut, common, section), transforms (move, rotate, scale, "
            "mirror, copy, linear_array, polar_array), and advanced ops (extrude, revolve, loft, "
            "sweep, fillet, chamfer, thickness). All dimensions in mm, angles in degrees."
        ),
    )
    async def part_operations(
        operation: Literal[
            "box",
            "cylinder",
            "sphere",
            "cone",
            "torus",
            "wedge",
            "fuse",
            "cut",
            "common",
            "section",
            "move",
            "rotate",
            "scale",
            "mirror",
            "copy",
            "linear_array",
            "polar_array",
            "extrude",
            "revolve",
            "loft",
            "sweep",
            "fillet",
            "chamfer",
            "thickness",
        ],
        name: str | None = None,
        object_name: str | None = None,
        objects: list[str] | None = None,
        base: str | None = None,
        tools: list[str] | None = None,
        length: float = 10.0,
        width: float = 10.0,
        height: float = 10.0,
        radius: float = 5.0,
        radius1: float = 10.0,
        radius2: float = 3.0,
        thickness: float = 2.0,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        relative: bool = False,
        axis: Literal["x", "y", "z"] = "z",
        plane: Literal["XY", "XZ", "YZ"] = "YZ",
        angle: float = 90.0,
        scale_factor: float = 1.5,
        count: int = 3,
        spacing: float = 10.0,
        sketch_name: str | None = None,
        sketches: list[str] | None = None,
        profile_sketch: str | None = None,
        path_sketch: str | None = None,
        edges: list[int | str] | None = None,
        faces: list[int | str] | None = None,
        all_edges: bool = False,
        solid: bool = True,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {
            "operation": operation,
            "length": length,
            "width": width,
            "height": height,
            "radius": radius,
            "radius1": radius1,
            "radius2": radius2,
            "thickness": thickness,
            "x": x,
            "y": y,
            "z": z,
            "relative": relative,
            "axis": axis,
            "plane": plane,
            "angle": angle,
            "scale_factor": scale_factor,
            "count": count,
            "spacing": spacing,
            "all_edges": all_edges,
            "solid": solid,
        }
        for key, val in (
            ("name", name),
            ("object_name", object_name),
            ("objects", objects),
            ("base", base),
            ("tools", tools),
            ("sketch_name", sketch_name),
            ("sketches", sketches),
            ("profile_sketch", profile_sketch),
            ("path_sketch", path_sketch),
            ("edges", edges),
            ("faces", faces),
        ):
            if val is not None:
                args[key] = val
        return _format_response(await active_backend.execute("part_operations", args))

    @mcp.tool(
        name="sketch_operations",
        description=(
            "Create and populate parametric 2D sketches in Sketcher: create_sketch, add_rectangle, "
            "add_circle, add_line, add_arc, add_polygon, add_slot, add_constraint, close_and_recompute."
        ),
    )
    async def sketch_operations(
        operation: Literal[
            "create_sketch",
            "add_rectangle",
            "add_circle",
            "add_line",
            "add_arc",
            "add_polygon",
            "add_slot",
            "add_constraint",
            "close_and_recompute",
        ],
        name: str | None = None,
        sketch_name: str | None = None,
        body_name: str | None = None,
        plane: Literal["XY", "XZ", "YZ"] = "XY",
        offset: float = 0.0,
        x: float = 0.0,
        y: float = 0.0,
        x1: float | None = None,
        y1: float | None = None,
        x2: float | None = None,
        y2: float | None = None,
        width: float = 10.0,
        height: float = 10.0,
        length: float = 20.0,
        radius: float = 5.0,
        sides: int = 6,
        start_angle: float = 0.0,
        end_angle: float = 180.0,
        centered: bool = False,
        construction: bool = False,
        constraint_type: str | None = None,
        constraint_args: list[Any] | None = None,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {
            "operation": operation,
            "plane": plane,
            "offset": offset,
            "x": x,
            "y": y,
            "width": width,
            "height": height,
            "length": length,
            "radius": radius,
            "sides": sides,
            "start_angle": start_angle,
            "end_angle": end_angle,
            "centered": centered,
            "construction": construction,
        }
        for key, val in (
            ("name", name),
            ("sketch_name", sketch_name),
            ("body_name", body_name),
            ("x1", x1),
            ("y1", y1),
            ("x2", x2),
            ("y2", y2),
            ("constraint_type", constraint_type),
            ("constraint_args", constraint_args),
        ):
            if val is not None:
                args[key] = val
        return _format_response(await active_backend.execute("sketch_operations", args))

    @mcp.tool(
        name="partdesign_operations",
        description=(
            "Create parametric PartDesign features inside a Body: create_body, pad, pocket, "
            "revolution, groove, loft, subtractive_loft, additive_pipe (sweep), subtractive_pipe "
            "(subtractive_sweep), fillet, chamfer, draft, thickness, hole, counterbore, countersink, "
            "mirror, linear_pattern, polar_pattern, rectangular_pattern."
        ),
    )
    async def partdesign_operations(
        operation: Literal[
            "create_body",
            "pad",
            "pocket",
            "revolution",
            "groove",
            "loft",
            "subtractive_loft",
            "additive_pipe",
            "sweep",
            "subtractive_pipe",
            "subtractive_sweep",
            "fillet",
            "chamfer",
            "draft",
            "thickness",
            "hole",
            "counterbore",
            "countersink",
            "mirror",
            "linear_pattern",
            "polar_pattern",
            "rectangular_pattern",
        ],
        name: str | None = None,
        body_name: str | None = None,
        sketch_name: str | None = None,
        object_name: str | None = None,
        feature_name: str | None = None,
        sketches: list[str] | None = None,
        profile_sketch: str | None = None,
        path_sketch: str | None = None,
        length: float = 10.0,
        depth: float = 10.0,
        radius: float = 1.0,
        distance: float = 1.0,
        angle: float = 360.0,
        thickness: float = 2.0,
        diameter: float = 6.0,
        cut_diameter: float | None = None,
        cut_depth: float | None = None,
        countersink_angle: float | None = None,
        axis: Literal["x", "y", "z"] = "x",
        axis_x: Literal["x", "y", "z"] = "x",
        axis_y: Literal["x", "y", "z"] = "y",
        plane: Literal["XY", "XZ", "YZ"] = "YZ",
        count: int = 3,
        count_x: int | None = None,
        count_y: int | None = None,
        spacing: float = 10.0,
        spacing_x: float | None = None,
        spacing_y: float | None = None,
        edges: list[int | str] | None = None,
        faces: list[int | str] | None = None,
        all_edges: bool = False,
        reversed: bool = False,
        midplane: bool = False,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {
            "operation": operation,
            "length": length,
            "depth": depth,
            "radius": radius,
            "distance": distance,
            "angle": angle,
            "thickness": thickness,
            "diameter": diameter,
            "axis": axis,
            "axis_x": axis_x,
            "axis_y": axis_y,
            "plane": plane,
            "count": count,
            "spacing": spacing,
            "all_edges": all_edges,
            "reversed": reversed,
            "midplane": midplane,
        }
        for key, val in (
            ("name", name),
            ("body_name", body_name),
            ("sketch_name", sketch_name),
            ("object_name", object_name),
            ("feature_name", feature_name),
            ("sketches", sketches),
            ("profile_sketch", profile_sketch),
            ("path_sketch", path_sketch),
            ("cut_diameter", cut_diameter),
            ("cut_depth", cut_depth),
            ("countersink_angle", countersink_angle),
            ("count_x", count_x),
            ("count_y", count_y),
            ("spacing_x", spacing_x),
            ("spacing_y", spacing_y),
            ("edges", edges),
            ("faces", faces),
        ):
            if val is not None:
                args[key] = val
        return _format_response(await active_backend.execute("partdesign_operations", args))

    @mcp.tool(
        name="export_import_operations",
        description=(
            "Export or import CAD files: export_step, export_stl, export_obj, export_iges, "
            "export_brep, export_3mf, export_svg (works headless too), and import_file "
            "(.fcstd, .step/.stp, .iges/.igs, .brep, .stl, .obj)."
        ),
    )
    async def export_import_operations(
        operation: Literal[
            "export_step",
            "export_stl",
            "export_obj",
            "export_iges",
            "export_brep",
            "export_3mf",
            "export_svg",
            "import_file",
        ],
        filename: str,
        objects: list[str] | None = None,
        name: str | None = None,
        view_type: Literal["top", "front", "left", "right", "rear", "bottom", "isometric"] = "isometric",
        width: int = 800,
        height: int = 600,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {
            "operation": operation,
            "filename": filename,
            "view_type": view_type,
            "width": width,
            "height": height,
        }
        if objects is not None:
            args["objects"] = objects
        if name is not None:
            args["name"] = name
        return _format_response(await active_backend.execute("export_import_operations", args))

    @mcp.tool(
        name="measure_operations",
        description=(
            "Inspect geometry metrics and validity: distance, volume, surface_area, "
            "bounding_box, center_of_mass, mass_properties (optional density_g_cm3), check_geometry."
        ),
    )
    async def measure_operations(
        operation: Literal[
            "distance",
            "volume",
            "surface_area",
            "bounding_box",
            "center_of_mass",
            "mass_properties",
            "check_geometry",
        ],
        object_name: str | None = None,
        object1: str | None = None,
        object2: str | None = None,
        objects: list[str] | None = None,
        density_g_cm3: float | None = None,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {"operation": operation}
        for key, val in (
            ("object_name", object_name),
            ("object1", object1),
            ("object2", object2),
            ("objects", objects),
            ("density_g_cm3", density_g_cm3),
        ):
            if val is not None:
                args[key] = val
        return _format_response(await active_backend.execute("measure_operations", args))

    @mcp.tool(
        name="view_control",
        description=(
            "Control FreeCAD viewport and visibility: screenshot (returns native PNG ImageContent in GUI mode "
            "or SVG wireframe preview in headless mode), set_view, fit_all, zoom_in, zoom_out, "
            "select_object, clear_selection, get_selection, hide_object, show_object, set_color, "
            "activate_workbench, plus legacy document aliases (create_document, save_document, list_objects, "
            "delete_object, undo, redo)."
        ),
    )
    async def view_control(
        operation: Literal[
            "screenshot",
            "set_view",
            "fit_all",
            "zoom_in",
            "zoom_out",
            "select_object",
            "clear_selection",
            "get_selection",
            "hide_object",
            "show_object",
            "set_color",
            "activate_workbench",
            "create_document",
            "save_document",
            "list_objects",
            "delete_object",
            "undo",
            "redo",
        ],
        width: int = 800,
        height: int = 600,
        view_type: Literal["top", "bottom", "front", "rear", "left", "right", "isometric", "axonometric"] = "isometric",
        background: str = "White",
        factor: float | None = None,
        document_name: str | None = None,
        filename: str | None = None,
        save_path: str | None = None,
        object_name: str | None = None,
        color: list[float] | None = None,
        transparency: int | None = None,
        workbench_name: str | None = None,
    ) -> list[types.TextContent | types.ImageContent]:
        args: dict[str, Any] = {
            "operation": operation,
            "width": width,
            "height": height,
            "view_type": view_type,
            "background": background,
        }
        for key, val in (
            ("factor", factor),
            ("document_name", document_name),
            ("filename", filename),
            ("save_path", save_path),
            ("object_name", object_name),
            ("color", color),
            ("transparency", transparency),
            ("workbench_name", workbench_name),
        ):
            if val is not None:
                args[key] = val
        return _format_response(await active_backend.execute("view_control", args))

    @mcp.tool(
        name="execute_python",
        description=(
            "Execute Python code inside FreeCAD's context (with FreeCAD, App, Part, doc, and "
            "FreeCADGui in GUI mode). Captures stdout/stderr, returns the `result` variable if set, "
            "and optionally recomputes the active document."
        ),
    )
    async def execute_python(
        code: str,
        auto_recompute: bool = True,
    ) -> list[types.TextContent | types.ImageContent]:
        return _format_response(
            await active_backend.execute(
                "execute_python",
                {"code": code, "auto_recompute": auto_recompute},
            )
        )

    @mcp.tool(
        name="continue_selection",
        description=(
            "Resume a pending interactive GUI selection workflow after the user has selected "
            "edges, faces, or objects in FreeCAD."
        ),
    )
    async def continue_selection(
        operation_id: str,
    ) -> list[types.TextContent | types.ImageContent]:
        return _format_response(
            await active_backend.execute(
                "continue_selection",
                {"operation_id": operation_id},
            )
        )

    # --- Resources ---
    @mcp.resource(
        "freecad://status",
        name="freecad_status",
        description="Live status of GUI socket and headless freecadcmd backends.",
        mime_type="application/json",
    )
    async def resource_status() -> str:
        status = await active_backend.get_status()
        return json.dumps(status, ensure_ascii=False, indent=2)

    @mcp.resource(
        "freecad://document/objects",
        name="freecad_document_objects",
        description="Objects in the currently active FreeCAD document.",
        mime_type="application/json",
    )
    async def resource_document_objects() -> str:
        resp = await active_backend.execute("document_operations", {"operation": "list_objects"})
        return resp.to_json_text()

    # --- Prompts ---
    @mcp.prompt(
        name="parametric_part_workflow",
        description="Guided parametric Sketch + PartDesign workflow for creating a verifiable CAD part.",
    )
    def parametric_part_workflow(part_description: str = "a mounting bracket with 4 M5 holes") -> str:
        return (
            f"Design {part_description} in FreeCAD using millimeters (mm).\n"
            "1. Call `check_connection` to confirm GUI or headless backend.\n"
            "2. Create a document (`document_operations`) and a PartDesign Body (`partdesign_operations`).\n"
            "3. Build constrained 2D profiles with `sketch_operations`, then extrude/cut via `pad`/`pocket`/`hole`.\n"
            "4. Verify with `measure_operations(operation='check_geometry')` and `bounding_box`.\n"
            "5. Capture a preview with `view_control(operation='screenshot')`.\n"
            "6. Export STEP/STL only after validation passes."
        )

    @mcp.prompt(
        name="enclosure_design_workflow",
        description="Workflow for designing a printable 3D enclosure with wall thickness and mounting standoffs.",
    )
    def enclosure_design_workflow(
        length_mm: str = "80",
        width_mm: str = "50",
        height_mm: str = "30",
        wall_mm: str = "2.5",
    ) -> str:
        return (
            f"Design a {length_mm} x {width_mm} x {height_mm} mm electronics enclosure "
            f"with {wall_mm} mm walls in FreeCAD.\n"
            "1. Call `check_connection` first.\n"
            "2. Create the outer shell with rounded vertical corners (`fillet`).\n"
            "3. Hollow out the interior (via `thickness` on top face or inner `pocket` offset by wall thickness).\n"
            "4. Add corner PCB standoffs and M3 screw bosses using sketches and `pad`/`hole`.\n"
            "5. Validate solid integrity via `measure_operations(operation='check_geometry')`.\n"
            "6. Preview with `view_control(operation='screenshot')` and offer STEP + STL export."
        )

    return mcp
