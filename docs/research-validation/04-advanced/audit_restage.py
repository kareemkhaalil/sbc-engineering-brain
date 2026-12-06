"""Read published task completion evidence and its element links without loading geometry."""
from collections import Counter
from pathlib import Path
import hashlib, json, re
import ifcopenshell

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/"Restage.ifc"
SOURCE_MD5="45b7223611d7a07e748c608bcbb1767b"
RECORD=re.compile(rb"^#\d+=(?:IFCTASK|IFCTASKTIME|IFCRELASSIGNSTOCONTROL|IFCWORKSCHEDULE|IFCRELNESTS)\(")
PRODUCT_LINK=re.compile(rb"^#\d+=IFCRELASSIGNSTOPRODUCT\(.*,\((#[\d, #]+)\),[^,]+,#(\d+)\);\s*$")
ENTITY=re.compile(rb"^#(\d+)=(\w+)\(")


def read_schedule():
    with SOURCE.open("rb") as stream:
        header=stream.read(600).split(b"DATA;",1)[0].decode("utf-8")
    with SOURCE.open("rb") as stream:
        rows=[line.strip().decode("utf-8") for line in stream if RECORD.match(line)]
    return ifcopenshell.file.from_string(header+"DATA;\n"+"\n".join(rows)+"\nENDSEC;\nEND-ISO-10303-21;")


def main():
    with SOURCE.open("rb") as stream:
        assert hashlib.file_digest(stream,"md5").hexdigest()==SOURCE_MD5
    schedule=read_schedule()
    tasks={row.id():row for row in schedule.by_type("IfcTask")}
    products={key:set() for key in tasks}
    link_rows=0
    with SOURCE.open("rb") as stream:
        for line in stream:
            m=PRODUCT_LINK.match(line)
            if m:
                link_rows+=1
                product=int(m[2])
                for key in re.findall(rb"#(\d+)",m[1]):
                    if int(key) in products:
                        products[int(key)].add(product)
    ids=set().union(*products.values())
    kinds={}
    with SOURCE.open("rb") as stream:
        for line in stream:
            m=ENTITY.match(line)
            if m and int(m[1]) in ids:
                kinds[int(m[1])]=m[2].decode()
    assert len(kinds)==len(ids)
    rows=[]
    for key,t in tasks.items():
        tt=t.TaskTime
        time=tt.ActualFinish if tt else None
        rows.append(dict(name=t.Name, guid=t.GlobalId, task_entity=key, actual_finish=time,
            assigned_products=len(products[key]),
            product_classes=dict(Counter(kinds[p] for p in products[key]))))
    result=dict(md5=SOURCE_MD5, schedule_types=[x.PredefinedType for x in schedule.by_type("IfcWorkSchedule")],
        link_records_parsed=link_rows, task_count=len(rows),
        dated_tasks=sum(r["actual_finish"] is not None for r in rows),
        undated_tasks=sum(r["actual_finish"] is None for r in rows),
        unique_products_linked_to_tasks=len(ids),
        products_linked_to_multiple_tasks=sum(n>1 for n in Counter(p for group in products.values() for p in group).values()),
        tasks=rows)
    (ROOT/"restage-audit.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    print({k:v for k,v in result.items() if k!="tasks"})
    print([item for item in rows if not item["actual_finish"]])


if __name__=="__main__":
    main()
