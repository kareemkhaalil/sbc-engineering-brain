"""Broad-phase geometry screen using world-coordinate bounding boxes in meters."""
import json
from pathlib import Path
import numpy as np
import ifcopenshell
from ifcopenshell import geom

ROOT = Path(__file__).resolve().parent
C = ROOT/"Medical-Dental Clinic"


def bounding_boxes(path, kind, cfg):
    doc = ifcopenshell.open(str(path))
    objs = doc.by_type(kind)
    it = geom.iterator(cfg,doc,num_threads=2,include=objs)
    records = []
    if it.initialize():
        while True:
            shape = it.get()
            points = np.asarray(shape.geometry.verts).reshape(-1,3)
            if points.size:
                records.append((shape.guid,points.min(axis=0),points.max(axis=0)))
            if not it.next():
                break
    return records, len(objs)


def pairs(a, b, threshold):
    lower = np.array([x[1] for x in b])
    upper = np.array([x[2] for x in b])
    found = []
    for guid,lo,hi in a:
        depths = np.minimum(hi,upper)-np.maximum(lo,lower)
        matches = np.flatnonzero((depths>threshold).all(axis=1))
        for idx in matches:
            found.append(dict(column_guid=guid, segment_guid=b[idx][0],
                              overlap_xyz_m=[float(x) for x in depths[idx]]))
    return sorted(found,key=lambda row:(row["column_guid"],row["segment_guid"]))


def main():
    cfg=geom.settings()
    cfg.set("use-world-coords",True)
    test_column = [("control",np.zeros(3),np.ones(3))]
    test_duct = [
        ("overlap", np.array([0.9,0.3,0.3]),np.array([1.2,0.6,0.6])),
        ("touch", np.array([1,0.3,0.3]),np.array([1.2,0.6,0.6])),
        ("clear", np.array([1.1,0.3,0.3]),np.array([1.2,0.6,0.6])),
    ]
    assert [x["segment_guid"] for x in pairs(test_column,test_duct,0.025)] == ["overlap"]
    columns,col_total=bounding_boxes(C/"Clinic_Structural.ifc","IfcColumn",cfg)
    by_system={}
    for filename in ("Clinic_HVAC.ifc","Clinic_Plumbing.ifc"):
        segments,seg_total=bounding_boxes(C/filename,"IfcFlowSegment",cfg)
        results={}
        for name,tol in (("positive",0.0),("25_mm",0.025),("50_mm",0.05)):
            hits=pairs(columns,segments,tol)
            results[name]={"count":len(hits),"pairs":hits}
        assert results["50_mm"]["count"] <= results["25_mm"]["count"]
        by_system[filename]=dict(columns_meshed=len(columns),columns_total=col_total,
            segments_meshed=len(segments),segments_total=seg_total,candidates=results)
        print(filename,len(columns),len(segments),{k:v["count"] for k,v in results.items()},flush=True)
    result=dict(method="AABB overlap along each axis; candidates only, no solid intersection classification",
                positive_negative_control="one overlapping, one touching, and one separated; only overlapping detected",
                systems=by_system)
    (ROOT/"clinic-clash-audit.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
