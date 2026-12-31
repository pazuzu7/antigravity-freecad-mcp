"""FreeCAD InitGui.py for AntigravityFreeCAD workbench.

Auto-starts the global thread-safe NDJSON socket server so Antigravity can
control FreeCAD regardless of which workbench is active, and registers a
lightweight management workbench with Status, Restart, and Stop commands.
"""

import os
import sys

import FreeCAD
import FreeCADGui

try:
    _MOD_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _MOD_DIR = os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "AntigravityFreeCAD")

if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)


def _start_global_service():
    from socket_server import AntigravitySocketServer

    existing = getattr(FreeCAD, "__antigravity_mcp_server", None)
    if existing is not None and existing.is_running:
        return existing
    server = AntigravitySocketServer()
    if server.start():
        FreeCAD.__antigravity_mcp_server = server
        return server
    return None


def _stop_global_service():
    existing = getattr(FreeCAD, "__antigravity_mcp_server", None)
    if existing is not None:
        existing.stop()
        delattr(FreeCAD, "__antigravity_mcp_server")


# Auto-start globally on GUI launch
try:
    _start_global_service()
except Exception as _exc:
    FreeCAD.Console.PrintError(f"[AntigravityFreeCAD] Auto-start error: {_exc}\n")


class _AGY_StatusCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(_MOD_DIR, "Resources", "icons", "AntigravityFreeCAD.svg"),
            "MenuText": "MCP Status",
            "ToolTip": "Show Antigravity FreeCAD MCP server status",
        }

    def Activated(self):
        srv = getattr(FreeCAD, "__antigravity_mcp_server", None)
        if srv is not None and srv.is_running:
            FreeCAD.Console.PrintMessage(
                f"[AntigravityFreeCAD] RUNNING on {srv.endpoint}\n"
            )
        else:
            FreeCAD.Console.PrintWarning("[AntigravityFreeCAD] STOPPED\n")


class _AGY_RestartCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(_MOD_DIR, "Resources", "icons", "AntigravityFreeCAD.svg"),
            "MenuText": "Restart MCP",
            "ToolTip": "Restart the Antigravity FreeCAD MCP socket server",
        }

    def Activated(self):
        _stop_global_service()
        _start_global_service()


class _AGY_StopCommand:
    def GetResources(self):
        return {
            "Pixmap": os.path.join(_MOD_DIR, "Resources", "icons", "AntigravityFreeCAD.svg"),
            "MenuText": "Stop MCP",
            "ToolTip": "Stop the Antigravity FreeCAD MCP socket server",
        }

    def Activated(self):
        _stop_global_service()


class AntigravityFreeCADWorkbench(FreeCADGui.Workbench):
    """Management workbench for the global Antigravity FreeCAD MCP service."""

    MenuText = "Antigravity MCP"
    ToolTip = "Manage the Antigravity FreeCAD MCP socket server"
    Icon = os.path.join(_MOD_DIR, "Resources", "icons", "AntigravityFreeCAD.svg")

    def Initialize(self):
        FreeCADGui.addCommand("AGY_MCP_Status", _AGY_StatusCommand())
        FreeCADGui.addCommand("AGY_MCP_Restart", _AGY_RestartCommand())
        FreeCADGui.addCommand("AGY_MCP_Stop", _AGY_StopCommand())
        self.commands = ["AGY_MCP_Status", "AGY_MCP_Restart", "AGY_MCP_Stop"]
        self.appendToolbar("Antigravity MCP", self.commands)
        self.appendMenu("Antigravity MCP", self.commands)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


FreeCADGui.addWorkbench(AntigravityFreeCADWorkbench())
