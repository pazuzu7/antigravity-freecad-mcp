"""FreeCAD Init.py for AntigravityFreeCAD workbench (runs before GUI load)."""

import os
import sys

import FreeCAD

try:
    _MOD_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _MOD_DIR = os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "AntigravityFreeCAD")

if _MOD_DIR not in sys.path:
    sys.path.insert(0, _MOD_DIR)

FreeCAD.Console.PrintMessage("AntigravityFreeCAD module initialized.\n")
