"""
01_ingest_references.py
-----------------------
محرك فهرسة PDF محلي 100% — لا يحتاج أي API Key.
يقرأ ملفات PDF من 01_Raw_References/ باستخدام PyMuPDF (fitz)،
ويحفظ نص كل صفحة في ملفات .txt مفهرسة + ملخص جدول محتويات (TOC)
في مجلد مخبأ: engine/.pdf_cache/
"""

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF

# المسارات
ENGINE_DIR = Path(__file__).resolve().parent
VAULT_ROOT = ENGINE_DIR.parent
RAW_DIR = VAULT_ROOT / "01_Raw_References"
CACHE_DIR = ENGINE_DIR / ".pdf_cache"
MANIFEST_PATH = ENGINE_DIR / "ingested_manifest.json"


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {}


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def clean_text(raw: str) -> str:
    """تنظيف النص المستخلص: إزالة أسطر فارغة متكررة ومسافات زائدة."""
    lines = raw.splitlines()
    cleaned = []
    for line in lines:
        stripped = line.rstrip()
        # تقليل أسطر فارغة متتالية
        if not stripped and cleaned and not cleaned[-1]:
            continue
        cleaned.append(stripped)
    return "\n".join(cleaned)


def extract_pdf(pdf_path: Path) -> tuple[list[str], list[tuple]]:
    """
    استخلاص نص PDF صفحة بصفحة + جدول المحتويات الداخلي.
    Returns: (pages_text_list, toc_entries)
    """
    doc = fitz.open(str(pdf_path))
    toc = doc.get_toc(simple=True)  # [(level, title, page_num), ...]

    pages = []
    for i, page in enumerate(doc):
        page_num = i + 1
        raw = page.get_text("text")
        text = clean_text(raw)
        if text.strip():
            pages.append(f"[Page {page_num}]\n{text}")
        else:
            pages.append(f"[Page {page_num}]\n(صفحة فارغة أو ممسوحة ضوئياً)")

    doc.close()
    return pages, toc


def save_index(pdf_path: Path, pages: list[str], toc: list[tuple]) -> Path:
    """حفظ الفهرس النصي وملف جدول المحتويات في .pdf_cache/."""
    safe_name = re.sub(r'[^\w\-.]', '_', pdf_path.stem)
    out_dir = CACHE_DIR / safe_name
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. ملف النص الكامل المفهرس بأرقام الصفحات
    full_text_path = out_dir / "full_text.txt"
    full_text_path.write_text(
        "\n\n".join(pages), encoding="utf-8"
    )

    # 2. ملف جدول المحتويات
    toc_path = out_dir / "toc.txt"
    if toc:
        toc_lines = []
        for level, title, page_num in toc:
            indent = "  " * (level - 1)
            toc_lines.append(f"{indent}- {title} ... Page {page_num}")
        toc_path.write_text("\n".join(toc_lines), encoding="utf-8")
    else:
        toc_path.write_text("(لا يوجد جدول محتويات مضمّن في ملف الـ PDF)", encoding="utf-8")

    # 3. ملف ملخص الإحصائيات
    stats = {
        "source_file": pdf_path.name,
        "total_pages": len(pages),
        "has_toc": bool(toc),
        "toc_entries_count": len(toc),
        "indexed_at": datetime.now().isoformat(timespec="seconds"),
        "text_file": "full_text.txt",
        "toc_file": "toc.txt",
    }
    (out_dir / "index_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return out_dir


def ingest_all(scan_dir: Path | None = None):
    """فهرسة كل ملفات PDF في المجلد المحدد أو 01_Raw_References/ بالكامل."""
    target = scan_dir or RAW_DIR
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest()

    pdf_files = sorted(target.rglob("*.pdf"))
    if not pdf_files:
        print(f"ℹ️ لا توجد ملفات PDF في {target}")
        return

    print(f"📂 تم العثور على {len(pdf_files)} ملف PDF في {target.relative_to(VAULT_ROOT)}\n")

    for pdf_path in pdf_files:
        rel_key = str(pdf_path.relative_to(VAULT_ROOT))
        current_hash = file_sha256(pdf_path)

        if rel_key in manifest and manifest[rel_key].get("sha256") == current_hash:
            print(f"⏭️ لم يتغير: {pdf_path.name}")
            continue

        print(f"📄 فهرسة: {pdf_path.name} ...", end=" ")
        try:
            pages, toc = extract_pdf(pdf_path)
            out_dir = save_index(pdf_path, pages, toc)

            manifest[rel_key] = {
                "sha256": current_hash,
                "cache_dir": str(out_dir.relative_to(ENGINE_DIR)),
                "total_pages": len(pages),
                "indexed_at": datetime.now().isoformat(timespec="seconds"),
            }
            save_manifest(manifest)
            print(f"✅ {len(pages)} صفحة → {out_dir.relative_to(ENGINE_DIR)}")
        except Exception as e:
            print(f"❌ خطأ: {e}")

    print(f"\n🏁 اكتمل. الملفات المفهرسة في: engine/.pdf_cache/")


if __name__ == "__main__":
    # يمكن تمرير مسار فرعي كمعامل اختياري
    scan = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if scan and not scan.is_absolute():
        scan = VAULT_ROOT / scan
    ingest_all(scan)
