"""Read-only checks for public BIM and COBie releases."""
import argparse, json, re, warnings
from collections import Counter, defaultdict
from pathlib import Path

import ifcopenshell
from ifcopenshell import geom
from ifcopenshell.util.element import get_psets
from ifcopenshell.util.shape import get_side_area, get_volume
from ifcopenshell.util.unit import calculate_unit_scale
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
GUID = re.compile(r"[0-3][0-9A-Za-z_$]{21}\Z")
MISSING = {"", "n/a", "na", "none", "serialnumber", "installationdate", "warrantystartdate"}


def save(name, data):
    (ROOT/name).write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n",encoding="utf8")


def norm(v):
    return str(v or "").strip().casefold()


def valid(v):
    return norm(v) not in MISSING


def read_tab(book, name):
    rows = book[name].values
    keys = next(rows)
    return [dict(zip(keys, row)) for row in rows if valid(row[0])]


def workbook(path):
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")
        book = load_workbook(path,read_only=True,data_only=True)
        try:
            return {k:read_tab(book,k) for k in ("Component","Type","Space")}
        finally:
            book.close()


def missing_space(value, names):
    if not valid(value) or norm(value) in names:
        return False
    return any(norm(part) not in names for part in re.split(r"[,;]",str(value)) if part.strip())


def handover(folder):
    coverage = defaultdict(set)
    classes = defaultdict(set)
    models = {}
    for path in sorted(folder.glob("*.ifc")):
        model = ifcopenshell.open(str(path))
        elements = model.by_type("IfcElement")
        ids = Counter(x.GlobalId for x in elements if x.GlobalId)
        for entity in elements:
            if entity.GlobalId:
                coverage[entity.GlobalId].add(path.name)
                classes[entity.GlobalId].add(entity.is_a())
        models[path.name] = dict(schema=model.schema, elements=len(elements), length_unit_to_m=calculate_unit_scale(model),
             repeated_id_keys=sum(n>1 for n in ids.values()), counts={kind:len(model.by_type(kind)) for kind in
             ("IfcBeam","IfcColumn","IfcFlowSegment","IfcSpace","IfcElementQuantity","IfcStructuralAnalysisModel")})
    sheets = {}
    phases = {}
    for path in sorted(folder.glob("*.xlsx")):
        book = workbook(path)
        components = book["Component"]
        phases["handover" if "handover" in path.name.casefold() else "design"] = components
        type_names = {norm(x["Name"]) for x in book["Type"]}
        spaces = {norm(x["Name"]) for x in book["Space"]}
        assert missing_space("__unlisted_positive_control__", spaces)
        assert not missing_space(next(iter(spaces)), spaces)
        keys = Counter(norm(row["Name"]) for row in components)
        eligible = [str(row.get("ExtIdentifier") or "").strip() for row in components]
        eligible = [value for value in eligible if GUID.fullmatch(value)]
        no_spaces = [row for row in components if missing_space(row.get("Space"),spaces)]
        no_types = [row for row in components if valid(row.get("TypeName")) and norm(row["TypeName"]) not in type_names]
        sheets[path.name] = dict(component_rows=len(components), duplicate_name_keys=sum(v>1 for v in keys.values()),
            usable_guid_rows=len(eligible), resolved_in_selected_ifc=sum(g in coverage for g in eligible),
            unresolved_in_selected_ifc=sum(g not in coverage for g in eligible),
            ids_in_multiple_files=sum(len(coverage.get(g,()))>1 for g in eligible),
            unresolved_space_refs=len(no_spaces), unresolved_type_refs=len(no_types),
            no_space_value=sum(not valid(x.get("Space")) for x in components),
            no_type_value=sum(not valid(x.get("TypeName")) for x in components),
            serial_reported=sum(valid(x.get("SerialNumber")) for x in components),
            installation_date_reported=sum(valid(x.get("InstallationDate")) for x in components),
            space_samples=[{k:x[k] for k in ("Name","Space")} for x in no_spaces[:10]],
            type_samples=[{k:x[k] for k in ("Name","TypeName")} for x in no_types[:10]])
    design, delivery = ({norm(row["Name"]):row for row in phases[key]} for key in ("design","handover"))
    shared = design.keys() & delivery.keys()
    return dict(models=models, sheets=sheets, shared_component_names=len(shared),
                design_only_names=len(design.keys()-delivery.keys()), handover_only_names=len(delivery.keys()-design.keys()),
                serial_newly_present=sum(not valid(design[k]["SerialNumber"]) and valid(delivery[k]["SerialNumber"]) for k in shared),
                installation_newly_present=sum(not valid(design[k]["InstallationDate"]) and valid(delivery[k]["InstallationDate"]) for k in shared),
                global_ids_seen_in_multiple_files=sum(len(x)>1 for x in coverage.values()),
                shared_ids_with_mixed_element_class=sum(len(x)>1 for x in classes.values()))


def quantities():
    model = ifcopenshell.open(str(ROOT/"AC20-FZK-Haus.ifc"))
    cfg = geom.settings()
    cfg.set("use-world-coords", True)
    rows = []
    for slab in model.by_type("IfcSlab"):
        if slab.PredefinedType not in {"BASESLAB","FLOOR"}:
            continue
        mesh = geom.create_shape(cfg,slab)
        area = get_side_area(mesh.geometry,axis="Z")
        volume = get_volume(mesh.geometry)
        qto = get_psets(slab,qtos_only=True)["BaseQuantities"]
        rows.append(dict(guid=slab.GlobalId, type=slab.PredefinedType, name=slab.Name,
            ifc_gross_area_m2=qto["GrossArea"], ifc_net_area_m2=qto["NetArea"],
            geometric_area_m2=area, ifc_net_volume_m3=qto["NetVolume"], geometric_volume_m3=volume,
            net_area_delta_m2=area-qto["NetArea"], net_volume_delta_m3=volume-qto["NetVolume"]))
    base, = [r for r in rows if r["type"]=="BASESLAB"]
    return dict(manual_reference_m2=120, reference_table="RWTH Aachen Table 6.1 GRF manual, m2",
                reference_url="https://publications.rwth-aachen.de/record/794978/files/794978.pdf#page=158",
                geometric_minus_reference_m2=base["geometric_area_m2"]-120, slabs=rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("handover","quantities"))
    mode=parser.parse_args().mode
    if mode=="handover":
        data={name:handover(ROOT/name) for name in ("Medical-Dental Clinic","Duplex Apartment")}
        save("handover-audit.json",data)
        for name,v in data.items():
            print(name,len(v["models"]),v["shared_component_names"],v["serial_newly_present"])
            for sheet,d in v["sheets"].items():
                print(sheet,{k:v for k,v in d.items() if not isinstance(v,list)})
    else:
        data=quantities()
        save("quantity-audit.json",data)
        print(json.dumps(data,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
