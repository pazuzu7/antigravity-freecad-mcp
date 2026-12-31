# Antigravity FreeCAD MCP

Servidor **Model Context Protocol (MCP)** de **modo dual** (GUI local por socket + **Headless** persistente con `freecadcmd`) y **plugin nativo de Antigravity** para automatizar FreeCAD 1.0+ / 0.21 en **Windows, macOS y Linux**.

Inspirado y construido como evolución moderna de [`contextform/freecad-mcp`](https://github.com/contextform/freecad-mcp) (licencia `LGPL-2.1-or-later`).

---

## Arquitectura

```mermaid
flowchart LR
    AGY["Antigravity (App / IDE / CLI)"]
    MCP["freecad-mcp (MCP Python SDK v2)\nstdio o Streamable HTTP"]
    AUTO["AutoBackend\n(auto | gui | headless)"]
    GUI["GuiSocketBackend\nUnix /tmp/freecad_mcp.sock o TCP 127.0.0.1:23456"]
    WB["Workbench AntigravityFreeCAD\n(QTimer main-thread marshaling)"]
    HL["HeadlessBackend\nTCP localhost autenticado"]
    CMD["freecadcmd\nheadless_worker.py"]
    CORE["freecad_core\n(stdlib + API de FreeCAD)"]

    AGY <--> MCP
    MCP --> AUTO
    AUTO --> GUI --> WB --> CORE
    AUTO -. fallback / --mode headless .-> HL --> CMD --> CORE
```

- **Modo `auto` (por defecto)**: si FreeCAD GUI está abierto con el workbench `AntigravityFreeCAD` (o incluso el workbench `AICopilot` original de `contextform/freecad-mcp`), enruta automáticamente al socket GUI; si no está abierto, cae de forma transparente a un proceso persistente `freecadcmd`.
- **Modo `gui`**: exige la sesión GUI local para capturas PNG sombreadas y selección interactiva.
- **Modo `headless`**: ideal para servidores, CI, contenedores Docker o entornos sin interfaz gráfica (devuelve proyecciones SVG wireframe y soporta `fillet`/`chamfer`/`draft`/`thickness` mediante índices explícitos o `all_edges=true`).

---

## Mejoras frente a `contextform/freecad-mcp`

| Aspecto | `contextform/freecad-mcp` | `antigravity-freecad-mcp` |
| --- | --- | --- |
| **SDK MCP** | API v1 de bajo nivel | **MCP Python SDK v2 (`MCPServer`)**, tools, resources y prompts |
| **Modos de ejecución** | Solo GUI local | **Dual: GUI Socket + Headless persistente (`freecadcmd`)** |
| **Transportes** | Solo `stdio` | **`stdio` y `streamable-http`** (compatible con Antigravity remoto y Docker) |
| **Framing de socket** | `recv(8192)` (truncaba respuestas >8 KB) | **NDJSON delimitado por `\n` (hasta 50 MB)** + compatibilidad legacy |
| **Thread-safety GUI** | Cola parcial (varias ops fuera del hilo Qt) | **Marshaling completo al hilo principal Qt (`QTimer`)**, `PySide6`/`PySide2` |
| **Descubrimiento de tools** | Ocultaba tools si FreeCAD estaba cerrado | **Siempre expone las 10 tools**; reconecta dinámicamente |
| **Operaciones faltantes** | `section`, `rectangular_pattern`, `zoom` eran placeholders | **Implementaciones reales** (`Part.section`, `MultiTransform`, Coin3D camera zoom) |
| **Dominios cubiertos** | `part`, `partdesign`, `view`, `execute_python` | Añade **`document_operations`**, **`sketch_operations`**, **`export_import_operations`** (STEP/STL/OBJ/IGES/BREP/3MF/SVG), **`measure_operations`** y captura **`ImageContent` PNG** nativa |
| **Seguridad en headless** | N/A | **Token aleatorio por sesión** sobre TCP `127.0.0.1:0` (aísla de banners en stdout de `freecadcmd`) |
| **Empaquetado Antigravity** | Config manual para Claude | **Plugin nativo** (`plugin.json`, `mcp_config.json`, `rules/AGENTS.md`, `skills/freecad-cad`) + **`freecad-mcp-install`** con `--doctor` |

---

## Instalación rápida (Windows, macOS y Linux)

**Requisitos:** Python 3.11+ y FreeCAD 1.0+ (o 0.21).

### Opción recomendada con `uv`

```bash
uv tool install git+https://github.com/pazuzu7/antigravity-freecad-mcp.git
freecad-mcp-install
freecad-mcp-install --doctor
```

### Opción con `pip`

```bash
python -m pip install git+https://github.com/pazuzu7/antigravity-freecad-mcp.git
freecad-mcp-install
freecad-mcp-install --doctor
```

### Qué instala `freecad-mcp-install`

1. **Workbench de FreeCAD (`AntigravityFreeCAD`)** con `freecad_core` incluido en:
   - **Windows**: `%APPDATA%\FreeCAD\Mod\AntigravityFreeCAD`
   - **macOS**: `~/Library/Application Support/FreeCAD/Mod/AntigravityFreeCAD`
   - **Linux**: `~/.local/share/FreeCAD/Mod/AntigravityFreeCAD` (usa `--freecad-mod-dir` para Flatpak: `~/.var/app/org.freecad.FreeCAD/data/FreeCAD/Mod`)
2. **Plugin nativo de Antigravity** en `~/.gemini/config/plugins/freecad/` con:
   - `plugin.json`
   - `mcp_config.json` (con la ruta absoluta al ejecutable `freecad-mcp` para apps de escritorio)
   - `rules/AGENTS.md`
   - `skills/freecad-cad/SKILL.md`

### Flags útiles del instalador

```bash
freecad-mcp-install --mode headless --skip-workbench   # Solo modo headless
freecad-mcp-install --mcp-config-only                  # Fusiona "freecad" en ~/.gemini/config/mcp_config.json
freecad-mcp-install --doctor                           # Diagnostica Python, MCP, FreeCAD y conflictos con AICopilot
freecad-mcp-install --uninstall                        # Desinstalación limpia
```

---

## Configuración en Antigravity

- **Plugin local (automático tras `freecad-mcp-install`)**: reinicia Antigravity (o recarga MCP Servers). En la UI puedes inspeccionarlo en **Plugins → Installed → MCP Servers** (modo **Software Engineering**).
- **Configuración manual (`~/.gemini/config/mcp_config.json`)**:

```json
{
  "mcpServers": {
    "freecad": {
      "command": "freecad-mcp",
      "args": ["--mode", "auto"],
      "env": {
        "FREECAD_MCP_MODE": "auto"
      }
    }
  }
}
```

- **Modo remoto con Docker (`streamable-http`)**:

```bash
docker build -t antigravity-freecad-mcp .
docker run --rm -p 8765:8765 antigravity-freecad-mcp
```

Y en `mcp_config.json`:

```json
{
  "mcpServers": {
    "freecad": {
      "url": "http://127.0.0.1:8765/mcp"
    }
  }
}
```

### Variables de entorno

| Variable | Valor por defecto | Descripción |
| --- | --- | --- |
| `FREECAD_MCP_MODE` | `auto` | `auto`, `gui` o `headless` |
| `FREECAD_MCP_TRANSPORT` | `stdio` | `stdio` o `streamable-http` |
| `FREECAD_MCP_SOCKET` | `/tmp/freecad_mcp.sock` | Socket Unix en macOS/Linux |
| `FREECAD_MCP_HOST` | `127.0.0.1` (Windows) | Host TCP para el workbench GUI |
| `FREECAD_MCP_PORT` | `23456` | Puerto TCP para el workbench GUI |
| `FREECAD_CMD` | auto-detectado | Ruta explícita a `freecadcmd` / `FreeCADCmd.exe` |
| `FREECAD_MCP_TIMEOUT` | `60` | Timeout por comando (segundos) |
| `FREECAD_MCP_HTTP_HOST` | `127.0.0.1` | Host HTTP para Streamable HTTP |
| `FREECAD_MCP_HTTP_PORT` | `8765` | Puerto HTTP para Streamable HTTP |

---

## Referencia de herramientas, recursos y prompts

### Tools (10)
1. `check_connection` — Estado del modo configurado, backend activo, versión de FreeCAD y documentos abiertos.
2. `document_operations` — `create`, `open`, `save`, `save_as`, `close`, `list_documents`, `set_active`, `list_objects`, `get_object_info`, `delete_object`, `undo`, `redo`, `recompute`.
3. `part_operations` — Primitivas (`box`, `cylinder`, `sphere`, `cone`, `torus`, `wedge`), booleanos (`fuse`, `cut`, `common`, `section`), transformaciones (`move`, `rotate`, `scale`, `mirror`, `copy`, `linear_array`, `polar_array`) y avanzadas (`extrude`, `revolve`, `loft`, `sweep`, `fillet`, `chamfer`, `thickness`).
4. `sketch_operations` — `create_sketch`, `add_rectangle`, `add_circle`, `add_line`, `add_arc`, `add_polygon`, `add_slot`, `add_constraint`, `close_and_recompute`.
5. `partdesign_operations` — `create_body`, `pad`, `pocket`, `revolution`, `groove`, `loft`, `subtractive_loft`, `additive_pipe`/`sweep`, `subtractive_pipe`/`subtractive_sweep`, `fillet`, `chamfer`, `draft`, `thickness`, `hole`, `counterbore`, `countersink`, `mirror`, `linear_pattern`, `polar_pattern`, `rectangular_pattern`.
6. `export_import_operations` — `export_step`, `export_stl`, `export_obj`, `export_iges`, `export_brep`, `export_3mf`, `export_svg`, `import_file`.
7. `measure_operations` — `distance`, `volume`, `surface_area`, `bounding_box`, `center_of_mass`, `mass_properties`, `check_geometry`.
8. `view_control` — `screenshot` (PNG nativo `ImageContent` en GUI o SVG en headless), `set_view`, `fit_all`, `zoom_in`, `zoom_out`, `select_object`, `clear_selection`, `get_selection`, `hide_object`, `show_object`, `set_color`, `activate_workbench` (+ alias legacy de documentos).
9. `execute_python` — Ejecución Python en FreeCAD con captura de `stdout`/`stderr`, retorno de `result` y `auto_recompute`.
10. `continue_selection` — Reanuda una selección interactiva de aristas/caras/objetos en GUI.

### Resources (2)
- `freecad://status`
- `freecad://document/objects`

### Prompts (2)
- `parametric_part_workflow`
- `enclosure_design_workflow`

---

## Ejemplos de prompts

- *"Verifica la conexión con FreeCAD y crea un soporte en L paramétrico de 60×40×6 mm con 4 barrenos M5 y redondeos de 3 mm."*
- *"Diseña una caja para PCB de 80×50×30 mm con paredes de 2.5 mm, valida su geometría y expórtala a STEP y STL."*
- *"Mide el volumen, centro de masa y peso estimado en aluminio 6061 (2.7 g/cm³) de la pieza activa."*

---

## Desarrollo y pruebas

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/pytest -v
```

---

## Atribución y licencia

Inspirado en [`contextform/freecad-mcp`](https://github.com/contextform/freecad-mcp). Distribuido bajo licencia **LGPL-2.1-or-later**.
