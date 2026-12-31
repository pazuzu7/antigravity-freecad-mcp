"""Interactive selection manager for GUI-mode human-in-the-loop CAD operations."""

from __future__ import annotations

import time
import uuid
from typing import Any


class UniversalSelector:
    """Tracks pending interactive FreeCAD GUI element selection workflows."""

    def __init__(self) -> None:
        self.pending_operations: dict[str, dict[str, Any]] = {}

    def request_selection(
        self,
        *,
        tool_name: str,
        selection_type: str,
        message: str,
        object_name: str = "",
        hints: str = "",
        gui_module: Any = None,
        doc: Any = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        self.cleanup_old_operations()
        operation_id = f"{tool_name}_{uuid.uuid4().hex[:10]}"

        if gui_module is not None:
            try:
                gui_module.Selection.clearSelection()
            except Exception:
                pass

        if doc is not None and object_name and selection_type in ("edges", "faces"):
            self._ensure_visible(doc, object_name)

        self.pending_operations[operation_id] = {
            "tool": tool_name,
            "type": selection_type,
            "object": object_name,
            "timestamp": time.time(),
            **kwargs,
        }

        full_message = message
        if hints:
            full_message += f"\nTip: {hints}"

        return {
            "status": "awaiting_selection",
            "operation_id": operation_id,
            "selection_type": selection_type,
            "object_name": object_name,
            "message": full_message,
            "instructions": (
                f"1. Select {selection_type} on '{object_name or 'the target object'}' in FreeCAD.\n"
                f"2. Call continue_selection with operation_id='{operation_id}'."
            ),
        }

    def complete_selection(
        self,
        operation_id: str,
        gui_module: Any = None,
    ) -> dict[str, Any]:
        if operation_id not in self.pending_operations:
            return {"error": f"Pending selection operation not found: {operation_id}"}

        if gui_module is None:
            return {"error": "Interactive selection requires FreeCAD GUI mode."}

        try:
            selection = gui_module.Selection.getSelectionEx()
        except Exception as exc:
            return {"error": f"Could not access FreeCAD selection: {exc}"}

        context = self.pending_operations.pop(operation_id)
        parsed = self.parse_selection(selection, context["type"])
        return {
            "selection_data": parsed,
            "context": context,
            "selection_count": len(parsed.get("elements", [])),
        }

    @staticmethod
    def parse_selection(selection: list[Any], selection_type: str) -> dict[str, Any]:
        result: dict[str, Any] = {"elements": [], "sub_names": [], "objects": []}

        for sel in selection:
            sub_elements = list(getattr(sel, "SubElementNames", ()) or ())
            result["objects"].append(
                {
                    "document": getattr(sel, "DocumentName", ""),
                    "object": getattr(sel, "ObjectName", ""),
                    "sub_elements": sub_elements,
                }
            )
            if selection_type == "edges":
                for sub in sub_elements:
                    if isinstance(sub, str) and sub.startswith("Edge"):
                        try:
                            idx = int(sub[4:])
                            result["elements"].append(idx)
                            result["sub_names"].append(sub)
                        except ValueError:
                            continue
            elif selection_type == "faces":
                for sub in sub_elements:
                    if isinstance(sub, str) and sub.startswith("Face"):
                        try:
                            idx = int(sub[4:])
                            result["elements"].append(idx)
                            result["sub_names"].append(sub)
                        except ValueError:
                            continue
            elif selection_type == "objects":
                obj_name = getattr(sel, "ObjectName", "")
                if obj_name:
                    result["elements"].append(obj_name)
                    result["sub_names"].append(obj_name)

        return result

    @staticmethod
    def _ensure_visible(doc: Any, object_name: str) -> None:
        try:
            obj = doc.getObject(object_name)
            if obj is not None and hasattr(obj, "ViewObject") and obj.ViewObject is not None:
                obj.ViewObject.Visibility = True
        except Exception:
            pass

    def cleanup_old_operations(self, max_age_seconds: int = 300) -> int:
        now = time.time()
        expired = [
            op_id
            for op_id, ctx in self.pending_operations.items()
            if now - ctx.get("timestamp", 0) > max_age_seconds
        ]
        for op_id in expired:
            self.pending_operations.pop(op_id, None)
        return len(expired)


def normalize_subelements(
    raw: Any,
    prefix: str,
) -> list[str]:
    """Normalize edge/face identifiers like [1, 2] or ['Edge1', 'Edge2'] to ['Edge1', 'Edge2']."""
    if not raw:
        return []
    if isinstance(raw, (int, str)):
        raw = [raw]
    out: list[str] = []
    for item in raw:
        if isinstance(item, int):
            if item >= 1:
                out.append(f"{prefix}{item}")
        elif isinstance(item, str):
            stripped = item.strip()
            if stripped.startswith(prefix):
                out.append(stripped)
            elif stripped.isdigit() and int(stripped) >= 1:
                out.append(f"{prefix}{int(stripped)}")
    return out
