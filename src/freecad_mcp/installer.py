"""Cross-platform installer, doctor, and uninstaller for Antigravity FreeCAD MCP."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import sys
from pathlib import Path
from typing import Any, Sequence

from .config import (
    DEFAULT_TCP_HOST,
    DEFAULT_TCP_PORT,
    DEFAULT_UNIX_SOCKET,
    Mode,
    discover_freecad_cmd,
    discover_freecad_gui,
    get_antigravity_config_dir,
    get_freecad_flatpak_mod_dir,
    get_freecad_mod_dir,
    is_windows,
)

WORKBENCH_NAME = "AntigravityFreeCAD"
PLUGIN_NAME = "freecad"
MCP_SERVER_KEY = "freecad"


def _repo_root() -> Path | None:
    candidate = Path(__file__).resolve().parent.parent.parent
    if (candidate / "workbench" / WORKBENCH_NAME).is_dir() and (
        candidate / "antigravity-plugin" / PLUGIN_NAME
    ).is_dir():
        return candidate
    return None


def _bundled_root() -> Path | None:
    candidate = Path(__file__).resolve().parent / "_bundled"
    if (candidate / "workbench" / WORKBENCH_NAME).is_dir() and (
        candidate / "antigravity-plugin" / PLUGIN_NAME
    ).is_dir():
        return candidate
    return None


def locate_assets() -> tuple[Path, Path, Path]:
    """Return (workbench_src_dir, freecad_core_src_dir, plugin_src_dir)."""
    core_dir = Path(__file__).resolve().parent / "freecad_core"
    if not core_dir.is_dir():
        raise FileNotFoundError(f"Could not find freecad_core package at {core_dir}")

    repo = _repo_root()
    if repo is not None:
        return (
            repo / "workbench" / WORKBENCH_NAME,
            core_dir,
            repo / "antigravity-plugin" / PLUGIN_NAME,
        )

    bundled = _bundled_root()
    if bundled is not None:
        return (
            bundled / "workbench" / WORKBENCH_NAME,
            core_dir,
            bundled / "antigravity-plugin" / PLUGIN_NAME,
        )

    raise FileNotFoundError(
        "Could not locate bundled workbench and antigravity-plugin assets. "
        "Reinstall antigravity-freecad-mcp from a wheel or git checkout."
    )


def resolve_mcp_command(mode: Mode = "auto") -> tuple[str, list[str], dict[str, str]]:
    """Resolve an absolute command invocation so GUI desktop apps find freecad-mcp."""
    exe_dir = Path(sys.executable).resolve().parent
    script_names = ["freecad-mcp.exe", "freecad-mcp"] if is_windows() else ["freecad-mcp"]
    cmd: str | None = None
    for name in script_names:
        sibling = exe_dir / name
        if sibling.is_file():
            cmd = str(sibling)
            break
    if cmd is None:
        which_hit = shutil.which("freecad-mcp")
        if which_hit:
            cmd = str(Path(which_hit).resolve())

    if cmd is not None:
        return cmd, ["--mode", mode], {"FREECAD_MCP_MODE": mode}

    return str(Path(sys.executable).resolve()), ["-m", "freecad_mcp", "--mode", mode], {
        "FREECAD_MCP_MODE": mode
    }


def _copy_tree_clean(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store"),
    )


def _merge_mcp_config(
    config_path: Path,
    command: str,
    args: list[str],
    env: dict[str, str],
) -> None:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {}
    if config_path.is_file():
        try:
            loaded = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            backup = config_path.with_suffix(".json.bak")
            shutil.copyfile(config_path, backup)
            data = {}
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers
    servers[MCP_SERVER_KEY] = {
        "command": command,
        "args": args,
        "env": env,
    }
    config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _remove_from_mcp_config(config_path: Path) -> bool:
    if not config_path.is_file():
        return False
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict) or MCP_SERVER_KEY not in servers:
        return False
    servers.pop(MCP_SERVER_KEY, None)
    config_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return True


def install(
    *,
    mode: Mode = "auto",
    skip_workbench: bool = False,
    mcp_config_only: bool = False,
    freecad_mod_dir: Path | None = None,
    antigravity_config_dir: Path | None = None,
) -> dict[str, Any]:
    """Install workbench, Antigravity plugin, and/or merge global mcp_config.json."""
    wb_src, core_src, plugin_src = locate_assets()
    agy_dir = (antigravity_config_dir or get_antigravity_config_dir()).expanduser()
    mod_dir = (freecad_mod_dir or get_freecad_mod_dir()).expanduser()
    command, args, env = resolve_mcp_command(mode=mode)

    result: dict[str, Any] = {
        "mode": mode,
        "command": command,
        "args": args,
        "workbench_installed": None,
        "plugin_installed": None,
        "mcp_config_updated": None,
    }

    if not mcp_config_only and not skip_workbench:
        mod_dir.mkdir(parents=True, exist_ok=True)
        wb_dst = mod_dir / WORKBENCH_NAME
        _copy_tree_clean(wb_src, wb_dst)
        _copy_tree_clean(core_src, wb_dst / "freecad_core")
        result["workbench_installed"] = str(wb_dst)

    if mcp_config_only:
        cfg_path = agy_dir / "mcp_config.json"
        _merge_mcp_config(cfg_path, command, args, env)
        result["mcp_config_updated"] = str(cfg_path)
    else:
        plugin_dst = agy_dir / "plugins" / PLUGIN_NAME
        plugin_dst.parent.mkdir(parents=True, exist_ok=True)
        _copy_tree_clean(plugin_src, plugin_dst)
        _merge_mcp_config(plugin_dst / "mcp_config.json", command, args, env)
        result["plugin_installed"] = str(plugin_dst)
        result["mcp_config_updated"] = str(plugin_dst / "mcp_config.json")

    return result


def uninstall(
    *,
    freecad_mod_dir: Path | None = None,
    antigravity_config_dir: Path | None = None,
) -> dict[str, Any]:
    agy_dir = (antigravity_config_dir or get_antigravity_config_dir()).expanduser()
    mod_dir = (freecad_mod_dir or get_freecad_mod_dir()).expanduser()

    wb_dst = mod_dir / WORKBENCH_NAME
    plugin_dst = agy_dir / "plugins" / PLUGIN_NAME
    cfg_path = agy_dir / "mcp_config.json"

    removed: dict[str, Any] = {
        "workbench_removed": False,
        "plugin_removed": False,
        "mcp_config_entry_removed": False,
    }
    if wb_dst.exists():
        shutil.rmtree(wb_dst)
        removed["workbench_removed"] = True
    if plugin_dst.exists():
        shutil.rmtree(plugin_dst)
        removed["plugin_removed"] = True
    removed["mcp_config_entry_removed"] = _remove_from_mcp_config(cfg_path)
    return removed


def _check_socket_reachable() -> tuple[bool, str]:
    if is_windows() or os.environ.get("FREECAD_MCP_HOST"):
        host = os.environ.get("FREECAD_MCP_HOST", DEFAULT_TCP_HOST)
        port = int(os.environ.get("FREECAD_MCP_PORT", str(DEFAULT_TCP_PORT)))
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True, f"{host}:{port}"
        except OSError:
            return False, f"{host}:{port}"

    sock_path = os.environ.get("FREECAD_MCP_SOCKET", DEFAULT_UNIX_SOCKET)
    if not os.path.exists(sock_path):
        return False, sock_path
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            s.connect(sock_path)
        return True, sock_path
    except OSError:
        return False, sock_path


def run_doctor(
    *,
    freecad_mod_dir: Path | None = None,
    antigravity_config_dir: Path | None = None,
) -> dict[str, Any]:
    agy_dir = (antigravity_config_dir or get_antigravity_config_dir()).expanduser()
    mod_dir = (freecad_mod_dir or get_freecad_mod_dir()).expanduser()
    flatpak_mod_dir = get_freecad_flatpak_mod_dir()

    try:
        mcp_version = importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        mcp_version = None

    fc_cmd = discover_freecad_cmd()
    fc_gui = discover_freecad_gui()
    wb_installed = (mod_dir / WORKBENCH_NAME).is_dir() and (
        mod_dir / WORKBENCH_NAME / "freecad_core"
    ).is_dir()
    legacy_aicopilot = (mod_dir / "AICopilot").is_dir()
    socket_up, endpoint = _check_socket_reachable()
    plugin_installed = (agy_dir / "plugins" / PLUGIN_NAME / "plugin.json").is_file()
    global_cfg = agy_dir / "mcp_config.json"
    global_cfg_has_freecad = False
    if global_cfg.is_file():
        try:
            parsed = json.loads(global_cfg.read_text(encoding="utf-8"))
            global_cfg_has_freecad = MCP_SERVER_KEY in (parsed.get("mcpServers") or {})
        except Exception:
            pass

    warnings: list[str] = []
    if legacy_aicopilot and wb_installed:
        warnings.append(
            f"Both AICopilot (legacy contextform/freecad-mcp) and {WORKBENCH_NAME} are installed "
            f"in {mod_dir}. They both default to {endpoint}; remove or disable one to avoid port/socket conflicts."
        )
    if not fc_cmd and not fc_gui:
        warnings.append(
            "FreeCAD was not detected automatically. Install FreeCAD 1.0+ or set FREECAD_CMD."
        )
    if flatpak_mod_dir.is_dir() and not mod_dir.is_dir():
        warnings.append(
            f"Detected Flatpak FreeCAD Mod directory at {flatpak_mod_dir}. "
            f"Re-run installer with --freecad-mod-dir \"{flatpak_mod_dir}\" if you use Flatpak."
        )

    return {
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "python_executable": sys.executable,
        "mcp_sdk_version": mcp_version,
        "freecad_cmd": fc_cmd,
        "freecad_gui": fc_gui,
        "freecad_mod_dir": str(mod_dir),
        "workbench_installed": wb_installed,
        "legacy_aicopilot_detected": legacy_aicopilot,
        "gui_socket_endpoint": endpoint,
        "gui_socket_reachable": socket_up,
        "antigravity_config_dir": str(agy_dir),
        "plugin_installed": plugin_installed,
        "global_mcp_config_has_freecad": global_cfg_has_freecad,
        "warnings": warnings,
    }


def _print_doctor(report: dict[str, Any]) -> None:
    def _mark(ok: Any) -> str:
        return "[OK]" if ok else "[--]"

    print("Antigravity FreeCAD MCP Doctor")
    print("=" * 40)
    print(f"OS:                    {report['os']}")
    print(f"{_mark(sys.version_info >= (3, 11))} Python:             {report['python']} ({report['python_executable']})")
    print(f"{_mark(report['mcp_sdk_version'])} MCP SDK:            {report['mcp_sdk_version'] or 'not installed'}")
    print(f"{_mark(report['freecad_cmd'])} freecadcmd:         {report['freecad_cmd'] or 'not found'}")
    print(f"{_mark(report['freecad_gui'])} FreeCAD GUI:        {report['freecad_gui'] or 'not found'}")
    print(f"{_mark(report['workbench_installed'])} Workbench:          {report['freecad_mod_dir']}/{WORKBENCH_NAME}")
    print(f"{_mark(report['gui_socket_reachable'])} GUI socket:         {report['gui_socket_endpoint']}")
    print(f"{_mark(report['plugin_installed'])} Antigravity plugin: {report['antigravity_config_dir']}/plugins/{PLUGIN_NAME}")
    print(f"{_mark(report['global_mcp_config_has_freecad'])} Global mcp_config:  {report['antigravity_config_dir']}/mcp_config.json")
    if report["warnings"]:
        print("\nWarnings:")
        for w in report["warnings"]:
            print(f"  ! {w}")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="freecad-mcp-install",
        description="Install, diagnose, or uninstall Antigravity FreeCAD MCP (workbench + plugin).",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "gui", "headless"),
        default="auto",
        help="Default backend mode written to mcp_config.json (default: auto)",
    )
    parser.add_argument(
        "--skip-workbench",
        action="store_true",
        help="Skip installing the FreeCAD GUI workbench (for headless-only setups)",
    )
    parser.add_argument(
        "--mcp-config-only",
        action="store_true",
        help="Only merge the `freecad` entry into ~/.gemini/config/mcp_config.json",
    )
    parser.add_argument(
        "--freecad-mod-dir",
        type=Path,
        default=None,
        help="Override FreeCAD Mod directory",
    )
    parser.add_argument(
        "--antigravity-config-dir",
        type=Path,
        default=None,
        help="Override Antigravity config directory (default: ~/.gemini/config)",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Inspect installation and connectivity status without changing files",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print structured JSON output",
    )
    parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove installed workbench, plugin, and mcp_config entry",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    ns = parse_args(argv)
    if ns.doctor:
        report = run_doctor(
            freecad_mod_dir=ns.freecad_mod_dir,
            antigravity_config_dir=ns.antigravity_config_dir,
        )
        if ns.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            _print_doctor(report)
        return 0

    if ns.uninstall:
        removed = uninstall(
            freecad_mod_dir=ns.freecad_mod_dir,
            antigravity_config_dir=ns.antigravity_config_dir,
        )
        if ns.json:
            print(json.dumps(removed, indent=2, ensure_ascii=False))
        else:
            print("Uninstall complete:")
            print(json.dumps(removed, indent=2, ensure_ascii=False))
        return 0

    result = install(
        mode=ns.mode,
        skip_workbench=ns.skip_workbench,
        mcp_config_only=ns.mcp_config_only,
        freecad_mod_dir=ns.freecad_mod_dir,
        antigravity_config_dir=ns.antigravity_config_dir,
    )
    if ns.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("Antigravity FreeCAD MCP installed successfully.")
        if result["workbench_installed"]:
            print(f"  Workbench:  {result['workbench_installed']}")
        if result["plugin_installed"]:
            print(f"  Plugin:     {result['plugin_installed']}")
        if result["mcp_config_updated"]:
            print(f"  MCP config: {result['mcp_config_updated']}")
        print(f"  Command:    {result['command']} {' '.join(result['args'])}")
        print("\nNext steps:")
        print("  1. Restart FreeCAD (if using GUI mode) — the socket server starts automatically.")
        print("  2. Restart or reload Antigravity so it discovers the `freecad` MCP server.")
        print("  3. Run `freecad-mcp-install --doctor` to verify everything.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
