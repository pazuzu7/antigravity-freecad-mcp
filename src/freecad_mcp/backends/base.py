"""Abstract backend interface and AutoBackend dual-mode router."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any

from ..config import ServerConfig
from ..protocol import EngineResponse

logger = logging.getLogger(__name__)


class FreeCADBackend(ABC):
    """Unified async interface for talking to FreeCAD."""

    name: str = "base"

    @abstractmethod
    async def is_available(self) -> bool:
        """Return True if this backend can currently accept commands."""

    @abstractmethod
    async def execute(self, tool: str, args: dict[str, Any] | None = None) -> EngineResponse:
        """Execute a FreeCAD tool call and return a normalized EngineResponse."""

    @abstractmethod
    async def get_status(self) -> dict[str, Any]:
        """Return diagnostic status information for this backend."""

    @abstractmethod
    async def close(self) -> None:
        """Cleanly release sockets or child processes."""


class AutoBackend(FreeCADBackend):
    """Routes calls across GUI socket and headless freecadcmd based on ServerConfig.mode."""

    name = "auto"

    def __init__(
        self,
        config: ServerConfig,
        gui_backend: FreeCADBackend,
        headless_backend: FreeCADBackend,
    ) -> None:
        self.config = config
        self.gui = gui_backend
        self.headless = headless_backend

    async def is_available(self) -> bool:
        if self.config.mode == "gui":
            return await self.gui.is_available()
        if self.config.mode == "headless":
            return await self.headless.is_available()
        return (await self.gui.is_available()) or (await self.headless.is_available())

    async def execute(self, tool: str, args: dict[str, Any] | None = None) -> EngineResponse:
        mode = self.config.mode

        if mode == "gui":
            if not await self.gui.is_available():
                return EngineResponse(
                    ok=False,
                    backend="gui",
                    error=(
                        f"FreeCAD GUI socket is not reachable at {self.config.gui_endpoint}. "
                        "Start FreeCAD with the AntigravityFreeCAD workbench (or contextform AICopilot), "
                        "or run freecad-mcp with --mode auto / --mode headless."
                    ),
                )
            return await self.gui.execute(tool, args)

        if mode == "headless":
            return await self.headless.execute(tool, args)

        # mode == "auto": prefer live GUI socket, transparently fall back to headless
        if await self.gui.is_available():
            logger.debug("Routing %s to GUI socket backend", tool)
            return await self.gui.execute(tool, args)

        if await self.headless.is_available():
            logger.debug("GUI unavailable; routing %s to headless backend", tool)
            return await self.headless.execute(tool, args)

        return EngineResponse(
            ok=False,
            backend="auto",
            error=(
                f"No FreeCAD backend available. GUI socket ({self.config.gui_endpoint}) is not running "
                "and headless `freecadcmd` could not be found. Install FreeCAD 1.0+, run "
                "`freecad-mcp-install`, or set FREECAD_CMD to your freecadcmd executable."
            ),
        )

    async def get_status(self) -> dict[str, Any]:
        gui_status = await self.gui.get_status()
        headless_status = await self.headless.get_status()
        if self.config.mode == "gui":
            active = "gui" if gui_status.get("available") else None
        elif self.config.mode == "headless":
            active = "headless" if headless_status.get("available") else None
        else:
            if gui_status.get("available"):
                active = "gui"
            elif headless_status.get("available"):
                active = "headless"
            else:
                active = None

        return {
            "configured_mode": self.config.mode,
            "active_backend": active,
            "gui": gui_status,
            "headless": headless_status,
        }

    async def close(self) -> None:
        await self.gui.close()
        await self.headless.close()
