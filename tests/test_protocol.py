"""Tests for NDJSON wire protocol and legacy contextform/freecad-mcp compatibility."""

from __future__ import annotations

import json

from freecad_mcp.protocol import (
    EngineResponse,
    decode_response_bytes,
    encode_request,
    encode_response,
)


def test_ndjson_request_and_response_roundtrip() -> None:
    req_id, req_bytes = encode_request("part_operations", {"operation": "box", "length": 25})
    assert req_bytes.endswith(b"\n")
    parsed_req = json.loads(req_bytes.decode("utf-8"))
    assert parsed_req["id"] == req_id
    assert parsed_req["tool"] == "part_operations"

    resp = EngineResponse(ok=True, result={"object_name": "Box"}, request_id=req_id, backend="gui")
    wire = encode_response(resp)
    decoded = decode_response_bytes(wire, expected_id=req_id, backend="gui")
    assert decoded.ok is True
    assert decoded.request_id == req_id
    assert decoded.result == {"object_name": "Box"}


def test_large_payload_over_1_5mb_no_truncation() -> None:
    big_text = "A" * (1_600_000)
    resp = EngineResponse(ok=True, result={"blob": big_text}, request_id="big1")
    wire = encode_response(resp)
    assert len(wire) > 1_600_000
    decoded = decode_response_bytes(wire, expected_id="big1", backend="gui")
    assert decoded.ok is True
    assert len(decoded.result["blob"]) == 1_600_000


def test_legacy_plain_text_and_error_normalization() -> None:
    ok_resp = decode_response_bytes(b"Created box: Box (10x10x10)", backend="gui")
    assert ok_resp.ok is True
    assert ok_resp.result == "Created box: Box (10x10x10)"
    assert ok_resp.meta.get("legacy_protocol") is True

    err_resp = decode_response_bytes(b"Error creating box: invalid dimension", backend="gui")
    assert err_resp.ok is False
    assert "invalid dimension" in (err_resp.error or "")

    legacy_json_err = decode_response_bytes(b'{"error": "socket broken"}', backend="gui")
    assert legacy_json_err.ok is False
    assert legacy_json_err.error == "socket broken"

    legacy_await = decode_response_bytes(
        b'{"status": "awaiting_selection", "operation_id": "op1"}', backend="gui"
    )
    assert legacy_await.ok is True
    assert legacy_await.result["status"] == "awaiting_selection"
