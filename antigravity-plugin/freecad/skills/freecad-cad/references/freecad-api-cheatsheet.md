# FreeCAD 1.0+ Python API Cheatsheet (for `execute_python`)

Pre-populated variables in `execute_python`:
- `FreeCAD` / `App`
- `Part`
- `doc` (`FreeCAD.ActiveDocument`)
- `FreeCADGui` / `Gui` (`None` in headless mode)

## Useful Patterns

### Create and inspect a primitive solid
```python
box = Part.makeBox(40, 30, 10)
obj = doc.addObject("Part::Feature", "Plate")
obj.Shape = box
doc.recompute()
result = {"volume": obj.Shape.Volume, "valid": obj.Shape.isValid()}
```

### Filter edges for selective filleting
```python
obj = doc.getObject("Pad")
vertical_edges = [
    e for e in obj.Shape.Edges
    if abs(e.BoundBox.XLength) < 1e-4 and abs(e.BoundBox.YLength) < 1e-4
]
result = {"vertical_edge_count": len(vertical_edges)}
```

### Find 1-based edge indices along Z
```python
obj = doc.getObject("Box")
indices = [
    i + 1 for i, e in enumerate(obj.Shape.Edges)
    if e.BoundBox.ZLength > 5.0
]
result = indices
```

### AttachmentSupport (FreeCAD 1.0 vs 0.21)
```python
if hasattr(sketch, "AttachmentSupport"):
    sketch.AttachmentSupport = [(plane_feat, "")]
else:
    sketch.Support = (plane_feat, [""])
sketch.MapMode = "FlatFace"
```

### Material densities (`density_g_cm3`)
- PLA: `1.24`
- PETG: `1.27`
- ABS: `1.04`
- Aluminum 6061: `2.70`
- Steel (mild): `7.85`
- Brass: `8.50`
