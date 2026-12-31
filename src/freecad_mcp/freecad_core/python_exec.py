"""Execute Python code in FreeCAD context with stdout/stderr capture."""

from __future__ import annotations

import contextlib
import io
import traceback
from typing import Any


def handle_execute_python(
    fc: Any,
    part_mod: Any,
    args: dict[str, Any],
    *,
    gui_module: Any = None,
) -> dict[str, Any]:
    code = str(args.get("code") or "")
    if not code.strip():
        raise ValueError("code is required")
    auto_recompute = bool(args.get("auto_recompute", True))

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    exec_ns: dict[str, Any] = {
        "__name__": "__freecad_mcp__",
        "FreeCAD": fc,
        "App": fc,
        "Part": part_mod,
        "FreeCADGui": gui_module,
        "Gui": gui_module,
        "doc": getattr(fc, "ActiveDocument", None),
    }

    try:
        with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
            exec(compile(code, "<freecad-mcp>", "exec"), exec_ns)
        if auto_recompute and getattr(fc, "ActiveDocument", None) is not None:
            try:
                fc.ActiveDocument.recompute()
            except Exception:
                pass
    except Exception as exc:
        return {
            "executed": False,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
        }

    result_val = exec_ns.get("result")
    serialized_result: Any
    if result_val is None or isinstance(result_val, (str, int, float, bool, list, dict)):
        serialized_result = result_val
    else:
        serialized_result = repr(result_val)

    active = getattr(fc, "ActiveDocument", None)
    return {
        "executed": True,
        "result": serialized_result,
        "stdout": stdout_buf.getvalue(),
        "stderr": stderr_buf.getvalue(),
        "active_document": active.Name if active is not None else None,
    }
