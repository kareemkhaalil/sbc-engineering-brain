"""Self-check for the Engineering QA Gatekeeper logic used in agy-gemini/serve.py."""

import io
import zipfile


def check_zip_xlsx_bytes(zip_bytes: bytes) -> list[str]:
    import openpyxl

    bad_tokens = ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "NAN", "TBD", "TODO", "PLACEHOLDER")
    issues: list[str] = []
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        for name in zf.namelist():
            if not name.lower().endswith(".xlsx"):
                continue
            wb = openpyxl.load_workbook(io.BytesIO(zf.read(name)), data_only=False)
            for sname in wb.sheetnames:
                ws = wb[sname]
                non_empty_rows = 0
                for row in ws.iter_rows(values_only=True):
                    vals = [v for v in row if v is not None and str(v).strip() != ""]
                    if vals:
                        non_empty_rows += 1
                        for v in vals:
                            if any(tok in str(v).strip().upper() for tok in bad_tokens):
                                issues.append(f"{name} [{sname}]: bad cell {v!r}")
                                break
                if non_empty_rows <= 1:
                    issues.append(f"{name} [{sname}]: empty or header-only")
    return issues


def _make_zip(rows_by_sheet: dict[str, list[list[object]]]) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    first = True
    for sheet, rows in rows_by_sheet.items():
        ws = wb.active if first else wb.create_sheet(sheet)
        ws.title = sheet
        first = False
        for r in rows:
            ws.append(r)
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("lateral_schedule.xlsx", xlsx_buf.getvalue())
    return zip_buf.getvalue()


if __name__ == "__main__":
    empty_zip = _make_zip({"Panels": [["Mark", "Shear_kips"]]})
    empty_issues = check_zip_xlsx_bytes(empty_zip)
    assert len(empty_issues) == 1 and "empty or header-only" in empty_issues[0], empty_issues

    good_zip = _make_zip({"Panels": [["Mark", "Shear_kips"], ["P1", 12.5]]})
    good_issues = check_zip_xlsx_bytes(good_zip)
    assert good_issues == [], good_issues
    print("PASS: QA Gatekeeper schedule checks verified (empty caught, populated passed).")
