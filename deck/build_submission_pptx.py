"""Create DeepThink_Submission_Deck.pptx & .pdf from DeepThink_Innodata_Hackathon.pptx without altering the template."""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

SLIDE_REPLACEMENTS: dict[str, list[tuple[str, str, int]]] = {
    "ppt/slides/slide1.xml": [
        ('<a:srgbClr val="196EB6"/>', '<a:srgbClr val="111111"/>', 4),
    ],
    "ppt/slides/slide2.xml": [
        ("commit cf19179e)", "commit cf19179e8e2f)", 1),
        ("commit cf19179e where", "commit cf19179e8e2f where", 1),
    ],
    "ppt/slides/slide4.xml": [
        ("1,898 regression tests", "1,930 regression tests", 1),
    ],
    "ppt/slides/slide6.xml": [
        ("click-ip-network-param-type (f2p=3, p2p=39)", "click-ip-network-param-type (f2p=3, p2p=71)", 1),
        (
            "validation_summary.json, variation_report.json, VALIDATION_EVIDENCE.md",
            "validation_summary.json, variation_report.json, VALIDATION_EVIDENCE.md, validation_dashboard.html",
            1,
        ),
    ],
    "ppt/slides/slide8.xml": [
        (
            "Antigravity AI Coding Assistant (Gemini 4 Hydrogen) for engineering &amp; AST blueprint design",
            "Antigravity AI Coding Assistant (Google DeepMind) for engineering &amp; AST blueprint design",
            1,
        ),
    ],
    "ppt/slides/slide9.xml": [
        ("<a:t>~0.1s</a:t>", "<a:t>0</a:t>", 1),
        ("<a:t>clone setup per worktree</a:t>", "<a:t>re-clones (--shared git)</a:t>", 1),
        ("<a:t>39\u2013817</a:t>", "<a:t>71\u2013817</a:t>", 1),
        ("<a:t>1.9\u201313.8s</a:t>", "<a:t>2.8\u20137.9s</a:t>", 1),
    ],
    "ppt/slides/slide10.xml": [
        ("<a:t>39</a:t>", "<a:t>71</a:t>", 1),
        ("Runnable pipeline &amp; 8 passing unit tests", "Runnable pipeline &amp; 10 passing unit tests", 1),
        (
            "<a:t>5 mandatory deliverables included</a:t>",
            "<a:t>5 mandatory deliverables included (Harbor lint + 2x worktree + live Docker 0.0/1.0 verified)</a:t>",
            1,
        ),
    ],
}


def build_submission_pptx(src_pptx: Path, dst_pptx: Path) -> None:
    if not src_pptx.is_file():
        raise FileNotFoundError(f"Base PPTX template not found: {src_pptx}")

    tmp_pptx = dst_pptx.with_suffix(".pptx.tmp")
    with zipfile.ZipFile(src_pptx, "r") as zin, zipfile.ZipFile(tmp_pptx, "w") as zout:
        for item in zin.infolist():
            raw = zin.read(item.filename)
            if item.filename in SLIDE_REPLACEMENTS:
                text = raw.decode("utf-8")
                for old, new, expected_count in SLIDE_REPLACEMENTS[item.filename]:
                    count = text.count(old)
                    if count != expected_count:
                        raise ValueError(
                            f"Expected {expected_count} occurrence(s) of {old!r} in {item.filename}, found {count}"
                        )
                    text = text.replace(old, new)
                raw = text.encode("utf-8")
            elif item.filename == "ppt/slides/slide11.xml":
                text = raw.decode("utf-8")
                sp_blocks = re.findall(r"<p:sp>.*?</p:sp>", text, flags=re.DOTALL)
                if len(sp_blocks) != 1 or "Team DeepThink" not in sp_blocks[0]:
                    raise ValueError(
                        f"Expected 1 footer text shape containing 'Team DeepThink' on slide11.xml, found {len(sp_blocks)}"
                    )
                text = text.replace(sp_blocks[0], "", 1)
                raw = text.encode("utf-8")
            zout.writestr(item, raw, compress_type=item.compress_type)

    try:
        shutil.move(str(tmp_pptx), str(dst_pptx))
    except PermissionError:
        tmp_pptx.unlink(missing_ok=True)
        raise


def export_pdf_via_powerpoint(pptx_path: Path, pdf_path: Path) -> None:
    ps_script = (
        "$ErrorActionPreference = 'Stop'; "
        "$hadPpt = @(Get-Process POWERPNT -ErrorAction SilentlyContinue).Count -gt 0; "
        f"$src = '{str(pptx_path.resolve()).replace(chr(39), chr(39)*2)}'; "
        f"$dst = '{str(pdf_path.resolve()).replace(chr(39), chr(39)*2)}'; "
        "$ppt = New-Object -ComObject PowerPoint.Application; "
        "$pres = $null; "
        "try { "
        "  $pres = $ppt.Presentations.Open($src, $true, $false, $false); "
        "  $pres.SaveAs($dst, 32); "
        "} finally { "
        "  if ($null -ne $pres) { $pres.Close(); } "
        "  if (-not $hadPpt) { $ppt.Quit(); } "
        "  [System.Runtime.Interopservices.Marshal]::ReleaseComObject($ppt) | Out-Null; "
        "}"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        check=True,
    )
    size_bytes = pdf_path.stat().st_size
    if size_bytes > 5 * 1024 * 1024:
        raise RuntimeError(f"Exported PDF exceeds 5 MB limit: {size_bytes} bytes")


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    src_pptx = root / "DeepThink_Innodata_Hackathon.pptx"
    dst_pptx = root / "DeepThink_Submission_Deck.pptx"
    dst_pdf = root / "DeepThink_Submission_Deck.pdf"

    try:
        build_submission_pptx(src_pptx, dst_pptx)
    except PermissionError:
        dst_pptx = root / "DeepThink_Submission_Deck_Final.pptx"
        dst_pdf = root / "DeepThink_Submission_Deck_Final.pdf"
        build_submission_pptx(src_pptx, dst_pptx)

    export_pdf_via_powerpoint(dst_pptx, dst_pdf)
    print(f"Created {dst_pptx} ({dst_pptx.stat().st_size / 1024:.1f} KB)")
    print(f"Exported {dst_pdf} ({dst_pdf.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
