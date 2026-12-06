"""Find coincident rooms first, then check identifiers quoted by the external study."""
from collections import defaultdict,Counter
from pathlib import Path
import json
import ifcopenshell
from ifcopenshell import geom
from ifcopenshell.util.shape import get_side_area
from ifcopenshell.util.element import get_psets

ROOT=Path(__file__).resolve().parent
BIB="https://publications.rwth-aachen.de/record/794978/files/794978.pdf#page=160"
PUBLISHED_IDS={"0qf1mmZjTBMRMW8ttJqleG","0bJ1uLaIzFOvpvhkN$XOpn"}


def main():
    doc=ifcopenshell.open(str(ROOT/"Smiley-West.ifc"))
    material_sets=doc.by_type('IfcMaterialProperties')
    invalid=[p.id() for p in material_sets if not p.Properties or not any(x is not None for x in p.Properties)]
    materials={'schema':doc.schema,'material_property_sets':len(material_sets),'sets_without_valid_properties':len(invalid),'step_ids':invalid}
    (ROOT/'smiley-material-schema.json').write_text(json.dumps(materials,indent=2)+'\n',encoding='utf8')
    cfg=geom.settings()
    cfg.set("use-world-coords",True)
    spaces=doc.by_type("IfcSpace")
    parsed=[]
    for space in spaces:
        try:
            shape=geom.create_shape(cfg,space)
            verts=shape.geometry.verts
            key=tuple(sorted({tuple(round(v,3) for v in verts[i:i+3]) for i in range(0,len(verts),3)}))
            if not key: continue
            area=get_side_area(shape.geometry,axis="Z")
            parsed.append((space,key,area))
        except (RuntimeError,ValueError):
            continue
    groups=defaultdict(list)
    for space,key,area in parsed:
        groups[key].append(dict(guid=space.GlobalId,name=space.Name,geometry_footprint_m2=area))
    dup=[group for group in groups.values() if len(group)>1]
    seen={room["guid"] for group in dup for room in group}
    classified={
        "source":BIB,"spaces_total":len(spaces),"spaces_meshed":len(parsed),
        "confirmed_published_example_ids_discovered":sorted(seen & PUBLISHED_IDS),
        "published_example_ids_not_discovered":sorted(PUBLISHED_IDS - seen),
        "repeated_guid_keys":sum(v>1 for v in Counter(s.GlobalId for s in spaces).values()),
        "coincident_geometry_groups":len(dup),
        "extra_instances_above_one_per_coincident_group":sum(len(g)-1 for g in dup),
        "coincident_extra_geometry_footprint_m2":sum(sum(x["geometry_footprint_m2"] for x in g[1:]) for g in dup),
        "published_duplicate_area_m2":137.6,
        "groups":dup
    }
    (ROOT/"smiley-audit.json").write_text(json.dumps(classified,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print({key:v for key,v in classified.items() if key!="groups"})
    print([group for group in dup if PUBLISHED_IDS & {item["guid"] for item in group}])


if __name__=="__main__":
    main()
