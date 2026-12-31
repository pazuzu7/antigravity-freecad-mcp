"""Central command dispatcher shared by GUI workbench and headless worker."""

from __future__ import annotations

import importlib
import traceback
from typing import Any

from .document_ops import handle_document_operation
from .io_ops import handle_io_operation
from .measure_ops import handle_measure_operation
from .part_ops import handle_part_operation
from .partdesign_ops import handle_partdesign_operation
from .python_exec import handle_execute_python
from .selection import UniversalSelector
from .sketch_ops import handle_sketch_operation
from .view_ops import handle_view_operation


class FreeCADDispatcher:
    """Dispatches normalized tool calls against live FreeCAD modules."""

    def __init__(
        self,
        *,
        gui_available: bool = False,
        freecad_module: Any = None,
        part_module: Any = None,
        sketcher_module: Any = None,
        gui_module: Any = None,
    ) -> None:
        self.gui_available = gui_available
        self._fc = freecad_module
        self._part = part_module
        self._sketcher = sketcher_module
        self._gui = gui_module
        self.selector = UniversalSelector()

    def _get_fc(self) -> Any:
        if self._fc is None:
            self._fc = importlib.import_module("FreeCAD")
        return self._fc

    def _get_part(self) -> Any:
        if self._part is None:
            self._part = importlib.import_module("Part")
        return self._part

    def _get_sketcher(self) -> Any:
        if self._sketcher is None:
            self._sketcher = importlib.import_module("Sketcher")
        return self._sketcher

    def _get_gui(self) -> Any:
        if not self.gui_available:
            return None
        if self._gui is None:
            try:
                self._gui = importlib.import_module("FreeCADGui")
            except Exception:
                self._gui = None
        return self._gui

    def dispatch(self, tool_name: str, args: dict[str, Any] | None = None, request_id: str | None = None) -> dict[str, Any]:
        """Execute a tool and return a wire-protocol dictionary."""
        params = dict(args or {})
        try:
            payload = self._route(tool_name, params)
            # Extract binary image payload if present
            image_b64 = None
            image_mime = None
            if isinstance(payload, dict) and "_image_base64" in payload:
                image_b64 = payload.pop("_image_base64")
                image_mime = payload.pop("_image_mime", "image/png")

            ok = True
            error_msg = None
            if isinstance(payload, dict) and payload.get("executed") is False:
                ok = False
                error_msg = payload.get("error")

            resp: dict[str, Any] = {
                "id": request_id,
                "ok": ok,
                "result": payload,
            }
            if error_msg is not None:
                resp["error"] = error_msg
            if image_b64 is not None:
                resp["image_base64"] = image_b64
                resp["image_mime"] = image_mime
            return resp
        except Exception as exc:
            return {
                "id": request_id,
                "ok": False,
                "result": None,
                "error": f"{type(exc).__name__}: {exc}",
                "meta": {"traceback": traceback.format_exc(limit=8)},
            }

    def _route(self, tool_name: str, args: dict[str, Any]) -> Any:
        if tool_name in ("ping", "get_status"):
            fc = self._get_fc()
            version = fc.Version() if hasattr(fc, "Version") else []
            docs = list(fc.listDocuments().keys()) if hasattr(fc, "listDocuments") else []
            active = getattr(fc, "ActiveDocument", None)
            return {
                "alive": True,
                "gui_available": self._get_gui() is not None,
                "freecad_version": ".".join(str(v) for v in version[:3]) if version else "unknown",
                "open_documents": docs,
                "active_document": active.Name if active is not None else None,
            }

        fc = self._get_fc()
        gui = self._get_gui()

        if tool_name == "document_operations":
            return handle_document_operation(fc, args)

        if tool_name == "part_operations":
            return handle_part_operation(
                fc, self._get_part(), args, gui_module=gui, selector=self.selector
            )

        if tool_name == "sketch_operations":
            return handle_sketch_operation(fc, self._get_part(), self._get_sketcher(), args)

        if tool_name == "partdesign_operations":
            return handle_partdesign_operation(fc, args, gui_module=gui, selector=self.selector)

        if tool_name == "export_import_operations":
            return handle_io_operation(fc, self._get_part(), args)

        if tool_name == "measure_operations":
            return handle_measure_operation(fc, args)

        if tool_name == "view_control":
            return handle_view_operation(fc, args, gui_module=gui)

        if tool_name == "execute_python":
            return handle_execute_python(fc, self._get_part(), args, gui_module=gui)

        if tool_name == "continue_selection":
            op_id = str(args.get("operation_id") or "").strip()
            if not op_id:
                raise ValueError("operation_id is required for continue_selection")
            completed = self.selector.complete_selection(op_id, gui_module=gui)
            if "error" in completed:
                raise RuntimeError(completed["error"])
            context = completed["context"]
            selection_data = completed["selection_data"]
            orig_tool = str(context.get("tool") or "")
            orig_args = dict(context.get("original_args") or {})
            sel_type = context.get("type")
            if sel_type == "edges":
                orig_args["edges"] = selection_data.get("sub_names", [])
            elif sel_type == "faces":
                orig_args["faces"] = selection_data.get("sub_names", [])
            elif sel_type == "objects":
                orig_args["objects"] = selection_data.get("elements", [])
            if not orig_args.get(sel_type):
                raise RuntimeError(
                    f"No {sel_type} were selected in FreeCAD. Please select at least one element."
                )
            return self._route(orig_tool, orig_args)

        raise ValueError(f"Unknown tool: {tool_name!r}")
