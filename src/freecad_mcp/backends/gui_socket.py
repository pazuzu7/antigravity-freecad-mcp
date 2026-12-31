"""Async client backend for the FreeCAD GUI socket server (Unix socket or TCP)."""

from __future__ import annotations

import asyncio
import os
from typing import Any

from ..config import ServerConfig
from ..protocol import (
    EngineResponse,
    ProtocolError,
    decode_response_bytes,
    encode_request,
    read_frame_async,
)
from .base import FreeCADBackend


class GuiSocketBackend(FreeCADBackend):
    """Connects dynamically to FreeCAD's workbench socket (v2 NDJSON or legacy)."""

    name = "gui"

    def __init__(self, config: ServerConfig) -> None:
        self.config = config

    async def _open_connection(
        self, connect_timeout: float = 2.0
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        if self.config.use_tcp:
            host = self.config.freecad_host or "127.0.0.1"
            port = int(self.config.freecad_port)
            return await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=connect_timeout,
            )
        sock_path = self.config.socket_path or "/tmp/freecad_mcp.sock"
        if not hasattr(asyncio, "open_unix_connection"):
            raise OSError("Unix domain sockets are not supported on this platform")
        if not os.path.exists(sock_path):
            raise FileNotFoundError(f"Socket file does not exist: {sock_path}")
        return await asyncio.wait_for(
            asyncio.open_unix_connection(sock_path),
            timeout=connect_timeout,
        )

    async def is_available(self) -> bool:
        try:
            reader, writer = await self._open_connection(connect_timeout=0.5)
        except Exception:
            return False
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return True

    async def execute(self, tool: str, args: dict[str, Any] | None = None) -> EngineResponse:
        req_id, payload = encode_request(tool, args)
        writer: asyncio.StreamWriter | None = None
        try:
            reader, writer = await self._open_connection(connect_timeout=3.0)
            writer.write(payload)
            await writer.drain()
            raw = await asyncio.wait_for(
                read_frame_async(reader),
                timeout=self.config.timeout,
            )
            return decode_response_bytes(raw, expected_id=req_id, backend=self.name)
        except asyncio.TimeoutError:
            return EngineResponse(
                ok=False,
                backend=self.name,
                request_id=req_id,
                error=f"Timed out after {self.config.timeout}s waiting for FreeCAD GUI socket at {self.config.gui_endpoint}",
            )
        except (OSError, ProtocolError) as exc:
            return EngineResponse(
                ok=False,
                backend=self.name,
                request_id=req_id,
                error=f"GUI socket communication error ({self.config.gui_endpoint}): {exc}",
            )
        finally:
            if writer is not None:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def get_status(self) -> dict[str, Any]:
        available = await self.is_available()
        info: dict[str, Any] = {
            "available": available,
            "endpoint": self.config.gui_endpoint,
            "transport": "tcp" if self.config.use_tcp else "unix",
        }
        if available:
            ping = await self.execute("ping", {})
            if ping.ok and isinstance(ping.result, dict):
                info["freecad"] = ping.result
            elif ping.ok:
                info["legacy_reply"] = ping.result
        return info

    async def close(self) -> None:
        return None
