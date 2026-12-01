"""Build the engineer-review sheet (xlsx + csv): one row per case."""
import glob
import json
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.properties import PageSetupProperties

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_XLSX = os.path.join(ROOT, "review", "SBC-Bench_review.xlsx")
OUT_CSV = os.path.join(ROOT, "review", "SBC-Bench_review.csv")

HEADERS = [
    ("case_id", "case_id", 26),
    ("level", "المستوى\nLevel", 8),
    ("category", "الفئة\nCategory", 18),
    ("desc", "وصف الحالة\nDescription", 58),
    ("inputs", "المدخلات الأساسية\nKey inputs", 52),
    ("answer", "الإجابة المرجعية\nReference answer", 46),
    ("source", "مصدر المعادلة\nFormula source", 40),
    ("clause", "بند SBC المطلوب التأكد منه\nSBC clause to verify", 38),
    ("tol", "سماحية %\ntol %", 9),
    ("split", "Split", 7),
    ("verdict", "رأي المراجع\nReviewer verdict", 16),
    ("corrected", "القيمة المصححة\nCorrected value", 22),
    ("notes", "ملاحظات المراجع\nReviewer notes", 26),
]

INSTR = [
    ("SBC-Bench v0.1 — ورقة مراجعة المهندس", ""),
    ("1", "افتح شيت «المراجعة». كل صف = حالة واحدة: المدخلات، الإجابة المرجعية، ومصدر المعادلة."),
    ("2", "راجع الحساب على نص SBC اللي عندك (إصدار ٢٠٢٤ أو اللي النظام بيتبناه)."),
    ("3", "في عمود «رأي المراجع» اختار: OK / صحّح / TO_VERIFY."),
    ("4", "لو الرقم غلط: اكتب الرقم الصح في «القيمة المصححة» وسبب مختصر في «ملاحظات المراجع»."),
    ("5", "عمود «بند SBC» فيه TO_VERIFY عن قصد. لو عارف رقم البند الصح اكتبه في الملاحظات."),
    ("", ""),
    ("مهم", "كل الإجابات PROVISIONAL: محسوبة بمعادلات مفتوحة (AISC 360-16 / ACI 318-19 / ASCE 7-16)."),
    ("", "مفيش رقم بند SBC متأكد منه في الملف ده."),
    ("", "حالات الحافة (رياح ناقصة، حمل زائد، تربة ضعيفة، ساحل) مالهاش رقم واحد: المرجع فيها «السلوك المطلوب»."),
    ("", "L3 (مباني كاملة) المرجع فيها قيم توازن أولية بس، مش تصميم كامل."),
    ("", "شيت «تفاصيل الحساب» فيه كل خطوة حسابية لكل حالة لو حبيت تدقق."),
    ("", "الوقت المتوقع: ٣-٥ دقايق للحالة، والحساب نفسه ٥-١٠ سطور."),
]


def compact(v, limit=230):
    if isinstance(v, dict):
        parts = []
        for k, x in v.items():
            if isinstance(x, list) and len(x) > 4:
                x = x[:4] + [f"... +{len(x)-4}"]
            parts.append(f"{k}={compact(x, 60)}")
        s = "; ".join(parts)
    elif isinstance(v, list):
        s = ", ".join(compact(x, 40) if not isinstance(x, (int, float)) else str(x) for x in v)
    elif isinstance(v, float):
        s = f"{v:g}"
    else:
        s = str(v)
    return s if len(s) <= limit else s[: limit - 1] + "…"


