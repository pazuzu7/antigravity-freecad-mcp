"""Configuration and cross-platform FreeCAD / Antigravity path discovery."""

from __future__ import annotations

import glob
import os
import platform
import shlex
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

Mode = Literal["auto", "gui", "headless"]
Transport = Literal["stdio", "streamable-http"]

DEFAULT_UNIX_SOCKET = "/tmp/freecad_mcp.sock"
DEFAULT_TCP_HOST = "127.0.0.1"
DEFAULT_TCP_PORT = 23456
DEFAULT_HTTP_HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 8765
DEFAULT_TIMEOUT = 60.0


def is_windows(system: str | None = None) -> bool:
    return (system or platform.system()).lower().startswith("win")


def is_macos(system: str | None = None) -> bool:
    return (system or platform.system()).lower() == "darwin"


def get_default_socket_path(system: str | None = None) -> str | None:
    if is_windows(system):
        return None
    return DEFAULT_UNIX_SOCKET


def get_freecad_mod_dir(
    system: str | None = None,
    home: Path | None = None,
) -> Path:
    """Return the user FreeCAD Mod directory for the given OS."""
    sys_name = (system or platform.system()).lower()
    user_home = home or Path.home()

    if sys_name.startswith("win"):
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else user_home / "AppData" / "Roaming"
        return base / "FreeCAD" / "Mod"
    if sys_name == "darwin":
        return user_home / "Library" / "Application Support" / "FreeCAD" / "Mod"
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else user_home / ".local" / "share"
    return base / "FreeCAD" / "Mod"


def get_freecad_flatpak_mod_dir(home: Path | None = None) -> Path:
    user_home = home or Path.home()
    return user_home / ".var" / "app" / "org.freecad.FreeCAD" / "data" / "FreeCAD" / "Mod"


