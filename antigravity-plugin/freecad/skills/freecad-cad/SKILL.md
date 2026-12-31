---
name: freecad-cad
description: >-
  Guides the agent through parametric 3D CAD modeling, inspection, rendering,
  and export in FreeCAD using the dual-mode FreeCAD MCP server (GUI socket or
  headless freecadcmd). Use this skill whenever the user asks to design, modify,
  measure, visualize, or export 3D parts, enclosures, brackets, or assemblies
  in FreeCAD.
---

# FreeCAD Parametric CAD Workflow

Use the FreeCAD MCP tools to build accurate, valid, and editable 3D CAD models in millimeters (mm).

## Recommended Sequence

1. **Check backend state**
   - Call `check_connection` to determine whether FreeCAD is connected via the live GUI workbench (`gui`) or persistent `freecadcmd` worker (`headless`).
   - Remember: in `headless` mode, interactive GUI selection is unavailable—always pass explicit `edges`/`faces` or `all_edges=true`.

2. **Initialize document and structure**
   - Create or open a document with `document_operations(operation="create", document_name="...")`.
   - For parametric parts, create a `PartDesign::Body` via `partdesign_operations(operation="create_body", name="Body")`.

3. **Build geometry**
   - Use `sketch_operations` (`create_sketch`, `add_rectangle`, `add_circle`, `add_polygon`, `add_slot`, `add_constraint`) to define 2D profiles on `XY`, `XZ`, or `YZ`.
   - Apply features with `partdesign_operations` (`pad`, `pocket`, `revolution`, `groove`, `loft`, `additive_pipe`, `subtractive_pipe`, `hole`, `counterbore`, `countersink`, `fillet`, `chamfer`, `draft`, `thickness`, `mirror`, `linear_pattern`, `polar_pattern`, `rectangular_pattern`).
   - Use `part_operations` for CSG solids (`box`, `cylinder`, `sphere`, `cone`, `torus`, `wedge`), booleans (`fuse`, `cut`, `common`, `section`), transforms, and arrays.
   - Reserve `execute_python` for complex FreeCAD API scripting (e.g., helices, threads, custom math curves, Gear generators, batch queries). Assign output to `result`.

4. **Validate before exporting**
   - Run `measure_operations(operation="check_geometry", object_name="...")` and confirm `is_valid: true` and expected `solids` count.
   - Check `bounding_box` (and `mass_properties` with `density_g_cm3` if material weight matters).
   - Call `view_control(operation="screenshot", view_type="isometric")` to visually inspect the part (returns native PNG in GUI mode, SVG wireframe preview in headless mode).

5. **Export deliverables**
   - Use `export_import_operations` for `export_step`, `export_stl`, `export_3mf`, `export_obj`, `export_iges`, `export_brep`, or `export_svg`.
   - Save the editable source file with `document_operations(operation="save_as", filename="...FCStd")`.

## Reference

See [freecad-api-cheatsheet.md](./references/freecad-api-cheatsheet.md) for quick FreeCAD 1.0+ Python API patterns when using `execute_python`.