def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(ROOT, "cases", "*.json"))):
        case = json.load(open(f, encoding="utf-8"))
        ref = json.load(open(os.path.join(ROOT, "reference", case["case_id"] + "_ref.json"),
                             encoding="utf-8"))
        rows.append((case, ref))

    wb = Workbook()
    ws0 = wb.active
    ws0.title = "تعليمات"
    ws0.sheet_view.rightToLeft = False
    ws0.column_dimensions["A"].width = 6
    ws0.column_dimensions["B"].width = 95
    ws0.page_setup.orientation = "landscape"
    ws0.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws0.page_setup.fitToWidth = 1
    ws0.page_setup.fitToHeight = 0
    for r, (num, line) in enumerate(INSTR, start=1):
        a = ws0.cell(row=r, column=1, value=num)
        a.font = Font(size=11, bold=True)
        a.alignment = Alignment(horizontal="center", vertical="top")
        b = ws0.cell(row=r, column=2, value=line)
        b.font = Font(size=11, bold=(num in ("SBC-Bench v0.1 — ورقة مراجعة المهندس", "مهم")))
        b.alignment = Alignment(wrap_text=True, vertical="top", horizontal="right")
        ws0.row_dimensions[r].height = max(18, (len(line) // 90 + 1) * 18)

    ws = wb.create_sheet("المراجعة")
    ws.sheet_view.rightToLeft = True
    hdr_fill = PatternFill("solid", fgColor="1F4E5F")
    hdr_font = Font(bold=True, color="FFFFFF", size=10)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for i, (_, label, width) in enumerate(HEADERS, 1):
        c = ws.cell(row=1, column=i, value=label)
        c.fill = hdr_fill
        c.font = hdr_font
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
        c.border = border
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[1].height = 42

    lvl_fill = {1: "EAF3F8", 2: "FDF3E7", 3: "EDF7ED"}
    for r, (case, ref) in enumerate(rows, start=2):
        vals = [case["case_id"], case["level"], case["category"], case["description"],
                compact(case["input"]), compact(case["expected_output"]),
                case["reference_source"], case["sbc_clauses"][0],
                case["tolerance_pct"], case["split"], "", "", ""]
        for i, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top",
                                    horizontal="center" if i in (2, 9, 10, 11) else "left")
            c.border = border
            c.font = Font(size=9)
        for i in range(1, len(HEADERS) + 1):
            ws.cell(row=r, column=i).fill = PatternFill("solid", fgColor=lvl_fill[case["level"]])
        ws.row_dimensions[r].height = 74

    last = len(rows) + 1
    dv = DataValidation(type="list", formula1='"OK,صحّح,TO_VERIFY"', allow_blank=True,
                        showDropDown=False)
    dv.error = "اختار OK أو صحّح أو TO_VERIFY"
    dv.errorTitle = "قيمة غير مسموحة"
    ws.add_data_validation(dv)
    dv.add(f"K2:K{last}")
    ws.auto_filter.ref = f"A1:M{last}"
    ws.freeze_panes = "B2"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = "1:1"

    # calculation detail sheet
    ws2 = wb.create_sheet("تفاصيل الحساب")
    ws2.sheet_view.rightToLeft = False
    for i, (label, width) in enumerate([("case_id", 26), ("formula_source", 60),
                                        ("steps (JSON)", 120)], 1):
        c = ws2.cell(row=1, column=i, value=label)
        c.fill = hdr_fill
        c.font = hdr_font
        c.alignment = Alignment(vertical="center")
        ws2.column_dimensions[get_column_letter(i)].width = width
    for r, (case, ref) in enumerate(rows, start=2):
        ws2.cell(row=r, column=1, value=case["case_id"]).font = Font(size=9)
        ws2.cell(row=r, column=2, value=ref["formula_source"]).alignment = Alignment(wrap_text=True, vertical="top")
        ws2.cell(row=r, column=2).font = Font(size=9)
        ws2.cell(row=r, column=3, value=json.dumps(ref["steps"], ensure_ascii=False)).alignment = Alignment(wrap_text=True, vertical="top")
        ws2.cell(row=r, column=3).font = Font(size=8)
        ws2.row_dimensions[r].height = 60
    ws2.freeze_panes = "A2"

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    wb.save(OUT_XLSX)

    import csv
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow([h[1].replace("\n", " ") for h in HEADERS])
        for case, ref in rows:
            w.writerow([case["case_id"], case["level"], case["category"], case["description"],
                        compact(case["input"]), compact(case["expected_output"]),
                        case["reference_source"], case["sbc_clauses"][0],
                        case["tolerance_pct"], case["split"], "", "", ""])
    print("wrote", OUT_XLSX, "and", OUT_CSV, "rows:", len(rows))


if __name__ == "__main__":
    main()