def get_antigravity_config_dir(home: Path | None = None) -> Path:
    override = os.environ.get("ANTIGRAVITY_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    user_home = home or Path.home()
    return user_home / ".gemini" / "config"


def _has_flatpak_freecad() -> bool:
    if shutil.which("flatpak") is None:
        return False
    import subprocess

    try:
        res = subprocess.run(
            ["flatpak", "info", "org.freecad.FreeCAD"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return res.returncode == 0
    except Exception:
        return False


def discover_freecad_cmd_argv(
    explicit: str | None = None,
    system: str | None = None,
) -> list[str] | None:
    """Return command argv to launch FreeCAD headless (`freecadcmd`), or None."""
    candidate = explicit or os.environ.get("FREECAD_CMD")
    if candidate:
        parts = shlex.split(candidate, posix=not is_windows(system))
        if parts and (Path(parts[0]).exists() or shutil.which(parts[0])):
            return parts

    sys_name = (system or platform.system()).lower()

    if sys_name.startswith("win"):
        which_hit = shutil.which("FreeCADCmd") or shutil.which("freecadcmd")
        if which_hit:
            return [which_hit]
        local_app = os.environ.get("LOCALAPPDATA", "")
        patterns = [
            r"C:\Program Files\FreeCAD*\bin\FreeCADCmd.exe",
            r"C:\Program Files (x86)\FreeCAD*\bin\FreeCADCmd.exe",
        ]
        if local_app:
            patterns.append(os.path.join(local_app, "Programs", "FreeCAD*", "bin", "FreeCADCmd.exe"))
        for pattern in patterns:
            matches = sorted(glob.glob(pattern), reverse=True)
            if matches:
                return [matches[0]]
        return None

    if sys_name == "darwin":
        which_hit = shutil.which("freecadcmd") or shutil.which("FreeCADCmd")
        if which_hit:
            return [which_hit]
        mac_candidates = [
            "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd",
            "/Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd",
            str(Path.home() / "Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"),
        ]
        for path in mac_candidates:
            if Path(path).is_file():
                return [path]
        return None

    # Linux / other POSIX
    for name in ("freecadcmd", "FreeCADCmd", "freecad-cmd"):
        hit = shutil.which(name)
        if hit:
            return [hit]
    for path in (
        "/usr/bin/freecadcmd",
        "/usr/local/bin/freecadcmd",
        "/snap/bin/freecad.cmd",
        "/snap/bin/freecad",
    ):
        if Path(path).is_file():
            if path.endswith("/snap/bin/freecad"):
                return [path, "-c"]
            return [path]
    if _has_flatpak_freecad():
        return ["flatpak", "run", "--command=freecadcmd", "org.freecad.FreeCAD"]
    return None


def discover_freecad_cmd(
    explicit: str | None = None,
    system: str | None = None,
) -> str | None:
    argv = discover_freecad_cmd_argv(explicit=explicit, system=system)
    if not argv:
        return None
    return argv[0] if len(argv) == 1 else " ".join(argv)


def discover_freecad_gui(system: str | None = None) -> str | None:
    """Return path/command for FreeCAD GUI executable, if detected."""
    sys_name = (system or platform.system()).lower()

    if sys_name.startswith("win"):
        hit = shutil.which("FreeCAD") or shutil.which("freecad")
        if hit:
            return hit
        local_app = os.environ.get("LOCALAPPDATA", "")
        patterns = [
            r"C:\Program Files\FreeCAD*\bin\FreeCAD.exe",
            r"C:\Program Files (x86)\FreeCAD*\bin\FreeCAD.exe",
        ]
        if local_app:
            patterns.append(os.path.join(local_app, "Programs", "FreeCAD*", "bin", "FreeCAD.exe"))
        for pattern in patterns:
            matches = sorted(glob.glob(pattern), reverse=True)
            if matches:
                return matches[0]
        return None

    if sys_name == "darwin":
        for path in (
            "/Applications/FreeCAD.app/Contents/MacOS/FreeCAD",
            str(Path.home() / "Applications/FreeCAD.app/Contents/MacOS/FreeCAD"),
        ):
            if Path(path).is_file():
                return path
        return shutil.which("freecad")

    for name in ("freecad", "FreeCAD"):
        hit = shutil.which(name)
        if hit:
            return hit
    for path in ("/usr/bin/freecad", "/usr/local/bin/freecad", "/snap/bin/freecad"):
        if Path(path).is_file():
            return path
    if _has_flatpak_freecad():
        return "flatpak run org.freecad.FreeCAD"
    return None


@dataclass
class ServerConfig:
    """Runtime configuration for the FreeCAD MCP server."""

    mode: Mode = "auto"
    transport: Transport = "stdio"
    socket_path: str | None = None
    freecad_host: str | None = None
    freecad_port: int = DEFAULT_TCP_PORT
    freecad_cmd: str | None = None
    http_host: str = DEFAULT_HTTP_HOST
    http_port: int = DEFAULT_HTTP_PORT
    http_path: str = "/mcp"
    timeout: float = DEFAULT_TIMEOUT
    log_level: str = "INFO"

    def __post_init__(self) -> None:
        if self.mode not in ("auto", "gui", "headless"):
            raise ValueError(f"Invalid mode: {self.mode!r}. Expected auto|gui|headless.")
        if self.transport not in ("stdio", "streamable-http"):
            raise ValueError(
                f"Invalid transport: {self.transport!r}. Expected stdio|streamable-http."
            )
        if self.socket_path is None and self.freecad_host is None:
            if is_windows():
                self.freecad_host = DEFAULT_TCP_HOST
            else:
                self.socket_path = DEFAULT_UNIX_SOCKET

    @property
    def use_tcp(self) -> bool:
        return bool(self.freecad_host)

    @property
    def gui_endpoint(self) -> str:
        if self.use_tcp:
            return f"{self.freecad_host}:{self.freecad_port}"
        return self.socket_path or DEFAULT_UNIX_SOCKET

    @classmethod
    def from_env(cls) -> "ServerConfig":
        mode_env = os.environ.get("FREECAD_MCP_MODE", "auto").strip().lower()
        transport_env = os.environ.get("FREECAD_MCP_TRANSPORT", "stdio").strip().lower()
        port_env = os.environ.get("FREECAD_MCP_PORT")
        http_port_env = os.environ.get("FREECAD_MCP_HTTP_PORT")
        timeout_env = os.environ.get("FREECAD_MCP_TIMEOUT")

        return cls(
            mode=mode_env,  # type: ignore[arg-type]
            transport=transport_env,  # type: ignore[arg-type]
            socket_path=os.environ.get("FREECAD_MCP_SOCKET") or None,
            freecad_host=os.environ.get("FREECAD_MCP_HOST") or None,
            freecad_port=int(port_env) if port_env else DEFAULT_TCP_PORT,
            freecad_cmd=os.environ.get("FREECAD_CMD") or None,
            http_host=os.environ.get("FREECAD_MCP_HTTP_HOST", DEFAULT_HTTP_HOST),
            http_port=int(http_port_env) if http_port_env else DEFAULT_HTTP_PORT,
            http_path=os.environ.get("FREECAD_MCP_HTTP_PATH", "/mcp"),
            timeout=float(timeout_env) if timeout_env else DEFAULT_TIMEOUT,
            log_level=os.environ.get("FREECAD_MCP_LOG_LEVEL", "INFO").upper(),
        )
