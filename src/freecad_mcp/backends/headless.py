"""Persistent headless `freecadcmd` backend using authenticated localhost TCP NDJSON."""

from __future__ import annotations

import asyncio
import atexit
import json
import logging
import os
import secrets
import sys
from pathlib import Path
from typing import Any

from ..config import ServerConfig, discover_freecad_cmd_argv
from ..protocol import (
    EngineResponse,
    ProtocolError,
    decode_response_bytes,
    encode_request,
    read_ndjson_line_async,
)
from .base import FreeCADBackend

logger = logging.getLogger(__name__)


def _worker_script_path() -> Path:
    return Path(__file__).resolve().parent.parent / "freecad_core" / "headless_worker.py"


class HeadlessBackend(FreeCADBackend):
    """Spawns and manages a persistent `freecadcmd` subprocess for headless CAD."""

    name = "headless"

    def __init__(
        self,
        config: ServerConfig,
        *,
        worker_script: Path | None = None,
        extra_env: dict[str, str] | None = None,
        startup_timeout: float = 30.0,
    ) -> None:
        self.config = config
        self._worker_script = worker_script or _worker_script_path()
        self._extra_env = dict(extra_env or {})
        self._startup_timeout = startup_timeout
        self._lock = asyncio.Lock()
        self._process: asyncio.subprocess.Process | None = None
        self._server: asyncio.AbstractServer | None = None
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._drain_tasks: list[asyncio.Task[None]] = []
        self._closed = False
        atexit.register(self._atexit_cleanup)

    def _atexit_cleanup(self) -> None:
        if self._process is not None and self._process.returncode is None:
            try:
                self._process.terminate()
            except Exception:
                pass

    def _resolve_argv(self) -> list[str] | None:
        return discover_freecad_cmd_argv(explicit=self.config.freecad_cmd)

    async def is_available(self) -> bool:
        if self._process is not None and self._process.returncode is None and self._writer is not None:
            return True
        return self._resolve_argv() is not None and self._worker_script.is_file()

    async def _drain_stream(self, stream: asyncio.StreamReader | None, label: str) -> None:
        if stream is None:
            return
        try:
            while True:
                line = await stream.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").rstrip()
                if text:
                    logger.debug("[freecadcmd %s] %s", label, text)
        except Exception:
            pass

    async def _ensure_worker(self) -> None:
        if (
            self._process is not None
            and self._process.returncode is None
            and self._reader is not None
            and self._writer is not None
            and not self._writer.is_closing()
        ):
            return

        await self._stop_worker()

        argv = self._resolve_argv()
        if not argv:
            raise FileNotFoundError(
                "Could not locate `freecadcmd` executable. Install FreeCAD or set FREECAD_CMD."
            )
        if not self._worker_script.is_file():
            raise FileNotFoundError(f"Headless worker script missing: {self._worker_script}")

        token = secrets.token_hex(16)
        ready_future: asyncio.Future[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = (
            asyncio.get_running_loop().create_future()
        )

        async def _on_connect(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            try:
                raw = await asyncio.wait_for(read_ndjson_line_async(reader), timeout=5.0)
                auth_msg = json.loads(raw.decode("utf-8", errors="replace"))
                if not isinstance(auth_msg, dict) or not secrets.compare_digest(
                    str(auth_msg.get("auth", "")), token
                ):
                    writer.close()
                    return
                if not ready_future.done():
                    ready_future.set_result((reader, writer))
                else:
                    writer.close()
            except Exception as exc:
                writer.close()
                logger.warning("Rejected headless worker connection: %s", exc)

        server = await asyncio.start_server(_on_connect, host="127.0.0.1", port=0)
        sock = server.sockets[0]
        port = int(sock.getsockname()[1])
        self._server = server

        env = os.environ.copy()
        env.update(self._extra_env)
        env["FREECAD_MCP_WORKER_PORT"] = str(port)
        env["FREECAD_MCP_WORKER_TOKEN"] = token

        cmd = [*argv, str(self._worker_script)]
        logger.info("Starting headless FreeCAD worker: %s", cmd)
        self._process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        self._drain_tasks = [
            asyncio.create_task(self._drain_stream(self._process.stdout, "stdout")),
            asyncio.create_task(self._drain_stream(self._process.stderr, "stderr")),
        ]

        try:
            self._reader, self._writer = await asyncio.wait_for(
                ready_future, timeout=self._startup_timeout
            )
        except Exception as exc:
            await self._stop_worker()
            raise RuntimeError(f"Headless FreeCAD worker failed to connect: {exc}") from exc

    async def execute(self, tool: str, args: dict[str, Any] | None = None) -> EngineResponse:
        async with self._lock:
            req_id, payload = encode_request(tool, args)
            try:
                await self._ensure_worker()
                assert self._writer is not None and self._reader is not None
                self._writer.write(payload)
                await self._writer.drain()
                raw = await asyncio.wait_for(
                    read_ndjson_line_async(self._reader),
                    timeout=self.config.timeout,
                )
                if not raw:
                    raise ConnectionError("Headless FreeCAD worker closed connection unexpectedly")
                return decode_response_bytes(raw, expected_id=req_id, backend=self.name)
            except asyncio.TimeoutError:
                await self._stop_worker()
                return EngineResponse(
                    ok=False,
                    backend=self.name,
                    request_id=req_id,
                    error=f"Headless FreeCAD worker timed out after {self.config.timeout}s",
                )
            except (OSError, ConnectionError, ProtocolError, FileNotFoundError, RuntimeError) as exc:
                await self._stop_worker()
                return EngineResponse(
                    ok=False,
                    backend=self.name,
                    request_id=req_id,
                    error=f"Headless backend error: {exc}",
                )

    async def get_status(self) -> dict[str, Any]:
        argv = self._resolve_argv()
        running = self._process is not None and self._process.returncode is None and self._writer is not None
        return {
            "available": bool(argv and self._worker_script.is_file()),
            "freecad_cmd": " ".join(argv) if argv else None,
            "worker_running": running,
            "worker_pid": self._process.pid if running and self._process else None,
        }

    async def _stop_worker(self) -> None:
        if self._writer is not None:
            try:
                _, shutdown_bytes = encode_request("__shutdown__", {})
                self._writer.write(shutdown_bytes)
                await asyncio.wait_for(self._writer.drain(), timeout=1.0)
            except Exception:
                pass
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = None
        self._writer = None

        if self._process is not None:
            proc = self._process
            self._process = None
            if proc.returncode is None:
                try:
                    proc.terminate()
                    await asyncio.wait_for(proc.wait(), timeout=3.0)
                except asyncio.TimeoutError:
                    try:
                        proc.kill()
                        await proc.wait()
                    except Exception:
                        pass
                except Exception:
                    pass

        for task in self._drain_tasks:
            if not task.done():
                task.cancel()
        self._drain_tasks.clear()

        if self._server is not None:
            self._server.close()
            try:
                await self._server.wait_closed()
            except Exception:
                pass
            self._server = None

    async def close(self) -> None:
        self._closed = True
        async with self._lock:
            await self._stop_worker()
        try:
            atexit.unregister(self._atexit_cleanup)
        except Exception:
            pass
