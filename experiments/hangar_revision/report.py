"""Write the pilot report from the measured results and original engine records."""
import argparse
from pathlib import Path
from statistics import median

from generate import PROJECTS, REVISIONS, read

METHODS = {
    "qa_flag": "بوابات المشروع",
    "direct_flag": "البوابات وفحص وجود الملفات والقيم",
    "revision_flag": "الفحص المباشر وتتبّع المراجعة",
}


def report(data):
    runs = read(data / ("runs-" + "-".join(REVISIONS) + ".json"))
    rows = read(data / "comparison_raw.json")
    summary = read(data / "comparison_summary.json")
    lines = [
        "# نتيجة تجربة اتساق مخرجات الهناجر",
        "",
        "التجربة تقيس اتساق حزم التحليل والأساسات والحصر بعد التعديل. "
        "الحزم الاختبارية مبنية على تشغيل محلي لحالتي الرياض والدمام.",
        "",
        "## النتيجة",
        "",
        "| الطريقة | حزم مختلة أُبلغ عنها | حزم مختلة مرت | إنذارات على ضوابط سليمة |",
        "|---|---:|---:|---:|",
    ]
    for key, label in METHODS.items():
        result = summary[key]
        lines.append(f"| {label} | {result['fault_detected']} | {result['fault_missed']} | {result['clean_alert']} |")
    lines.extend(["", "| نوع الحالة | العدد | البوابات | مع الفحص المباشر | مع التتبّع |",
                  "|---|---:|---:|---:|---:|"])
    for fault, label in (("stale", "ملف من مراجعة سابقة"), ("value", "قيمة معدلة"),
                         ("missing", "دليل ناقص"), ("clean", "ضابط سليم")):
        selected = [row for row in rows if row["fault"] == fault]
        alerts = [str(sum(row[key] for row in selected)) for key in METHODS]
        lines.append("| " + " | ".join([label, str(len(selected)), *alerts]) + " |")
    lines.extend(["", "أُعيد فحص كل حزمة مرتين وتطابقت الأحكام. أرقام الوقت قياس محلي لوقت الفاحص.", ""])
    for key in ("qa", "direct_extra", "revision_extra"):
        med = median(row["milliseconds"][key] for row in rows)
        lines.append(f"- وسيط زمن {key} بلغ {med:.2f} مللي ثانية.")
    alone = [row for row in rows if row["revision_flag"] and not row["direct_flag"]]
    lines.extend(["", "## ما أضافه تتبّع المراجعة", ""])
    if alone:
        for row in alone:
            file = row["expected_affected_file"]
            lines.append(f"- {row['case']} — {file}")
        lines.append("")
        lines.append("الفحص الإضافي أثبت إصدار الملف ومصدره في الحزمة. القيمة العملية للإنذار تعتمد على حاجة الفريق إلى إثبات صدور الملف عن المراجعة الحالية.")
    else:
        lines.append("لم يضف تتبّع المراجعة اكتشافًا فوق الفحص المباشر في عينة التجربة.")
    lines.extend(["", "## إعادة توليد المشاريع", "",
                  "| المشروع | المراجعة | كود الخروج | مرشح اجتاز المحسّن | OpenSees | QA | المدادة | ضغط الرياح kPa |",
                  "|---|---|---:|---|---|---|---|---:|"])
    for row in runs:
        lines.append(f"| {row['city']} | {row['revision']} | {row['returncode']} | "
                     f"{row['optimizer_passed']} | {row['opensees']} | {row['qa']} | "
                     f"{(row['sections'] or {}).get('purlins', '—')} | "
                     f"{(row['wind'] or {}).get('qz_kpa', '—')} |")
    lines.extend(["", "## المخرجات الأصلية وضوابط الاختبار", ""])
    for city in PROJECTS:
        for revision in REVISIONS:
            fixture = read(data / "templates" / city / revision / "fixture.json")
            for finding in fixture["raw_findings"]:
                lines.append(f"- {city}/{revision} — {finding['file']} — "
                             f"{finding['check']}: المرجع {finding.get('expected')}، "
                             f"المخرج {finding.get('actual')}.")
    lines.extend([
        "",
        "بعض ضوابط الاختبار احتاجت توحيد تسمية الخرسانة أو الأسمنت لكي يكون المتوقع متسقًا. "
        "سجلنا هذه التسويات في ملفات fixture.json، واحتفظنا بالمخرجات الأصلية وبصماتها. "
        "التسوية تخص التحكم في تجربة كشف التناقض، ولا تتضمن إعادة تسعير أو تحققًا هندسيًا مستقلًا. "
        "الأخطاء المتعمدة والنتائج الطبيعية معروضة في سجلات منفصلة.",
        "",
        "الوحدات المستقلة في التجربة مشروعان. الـ24 حزمة مشتقة منهما، وبعض أخطائها مصطنع. "
        "النتائج تخص الحالات والحقول وقواعد الفحص المختبرة. "
        "للدراسة التالية نحتاج حزمًا معدلة من مشروع خارجي وتحديد الأثر الهندسي لكل اختلاف بمراجعة مستقلة.",
        "",
        "[الجدول الكامل](comparison.csv) · [النتائج التفصيلية](comparison_raw.json) · "
        "[سجل توليد المشاريع](runs-r0-section-material-wind.json)",
        "",
    ])
    (data / "REPORT.ar.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    report(parser.parse_args().output.resolve())
