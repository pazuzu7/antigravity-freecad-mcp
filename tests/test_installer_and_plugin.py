"""Tests for Antigravity plugin structure and cross-platform installer CLI."""

from __future__ import annotations

import json
from pathlib import Path

from freecad_mcp.installer import install, run_doctor, uninstall


def test_plugin_manifest_and_skill_frontmatter() -> None:
    repo = Path(__file__).resolve().parent.parent
    plugin_dir = repo / "antigravity-plugin" / "freecad"

    manifest = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "freecad"

    mcp_cfg = json.loads((plugin_dir / "mcp_config.json").read_text(encoding="utf-8"))
    assert "freecad" in mcp_cfg["mcpServers"]

    skill_text = (plugin_dir / "skills" / "freecad-cad" / "SKILL.md").read_text(encoding="utf-8")
    assert skill_text.startswith("---\n")
    assert "name: freecad-cad" in skill_text
    assert "description:" in skill_text


def test_installer_install_merge_doctor_and_uninstall(tmp_path: Path) -> None:
    mod_dir = tmp_path / "FreeCAD" / "Mod"
    agy_dir = tmp_path / ".gemini" / "config"
    agy_dir.mkdir(parents=True)

    # Pre-seed an existing MCP server to ensure merging preserves it
    global_cfg = agy_dir / "mcp_config.json"
    global_cfg.write_text(
        json.dumps({"mcpServers": {"other-tool": {"command": "echo", "args": ["hi"]}}}),
        encoding="utf-8",
    )

    # Full install (workbench + plugin)
    res = install(mode="auto", freecad_mod_dir=mod_dir, antigravity_config_dir=agy_dir)
    wb_dir = mod_dir / "AntigravityFreeCAD"
    assert (wb_dir / "Init.py").is_file()
    assert (wb_dir / "InitGui.py").is_file()
    assert (wb_dir / "socket_server.py").is_file()
    assert (wb_dir / "freecad_core" / "dispatcher.py").is_file()

    plugin_dst = agy_dir / "plugins" / "freecad"
    assert (plugin_dst / "plugin.json").is_file()
    plugin_mcp = json.loads((plugin_dst / "mcp_config.json").read_text(encoding="utf-8"))
    assert Path(plugin_mcp["mcpServers"]["freecad"]["command"]).is_absolute()
    assert res["command"] == plugin_mcp["mcpServers"]["freecad"]["command"]

    # Merge into global mcp_config.json without overwriting existing entry
    install(mode="headless", mcp_config_only=True, freecad_mod_dir=mod_dir, antigravity_config_dir=agy_dir)
    merged = json.loads(global_cfg.read_text(encoding="utf-8"))
    assert "other-tool" in merged["mcpServers"]
    assert merged["mcpServers"]["freecad"]["env"]["FREECAD_MCP_MODE"] == "headless"

    # Simulate legacy AICopilot conflict and verify doctor warns about it
    (mod_dir / "AICopilot").mkdir()
    doctor = run_doctor(freecad_mod_dir=mod_dir, antigravity_config_dir=agy_dir)
    assert doctor["workbench_installed"] is True
    assert doctor["plugin_installed"] is True
    assert doctor["global_mcp_config_has_freecad"] is True
    assert doctor["legacy_aicopilot_detected"] is True
    assert any("AICopilot" in w for w in doctor["warnings"])

    # Clean uninstall leaves other-tool intact
    removed = uninstall(freecad_mod_dir=mod_dir, antigravity_config_dir=agy_dir)
    assert removed["workbench_removed"] is True
    assert removed["plugin_removed"] is True
    assert removed["mcp_config_entry_removed"] is True
    assert not wb_dir.exists()
    assert not plugin_dst.exists()
    after = json.loads(global_cfg.read_text(encoding="utf-8"))
    assert "other-tool" in after["mcpServers"]
    assert "freecad" not in after["mcpServers"]
