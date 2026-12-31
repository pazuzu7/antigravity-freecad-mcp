"""Headless FreeCAD worker launched inside `freecadcmd`.

Connects back to the MCP server over authenticated localhost TCP using NDJSON,
completely isolating protocol messages from FreeCAD's noisy stdout banners.
"""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

# Ensure sibling `freecad_core` package is importable without third-party deps
_THIS_DIR = Path(__file__).resolve().parent
_PARENT_DIR = _THIS_DIR.parent
if str(_PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(_PARENT_DIR))

from freecad_core.dispatcher import FreeCADDispatcher  # noqa: E402

_READ_CHUNK = 65536
_MAX_BYTES = 50 * 1024 * 1024


def _read_line(sock: socket.socket, leftover: bytearray) -> bytes:
    while True:
        nl = leftover.find(b"\n")
        if nl != -1:
            frame = bytes(leftover[:nl])
            del leftover[: nl + 1]
            return frame
        if len(leftover) > _MAX_BYTES:
            raise RuntimeError("Incoming message exceeded 50 MB limit")
        chunk = sock.recv(_READ_CHUNK)
        if not chunk:
            if not leftover:
                return b""
            frame = bytes(leftover)
            leftover.clear()
            return frame
        leftover.extend(chunk)


def _send_json(sock: socket.socket, payload: dict) -> None:
    data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    sock.sendall(data)


def main() -> int:
    port_raw = os.environ.get("FREECAD_MCP_WORKER_PORT", "")
    token = os.environ.get("FREECAD_MCP_WORKER_TOKEN", "")
    if not port_raw or not token:
        sys.stderr.write(
            "headless_worker requires FREECAD_MCP_WORKER_PORT and FREECAD_MCP_WORKER_TOKEN\n"
        )
        return 2

    port = int(port_raw)
    dispatcher = FreeCADDispatcher(gui_available=False)

    with socket.create_connection(("127.0.0.1", port), timeout=15.0) as sock:
        sock.settimeout(None)
        _send_json(sock, {"auth": token})
        leftover = bytearray()

        while True:
            raw = _read_line(sock, leftover)
            if not raw:
                break
            req_id = None
            try:
                req = json.loads(raw.decode("utf-8", errors="replace"))
                req_id = req.get("id")
                tool = str(req.get("tool") or "")
                args = req.get("args") or {}
                if tool == "__shutdown__":
                    _send_json(sock, {"id": req_id, "ok": True, "result": "shutting_down"})
                    break
                response = dispatcher.dispatch(tool, args, request_id=req_id)
            except Exception as exc:
                response = {
                    "id": req_id,
                    "ok": False,
                    "result": None,
                    "error": f"Worker error: {type(exc).__name__}: {exc}",
                }
            _send_json(sock, response)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
