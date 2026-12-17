"""Validate paper/main.tex structure and package a flat POSIX-slash dist/arxiv_submission.zip."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER_DIR = ROOT / "paper"


def main() -> None:
    tex_path = PAPER_DIR / "main.tex"
    tex = tex_path.read_text(encoding="utf-8")

    begins = re.findall(r"\\begin\{([^}]+)\}", tex)
    ends = re.findall(r"\\end\{([^}]+)\}", tex)
    assert sorted(begins) == sorted(ends), f"Environment mismatch: {begins} vs {ends}"

    clean = re.sub(r"\\[{}%]", "", tex)
    clean = re.sub(r"%.*", "", clean)
    assert clean.count("{") == clean.count("}"), f"Brace mismatch: {clean.count('{')} vs {clean.count('}')}"

    figs = re.findall(r"\\includegraphics\[[^\]]*\]\{([^}]+)\}", tex)
    assert len(figs) == 5, f"Expected 5 figures (Stage 1 + Stage 2), found {figs}"

    for fname in ("paper_v2_submission.zip", "arxiv_submission.zip"):
        out_zip = ROOT / "dist" / fname
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(tex_path, arcname="main.tex")
            for fg in figs:
                fp = PAPER_DIR / fg
                assert fp.exists(), f"Missing figure: {fp}"
                zf.write(fp, arcname=fg.replace("\\", "/"))
        print(f"Built {out_zip} ({out_zip.stat().st_size / 1024:.1f} KB)")
    with zipfile.ZipFile(ROOT / "dist" / "paper_v2_submission.zip") as zf:
        print("Contents:", zf.namelist())


if __name__ == "__main__":
    main()
