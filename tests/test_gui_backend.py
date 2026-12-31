"""Tests for GuiSocketBackend (Unix + TCP + legacy) and AutoBackend routing."""

from __future__ import annotations

import asyncio
import json
import socket
import tempfile
from pathlib import Path

from freecad_mcp.backends import AutoBackend, FreeCADBackend, GuiSocketBackend
from freecad_mcp.config import ServerConfig
from freecad_mcp.protocol import EngineResponse


class _StubBackend(FreeCADBackend):
    def __init__(self, name: str, available: bool) -> None:
        self.name = name
        self._available = available
        self.calls: list[tuple[str, dict]] = []

    async def is_available(self) -> bool:
        return self._available

    async def execute(self, tool: str, args: dict | None = None) -> EngineResponse:
        self.calls.append((tool, args or {}))
        return EngineResponse(ok=True, result={"via": self.name, "tool": tool}, backend=self.name)

    async def get_status(self) -> dict:
        return {"available": self._available, "name": self.name}

    async def close(self) -> None:
        return None


async def test_unix_socket_ndjson_large_payload() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        sock_path = str(Path(tmp) / "fc.sock")

        async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            raw = await reader.readline()
            req = json.loads(raw.decode("utf-8"))
            resp = {
                "id": req["id"],
                "ok": True,
                "result": {"echo_tool": req["tool"], "data": "X" * 1_600_000},
            }
            writer.write((json.dumps(resp) + "\n").encode("utf-8"))
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        srv = await asyncio.start_unix_server(handler, path=sock_path)
        try:
            cfg = ServerConfig(mode="gui", socket_path=sock_path, freecad_host=None)
            backend = GuiSocketBackend(cfg)
            assert await backend.is_available() is True
            resp = await backend.execute("ping", {})
            assert resp.ok is True
            assert len(resp.result["data"]) == 1_600_000
        finally:
            srv.close()
            await srv.wait_closed()


async def test_tcp_socket_legacy_plain_text_reply() -> None:
    async def handler(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        _ = await reader.read(8192)
        writer.write(b"Created box: Box001")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    srv = await asyncio.start_server(handler, host="127.0.0.1", port=0)
    port = int(srv.sockets[0].getsockname()[1])
    try:
        cfg = ServerConfig(mode="gui", freecad_host="127.0.0.1", freecad_port=port)
        backend = GuiSocketBackend(cfg)
        assert await backend.is_available() is True
        resp = await backend.execute("part_operations", {"operation": "box"})
        assert resp.ok is True
        assert resp.result == "Created box: Box001"
        assert resp.meta.get("legacy_protocol") is True
    finally:
        srv.close()
        await srv.wait_closed()


async def test_auto_backend_fallback_and_strict_modes() -> None:
    # auto prefers GUI when live
    auto_live = AutoBackend(
        ServerConfig(mode="auto"),
        _StubBackend("gui", True),
        _StubBackend("headless", True),
    )
    r1 = await auto_live.execute("ping")
    assert r1.backend == "gui"

    # auto falls back to headless when GUI unavailable
    auto_fb = AutoBackend(
        ServerConfig(mode="auto"),
        _StubBackend("gui", False),
        _StubBackend("headless", True),
    )
    r2 = await auto_fb.execute("ping")
    assert r2.backend == "headless"

    # strict gui mode returns actionable error when GUI down
    strict_gui = AutoBackend(
        ServerConfig(mode="gui", freecad_host="127.0.0.1", freecad_port=59999),
        _StubBackend("gui", False),
        _StubBackend("headless", True),
    )
    r3 = await strict_gui.execute("ping")
    assert r3.ok is False
    assert "not reachable" in (r3.error or "")

    # strict headless mode always hits headless
    strict_hl = AutoBackend(
        ServerConfig(mode="headless"),
        _StubBackend("gui", True),
        _StubBackend("headless", True),
    )
    r4 = await strict_hl.execute("ping")
    assert r4.backend == "headless"
