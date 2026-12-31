"""Real MCP SDK v2 transport tests (in-memory, stdio subprocess, and Streamable HTTP)."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time

import anyio
import httpx
from mcp import types
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from freecad_mcp.backends import FreeCADBackend
from freecad_mcp.config import ServerConfig
from freecad_mcp.protocol import EngineResponse
from freecad_mcp.server import create_server

EXPECTED_TOOLS = {
    "check_connection",
    "document_operations",
    "part_operations",
    "sketch_operations",
    "partdesign_operations",
    "export_import_operations",
    "measure_operations",
    "view_control",
    "execute_python",
    "continue_selection",
}


class _ImageMockBackend(FreeCADBackend):
    name = "gui"

    async def is_available(self) -> bool:
        return True

    async def execute(self, tool: str, args: dict | None = None) -> EngineResponse:
        if tool == "view_control" and (args or {}).get("operation") == "screenshot":
            return EngineResponse(
                ok=True,
                backend="gui",
                result={"operation": "screenshot", "format": "png", "width": 320, "height": 240},
                image_base64="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
                image_mime="image/png",
            )
        return EngineResponse(ok=True, backend="gui", result={"tool": tool, "args": args})

    async def get_status(self) -> dict:
        return {"configured_mode": "gui", "active_backend": "gui", "gui": {"available": True}}

    async def close(self) -> None:
        return None


async def test_in_memory_tools_image_content_resources_and_prompts() -> None:
    srv = create_server(config=ServerConfig(mode="gui"), backend=_ImageMockBackend())
    async with Client(srv) as client:
        tools = await client.list_tools()
        assert {t.name for t in tools.tools} == EXPECTED_TOOLS

        shot = await client.call_tool("view_control", {"operation": "screenshot"})
        assert shot.is_error is False
        types_found = [type(c) for c in shot.content]
        assert types.TextContent in types_found
        assert types.ImageContent in types_found
        img = next(c for c in shot.content if isinstance(c, types.ImageContent))
        assert img.mime_type == "image/png"

        resources = await client.list_resources()
        assert {str(r.uri) for r in resources.resources} == {
            "freecad://status",
            "freecad://document/objects",
        }
        status_res = await client.read_resource("freecad://status")
        status_data = json.loads(status_res.contents[0].text)
        assert status_data["active_backend"] == "gui"

        prompts = await client.list_prompts()
        assert {p.name for p in prompts.prompts} == {
            "parametric_part_workflow",
            "enclosure_design_workflow",
        }
        pr = await client.get_prompt("parametric_part_workflow", {"part_description": "a gear"})
        assert "gear" in pr.messages[0].content.text


async def test_stdio_transport_exposes_all_tools_when_freecad_absent() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "freecad_mcp", "--mode", "gui", "--freecad-host", "127.0.0.1", "--freecad-port", "59998"],
    )
    async with Client(params) as client:
        tools = await client.list_tools()
        assert {t.name for t in tools.tools} == EXPECTED_TOOLS

        conn = await client.call_tool("check_connection", {})
        assert conn.is_error is False
        parsed = json.loads(conn.content[0].text)
        assert parsed["configured_mode"] == "gui"
        assert parsed["active_backend"] is None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def test_streamable_http_transport_roundtrip() -> None:
    port = _free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "freecad_mcp",
            "--mode",
            "gui",
            "--freecad-host",
            "127.0.0.1",
            "--freecad-port",
            "59997",
            "--transport",
            "streamable-http",
            "--http-host",
            "127.0.0.1",
            "--http-port",
            str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        url = f"http://127.0.0.1:{port}/mcp"
        # Wait for HTTP server socket to accept connections
        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                await anyio.sleep(0.1)
        else:
            raise AssertionError("Streamable HTTP MCP server did not start in time")

        async with Client(url) as client:
            tools = await client.list_tools()
            assert {t.name for t in tools.tools} == EXPECTED_TOOLS
            res = await client.call_tool("check_connection", {})
            assert res.is_error is False
            data = json.loads(res.content[0].text)
            assert data["configured_mode"] == "gui"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
