import json
from collections import Counter
from pathlib import Path
import ifcopenshell

root = Path(__file__).resolve().parent
week_paths = {week:root / f"schependomlaan-week{week}.ifc" for week in (26,27)}
data = {}
identifiers = {}
for week, path in week_paths.items():
    doc = ifcopenshell.open(str(path))
    elements = doc.by_type("IfcElement")
    counts = dict(sorted(Counter(x.is_a() for x in elements).items()))
    ids = [e.GlobalId for e in elements if e.GlobalId]
    identifiers[week] = set(ids)
    data[week] = {"schema":doc.schema, "elements":len(elements), "type_counts":counts,
                  "distinct_ids":len(identifiers[week]), "duplicates":len(ids)-len(identifiers[week]),
                  "bytes":path.stat().st_size}
old, new = identifiers[26], identifiers[27]
result = {"source":"Author-published as-planned IFC snapshots, not surveyed as-built data.",
          "weeks":data, "common_global_ids":len(old&new),
          "week26_only_global_ids":len(old-new), "week27_only_global_ids":len(new-old),
          "inventory_counts_match":data[26]["type_counts"]==data[27]["type_counts"]}
(root/"schependomlaan-comparison.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print(json.dumps(result,indent=2))

# Compare structural geometry at a fixed precision in world coordinates.
from ifcopenshell import geom
settings = geom.settings()
settings.set("use-world-coords", True)


def geometry_keys(week, kind):
    model = ifcopenshell.open(str(week_paths[week]))
    boxes, clouds = Counter(), Counter()
    errors = 0
    for entity in model.by_type(kind):
        try:
            shape = geom.create_shape(settings, entity)
            coords = shape.geometry.verts
            vertices = set(zip(*(coords[axis::3] for axis in range(3))))
            if not vertices:
                errors += 1
                continue
            axis = list(zip(*vertices))
            box = tuple(round(value, 3) for bound in (min, max) for value in map(bound, axis))
            vertex_set = tuple(sorted({tuple(round(v, 3) for v in xyz) for xyz in vertices}))
            boxes[box] += 1
            clouds[vertex_set] += 1
        except (RuntimeError, ValueError):
            errors += 1
    return boxes, clouds, errors


geometry = {}
for kind in ("IfcBeam", "IfcColumn"):
    a, a_vertices, a_errors = geometry_keys(26, kind)
    b, b_vertices, b_errors = geometry_keys(27, kind)
    geometry[kind] = {
        "week26_read": sum(a.values()), "week27_read": sum(b.values()),
        "unique_bbox_pairs": sum(n == 1 and b[k] == 1 for k, n in a.items()),
        "unique_vertex_set_pairs": sum(n == 1 and b_vertices[k] == 1 for k, n in a_vertices.items()),
        "error26": a_errors, "error27": b_errors,
    }
result["world_geometry_match_rounded_1mm"] = geometry
(root / "schependomlaan-comparison.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print(json.dumps(geometry, indent=2))
