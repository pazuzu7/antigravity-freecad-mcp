# FreeCAD CAD Modeling Guidelines

- Default units are millimeters (mm) for lengths and degrees for angles.
- Always call `check_connection` before the first modeling operation in a session to confirm whether FreeCAD is running in GUI socket mode or headless `freecadcmd` mode.
- Prefer parametric workflows (`sketch_operations` + `partdesign_operations` inside a `PartDesign::Body`) whenever the user asks for an editable mechanical part; use `part_operations` for quick primitives or boolean assemblies.
- When running in headless mode, provide explicit `edges` / `faces` indices (or `all_edges=true`) for fillet, chamfer, draft, and thickness operations because interactive GUI selection is unavailable.
- Always call `measure_operations(operation="check_geometry")` and `bounding_box` to validate solid integrity and dimensions before exporting STEP, STL, 3MF, or IGES files.
- When using `execute_python`, keep `auto_recompute=true` (or call `doc.recompute()` explicitly) and assign the summary to `result` for clean structured output.
- In GUI mode, capture `view_control(operation="screenshot")` to visually inspect geometry after major modeling milestones; in headless mode, inspect the returned SVG wireframe preview or export SVG.
