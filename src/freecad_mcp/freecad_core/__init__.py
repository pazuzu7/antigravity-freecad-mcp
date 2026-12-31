"""Shared FreeCAD operation engine (stdlib + FreeCAD APIs only).

Designed to run inside both FreeCAD GUI (workbench) and headless `freecadcmd`
without any third-party Python dependencies.
"""

from .dispatcher import FreeCADDispatcher

__all__ = ["FreeCADDispatcher"]
