"""Wire protocol (NDJSON) and legacy contextform/freecad-mcp compatibility."""

from __future__ import annotations

import asyncio
import json
import socket
import uuid
from dataclasses import dataclass, field
from typing import Any

MAX_MESSAGE_BYTES = 50 * 1024 * 1024  # 50 MB safety cap (replaces legacy 8 KB limit)
READ_CHUNK_SIZE = 65536


class ProtocolError(RuntimeError):
    """Raised when a socket message violates framing or size constraints."""


@dataclass
class EngineResponse:
    """Normalized response returned by either GUI socket or headless worker."""

    ok: bool
    result: Any = None
    error: str | None = None
    image_base64: str | None = None
    image_mime: str | None = None
    backend: str | None = None
    request_id: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)

    def to_wire_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.request_id,
            "ok": self.ok,
            "result": self.result,
        }
        if self.error is not None:
            payload["error"] = self.error
        if self.image_base64 is not None:
            payload["image_base64"] = self.image_base64
            payload["image_mime"] = self.image_mime or "image/png"
        if self.meta:
            payload["meta"] = self.meta
        return payload

    def to_public_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"ok": self.ok}
        if self.backend is not None:
            payload["backend"] = self.backend
        if self.ok:
            payload["result"] = self.result
        else:
            payload["error"] = self.error or "Unknown FreeCAD error"
        if self.image_base64 is not None:
            payload["image_attached"] = True
            payload["image_mime"] = self.image_mime or "image/png"
        if self.meta:
            payload["meta"] = self.meta
        return payload

    def to_json_text(self) -> str:
        return json.dumps(self.to_public_dict(), ensure_ascii=False, indent=2)


def make_request_dict(
    tool: str,
    args: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    return {
        "id": request_id or uuid.uuid4().hex,
        "tool": tool,
        "args": args or {},
    }


def encode_ndjson(payload: dict[str, Any]) -> bytes:
    encoded = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    if len(encoded) > MAX_MESSAGE_BYTES:
        raise ProtocolError(
            f"Message size {len(encoded)} bytes exceeds cap of {MAX_MESSAGE_BYTES} bytes"
        )
    return encoded


def encode_request(
    tool: str,
    args: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> tuple[str, bytes]:
    req = make_request_dict(tool, args, request_id=request_id)
    return str(req["id"]), encode_ndjson(req)


def encode_response(response: EngineResponse) -> bytes:
    return encode_ndjson(response.to_wire_dict())


def decode_request_bytes(data: bytes) -> dict[str, Any]:
    text = data.decode("utf-8", errors="replace").strip()
    if not text:
        raise ProtocolError("Empty request payload")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"Invalid JSON request: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ProtocolError("Request payload must be a JSON object")
    return parsed


def decode_response_bytes(
    data: bytes,
    *,
    expected_id: str | None = None,
    backend: str | None = None,
) -> EngineResponse:
    """Decode either v2 NDJSON envelope or legacy contextform/freecad-mcp replies."""
    text = data.decode("utf-8", errors="replace").strip()
    if not text:
        return EngineResponse(
            ok=False,
            error="Empty response from FreeCAD backend",
            backend=backend,
            request_id=expected_id,
        )

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # Legacy contextform/freecad-mcp plain-text response
        is_error = text.startswith(("Error ", "Error:", "Python execution error:"))
        return EngineResponse(
            ok=not is_error,
            result=None if is_error else text,
            error=text if is_error else None,
            backend=backend,
            request_id=expected_id,
            meta={"legacy_protocol": True} if not is_error else {},
        )

    if isinstance(parsed, dict) and "ok" in parsed:
        # Modern NDJSON envelope
        return EngineResponse(
            ok=bool(parsed.get("ok")),
            result=parsed.get("result"),
            error=parsed.get("error"),
            image_base64=parsed.get("image_base64"),
            image_mime=parsed.get("image_mime"),
            backend=backend,
            request_id=parsed.get("id") or expected_id,
            meta=parsed.get("meta") if isinstance(parsed.get("meta"), dict) else {},
        )

    if isinstance(parsed, dict):
        # Legacy JSON dict (e.g. {"error": "..."} or {"status": "awaiting_selection", ...})
        if "error" in parsed and len(parsed) == 1:
            return EngineResponse(
                ok=False,
                error=str(parsed["error"]),
                backend=backend,
                request_id=expected_id,
                meta={"legacy_protocol": True},
            )
        return EngineResponse(
            ok=True,
            result=parsed,
            backend=backend,
            request_id=expected_id,
            meta={"legacy_protocol": True},
        )

    return EngineResponse(
        ok=True,
        result=parsed,
        backend=backend,
        request_id=expected_id,
        meta={"legacy_protocol": True},
    )


def read_frame_sync(
    sock: socket.socket,
    *,
    max_bytes: int = MAX_MESSAGE_BYTES,
    leftover: bytearray | None = None,
) -> bytes:
    """Read a complete newline-delimited frame (or until EOF) from a blocking socket."""
    buf = leftover if leftover is not None else bytearray()
    while True:
        nl_index = buf.find(b"\n")
        if nl_index != -1:
            frame = bytes(buf[:nl_index])
            del buf[: nl_index + 1]
            return frame
        if len(buf) >= max_bytes:
            raise ProtocolError(f"Incoming frame exceeded {max_bytes} bytes")
        chunk = sock.recv(READ_CHUNK_SIZE)
        if not chunk:
            if not buf:
                return b""
            frame = bytes(buf)
            buf.clear()
            return frame
        buf.extend(chunk)


async def read_frame_async(
    reader: asyncio.StreamReader,
    *,
    max_bytes: int = MAX_MESSAGE_BYTES,
) -> bytes:
    """Read a complete newline-delimited frame (or until EOF) without 8 KB truncation."""
    buf = bytearray()
    while True:
        chunk = await reader.read(READ_CHUNK_SIZE)
        if not chunk:
            return bytes(buf)
        nl_index = chunk.find(b"\n")
        if nl_index != -1:
            buf.extend(chunk[:nl_index])
            if len(buf) > max_bytes:
                raise ProtocolError(f"Incoming frame exceeded {max_bytes} bytes")
            return bytes(buf)
        buf.extend(chunk)
        if len(buf) > max_bytes:
            raise ProtocolError(f"Incoming frame exceeded {max_bytes} bytes")


async def read_ndjson_line_async(
    reader: asyncio.StreamReader,
    *,
    max_bytes: int = MAX_MESSAGE_BYTES,
) -> bytes:
    """Read exactly one NDJSON line from a persistent StreamReader."""
    chunks: list[bytes] = []
    total = 0
    while True:
        try:
            piece = await reader.readuntil(b"\n")
            total += len(piece)
            if total > max_bytes:
                raise ProtocolError(f"Incoming NDJSON line exceeded {max_bytes} bytes")
            chunks.append(piece[:-1])
            return b"".join(chunks)
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                total += len(exc.partial)
                if total > max_bytes:
                    raise ProtocolError(
                        f"Incoming NDJSON line exceeded {max_bytes} bytes"
                    )
                chunks.append(exc.partial)
            return b"".join(chunks)
        except asyncio.LimitOverrunError as exc:
            # Consume the buffered bytes up to exc.consumed and continue reading
            piece = await reader.readexactly(exc.consumed)
            total += len(piece)
            if total > max_bytes:
                raise ProtocolError(f"Incoming NDJSON line exceeded {max_bytes} bytes")
            chunks.append(piece)
