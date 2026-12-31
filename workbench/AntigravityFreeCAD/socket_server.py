"""Thread-safe NDJSON socket server running inside FreeCAD GUI.

Every FreeCAD/Qt operation received from client sockets is marshaled onto the
Qt main thread via a persistent QTimer queue, eliminating the crashes and race
conditions found in unsynchronized socket servers.
"""

from __future__ import annotations

import json
import os
import platform
import queue
import socket
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Callable

import FreeCAD

# Support PySide6 (FreeCAD 1.0+) and PySide2 (FreeCAD 0.21)
try:
    from PySide6 import QtCore
except ImportError:
    from PySide2 import QtCore

# Ensure `freecad_core` is importable whether installed in Mod/ or run from repo
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))
_DEV_PARENT = _THIS_DIR.parent.parent / "src" / "freecad_mcp"
if not (_THIS_DIR / "freecad_core").is_dir() and _DEV_PARENT.is_dir():
    if str(_DEV_PARENT) not in sys.path:
        sys.path.insert(0, str(_DEV_PARENT))

from freecad_core.dispatcher import FreeCADDispatcher  # noqa: E402

_READ_CHUNK = 65536
_MAX_MESSAGE_BYTES = 50 * 1024 * 1024


class _MainThreadExecutor:
    """Executes callables safely on FreeCAD's Qt main thread."""

    def __init__(self, interval_ms: int = 25) -> None:
        self._queue: queue.Queue[
            tuple[Callable[[], Any], list[Any], list[BaseException], threading.Event]
        ] = queue.Queue()
        self._timer = QtCore.QTimer()
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._drain)

    def start(self) -> None:
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        if self._timer.isActive():
            self._timer.stop()

    def _drain(self) -> None:
        while True:
            try:
                fn, result_box, error_box, done = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                result_box.append(fn())
            except BaseException as exc:  # noqa: BLE001
                error_box.append(exc)
            finally:
                done.set()

    def run(self, fn: Callable[[], Any], timeout: float = 120.0) -> Any:
        if QtCore.QThread.currentThread() == self._timer.thread():
            return fn()
        result_box: list[Any] = []
        error_box: list[BaseException] = []
        done = threading.Event()
        self._queue.put((fn, result_box, error_box, done))
        if not done.wait(timeout=timeout):
            raise TimeoutError(f"FreeCAD main thread did not finish task within {timeout}s")
        if error_box:
            raise error_box[0]
        return result_box[0] if result_box else None


def _read_frame(sock: socket.socket, leftover: bytearray) -> bytes:
    while True:
        nl = leftover.find(b"\n")
        if nl != -1:
            frame = bytes(leftover[:nl])
            del leftover[: nl + 1]
            return frame
        if len(leftover) > _MAX_MESSAGE_BYTES:
            raise RuntimeError("Incoming frame exceeded 50 MB limit")
        chunk = sock.recv(_READ_CHUNK)
        if not chunk:
            if not leftover:
                return b""
            frame = bytes(leftover)
            leftover.clear()
            return frame
        leftover.extend(chunk)


class AntigravitySocketServer:
    """Cross-platform Unix/TCP NDJSON server integrated with FreeCAD's main thread."""

    def __init__(self) -> None:
        self.is_windows = platform.system().lower().startswith("win")
        self.env_host = os.environ.get("FREECAD_MCP_HOST")
        self.env_port = os.environ.get("FREECAD_MCP_PORT")
        self.socket_path = os.environ.get("FREECAD_MCP_SOCKET", "/tmp/freecad_mcp.sock")
        self.host = self.env_host or "127.0.0.1"
        self.port = int(self.env_port) if self.env_port else 23456
        self.use_tcp = self.is_windows or bool(self.env_host) or bool(self.env_port)

        self.server_socket: socket.socket | None = None
        self.is_running = False
        self._accept_thread: threading.Thread | None = None
        self.dispatcher = FreeCADDispatcher(gui_available=True)
        self.executor = _MainThreadExecutor(interval_ms=25)

    @property
    def endpoint(self) -> str:
        return f"{self.host}:{self.port}" if self.use_tcp else self.socket_path

    def start(self) -> bool:
        if self.is_running:
            return True
        try:
            if self.use_tcp:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((self.host, self.port))
                sock.listen(8)
                self.server_socket = sock
            else:
                if os.path.exists(self.socket_path):
                    os.remove(self.socket_path)
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.bind(self.socket_path)
                sock.listen(8)
                try:
                    os.chmod(self.socket_path, 0o600)
                except OSError:
                    pass
                self.server_socket = sock

            self.server_socket.settimeout(0.5)
            self.is_running = True
            self.executor.start()
            self._accept_thread = threading.Thread(
                target=self._accept_loop, name="AntigravityMCPAccept", daemon=True
            )
            self._accept_thread.start()
            FreeCAD.Console.PrintMessage(
                f"[AntigravityFreeCAD] Socket server listening on {self.endpoint}\n"
            )
            return True
        except Exception as exc:
            FreeCAD.Console.PrintError(
                f"[AntigravityFreeCAD] Failed to start socket server: {exc}\n"
            )
            self.stop()
            return False

    def _accept_loop(self) -> None:
        while self.is_running and self.server_socket is not None:
            try:
                client_sock, _ = self.server_socket.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            worker = threading.Thread(
                target=self._handle_client,
                args=(client_sock,),
                daemon=True,
            )
            worker.start()

    def _handle_client(self, client_sock: socket.socket) -> None:
        with client_sock:
            client_sock.settimeout(120.0)
            leftover = bytearray()
            while self.is_running:
                try:
                    raw = _read_frame(client_sock, leftover)
                except Exception as exc:
                    err = {"id": None, "ok": False, "result": None, "error": str(exc)}
                    try:
                        client_sock.sendall((json.dumps(err) + "\n").encode("utf-8"))
                    except OSError:
                        pass
                    break

                if not raw:
                    break

                req_id = None
                try:
                    req = json.loads(raw.decode("utf-8", errors="replace"))
                    req_id = req.get("id")
                    tool_name = str(req.get("tool") or "")
                    args = req.get("args") or {}
                    response = self.executor.run(
                        lambda: self.dispatcher.dispatch(tool_name, args, request_id=req_id)
                    )
                except Exception as exc:
                    response = {
                        "id": req_id,
                        "ok": False,
                        "result": None,
                        "error": f"{type(exc).__name__}: {exc}",
                        "meta": {"traceback": traceback.format_exc(limit=6)},
                    }

                try:
                    payload = (json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8")
                    client_sock.sendall(payload)
                except OSError:
                    break

    def stop(self) -> None:
        self.is_running = False
        try:
            self.executor.stop()
        except Exception:
            pass
        if self.server_socket is not None:
            try:
                self.server_socket.close()
            except OSError:
                pass
            self.server_socket = None
        if not self.use_tcp and os.path.exists(self.socket_path):
            try:
                os.remove(self.socket_path)
            except OSError:
                pass
        FreeCAD.Console.PrintMessage("[AntigravityFreeCAD] Socket server stopped.\n")
