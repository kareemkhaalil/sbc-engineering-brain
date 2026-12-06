import csv, hashlib, json
from collections import Counter
from pathlib import Path
import ifcopenshell
from ifcopenshell.util.unit import calculate_unit_scale

root = Path(__file__).resolve().parent
out = root / "transfer-pilot"
out.mkdir(exist_ok=True)
guid = "162MeaL4P16Bw4x0M0wLQQ"
models = ("braced-frame-2d.ifcfem", "steel-hall.ifcfem", "bim4eeb-fin.ifc")


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(path, revision, revised_path=None):
    if path.suffix == ".ifc":
        model = ifcopenshell.open(str(path))
        inventory = Counter(e.is_a() for e in model.by_type("IfcElement"))
        point = model.by_guid(guid).ObjectPlacement.RelativePlacement.Location
        x,y,z = point.Coordinates
        facts = {"schema":model.schema, "qto_sets":len(model.by_type("IfcElementQuantity")),
                 "column_local_x_m": x*calculate_unit_scale(model)}
        if revised_path:
            assert len(model.get_inverse(point)) == 1
            point.Coordinates = (x + 0.15/calculate_unit_scale(model), y, z)
            model.write(str(revised_path))
    else:
        top = read(path)
        frame = top.get("model3d", top)
        inventory = Counter(b.get("profileName", b.get("profile")) for b in frame["beams"])
        load = frame["loads"][0]
        field = "fx" if "model3d" in top else "q"
        facts = {"nodes":len(frame["nodes"]), "members":len(frame["beams"]),
                 "supports":len(frame["supports"]), "changed_load_field":field,
                 "load_value":load[field]}
        if revised_path:
            load[field] *= 1.10
            save(revised_path, top)
    return {"revision":revision, "sha256":sha(path), "counts":dict(sorted(inventory.items()))}, facts


def evaluate(report, model_record):
    readable = report is not None and isinstance(report.get("counts"), dict)
    values = readable and report["counts"] == model_record["counts"]
    current = values and all(report[k]==model_record[k] for k in ("revision","sha256"))
    return [readable, values, current]


cases, inventory = [], {}
for filename in models:
    source = root / filename
    build = out / source.stem
    build.mkdir(exist_ok=True)
    r1_file = build / ("r1" + source.suffix)
    r0,before = snapshot(source, "r0", r1_file)
    r1,after = snapshot(r1_file, "r1")
    assert r0["counts"] == r1["counts"] and r0["sha256"] != r1["sha256"] and before != after
    if source.suffix == ".ifc":
        assert abs(after["column_local_x_m"] - before["column_local_x_m"] - 0.15) < 1e-7
    bad = dict(r1["counts"])
    bad[next(iter(bad))] += 1
    variants = {
        "clean": (r1, [True, True, True]),
        "wrong_count": (r1 | {"counts":bad}, [True, False, False]),
        "stale_same_counts": (r0, [True, True, False]),
        "missing": (None, [False, False, False]),
    }
    for name,(report,expected) in variants.items():
        if report is not None:
            path = build / (name+".json")
            save(path, report)
            report = read(path)
        result = evaluate(report,r1)
        assert result == expected and evaluate(report,r1) == result
        cases.append(dict(zip(("model","case","readable_pass","counts_pass","provenance_pass"),
                              [source.stem, name,*result])))
    inventory[source.stem] = {"source":r0, "synthetic_revision":r1, "before":before, "after":after}
save(out/"inventory.json",inventory)
with (out/"comparison.csv").open("w",newline="",encoding="utf-8-sig") as stream:
    writer=csv.DictWriter(stream,list(cases[0]))
    writer.writeheader()
    writer.writerows(cases)
summary = {
  key: {"faults_flagged":sum(not r[key] for r in cases if r["case"]!="clean"),
        "clean_flagged":sum(not r[key] for r in cases if r["case"]=="clean")}
  for key in ("readable_pass","counts_pass","provenance_pass")}
save(out/"summary.json",summary)
print(json.dumps(summary,indent=2))
