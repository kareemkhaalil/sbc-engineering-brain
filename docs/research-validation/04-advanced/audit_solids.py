"""Compute closed-solid overlaps only for the shortlisted IFC geometry candidates."""
import json, sys
from pathlib import Path
import numpy as np
import ifcopenshell
from ifcopenshell import geom

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"deps"))
from manifold3d import Manifold, Mesh, Error

C=ROOT/"Medical-Dental Clinic"


def solid(doc,guid,cfg,origin):
    shape=geom.create_shape(cfg,doc.by_guid(guid))
    positions=np.array(shape.geometry.verts).reshape((-1,3))-origin
    triangles=np.asarray(shape.geometry.faces).reshape((-1,3))
    mesh=Mesh(vert_properties=np.ascontiguousarray(positions,dtype=np.float32),
              tri_verts=np.ascontiguousarray(triangles,dtype=np.uint32))
    mesh.merge()
    result=Manifold(mesh)
    if result.status()!=Error.NoError or result.is_empty() or result.volume()<=0:
        raise ValueError(f"Unusable solid {guid}: {result.status()}")
    return result


def main():
    # Analytic controls: solid penetration 0.5 m3, face touch and gap.
    cube=Manifold.cube((1,1,1))
    assert abs((cube ^ cube.translate((0.5,0,0))).volume()-0.5)<1e-8
    assert (cube ^ cube.translate((1,0,0))).volume()<1e-8
    assert (cube ^ cube.translate((1.1,0,0))).volume()<1e-8
    cfg=geom.settings()
    cfg.set("use-world-coords",True)
    wide=json.loads((ROOT/"clinic-clash-audit.json").read_text(encoding="utf8"))
    columns=ifcopenshell.open(str(C/"Clinic_Structural.ifc"))
    result={}
    for filename, scope in wide["systems"].items():
        services=ifcopenshell.open(str(C/filename))
        rows=[]
        for item in scope["candidates"]["positive"]["pairs"]:
            try:
                col=columns.by_guid(item["column_guid"])
                model=geom.create_shape(cfg,col)
                origin=np.asarray(model.geometry.verts).reshape((-1,3))[0]
                a=solid(columns,item["column_guid"],cfg,origin)
                b=solid(services,item["segment_guid"],cfg,origin)
                intersection=a ^ b
                if intersection.status()!=Error.NoError:
                    raise ValueError(str(intersection.status()))
                v=intersection.volume()
                rows.append(item | {"intersection_m3":v, "status":"overlap" if v>1e-7 else "no_volume_overlap"})
            except (ValueError,RuntimeError) as exc:
                rows.append(item | {"status":"unresolved_mesh","reason":str(exc)})
        result[filename]=rows
        print(filename,{s:sum(x["status"]==s for x in rows) for s in
              ("overlap","no_volume_overlap","unresolved_mesh")},flush=True)
    data=dict(method="Positive closed triangulated solid overlap on the positive world-coordinate axis-overlap shortlist only. Acceptability was not assessed.",
              controls="0.5 m3 intersection correct; contact and gap zero", results=result)
    (ROOT/"clinic-solid-audit.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
