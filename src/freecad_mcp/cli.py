"""Command-line entrypoint for `freecad-mcp`."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import Sequence

from .config import ServerConfig
from .server import create_server


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    env_cfg = ServerConfig.from_env()
    parser = argparse.ArgumentParser(
        prog="freecad-mcp",
        description="Dual-mode FreeCAD MCP server (GUI socket + headless freecadcmd).",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "gui", "headless"),
        default=env_cfg.mode,
        help="Backend mode: auto (GUI then headless), gui, or headless (default: %(default)s)",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=env_cfg.transport,
        help="MCP transport protocol (default: %(default)s)",
    )
    parser.add_argument(
        "--socket",
        default=env_cfg.socket_path,
        help="Unix domain socket path for FreeCAD GUI workbench (POSIX)",
    )
    parser.add_argument(
        "--freecad-host",
        default=env_cfg.freecad_host,
        help="TCP host for FreeCAD GUI workbench (overrides Unix socket)",
    )
    parser.add_argument(
        "--freecad-port",
        type=int,
        default=env_cfg.freecad_port,
        help="TCP port for FreeCAD GUI workbench (default: %(default)s)",
    )
    parser.add_argument(
        "--freecad-cmd",
        default=env_cfg.freecad_cmd,
        help="Path or command for headless freecadcmd executable",
    )
    parser.add_argument(
        "--http-host",
        default=env_cfg.http_host,
        help="Bind host for streamable-http transport (default: %(default)s)",
    )
    parser.add_argument(
        "--http-port",
        type=int,
        default=env_cfg.http_port,
        help="Bind port for streamable-http transport (default: %(default)s)",
    )
    parser.add_argument(
        "--http-path",
        default=env_cfg.http_path,
        help="Endpoint path for streamable-http transport (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=env_cfg.timeout,
        help="Per-command timeout in seconds (default: %(default)s)",
    )
    parser.add_argument(
        "--log-level",
        default=env_cfg.log_level,
        choices=("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"),
        help="Log level written strictly to stderr (default: %(default)s)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    ns = parse_args(argv)
    # Strictly log to stderr so stdio MCP framing on stdout is never corrupted.
    logging.basicConfig(
        level=getattr(logging, ns.log_level),
        stream=sys.stderr,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    config = ServerConfig(
        mode=ns.mode,
        transport=ns.transport,
        socket_path=None if ns.freecad_host else ns.socket,
        freecad_host=ns.freecad_host,
        freecad_port=ns.freecad_port,
        freecad_cmd=ns.freecad_cmd,
        http_host=ns.http_host,
        http_port=ns.http_port,
        http_path=ns.http_path,
        timeout=ns.timeout,
        log_level=ns.log_level,
    )
    server = create_server(config=config)

    if config.transport == "stdio":
        server.run(transport="stdio")
    else:
        server.run(
            transport="streamable-http",
            host=config.http_host,
            port=config.http_port,
            streamable_http_path=config.http_path,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
