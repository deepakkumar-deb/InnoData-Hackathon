"""Build the ≤ 5 MB Hack2skill submission PDF deck from deck/solution_deck.html via Chrome."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def _find_browser() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if Path(path).is_file():
            return path
    for name in ("google-chrome", "chromium", "msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    raise FileNotFoundError("Neither Chrome nor Edge was found to print HTML slides to PDF.")


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    html_path = root / "deck" / "solution_deck.html"
    pdf_path = root / "Innodata_Coding_Task_Factory_Deck.pdf"

    browser = _find_browser()
    uri = html_path.resolve().as_uri()
    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            uri,
        ],
        check=True,
    )
    size_kb = pdf_path.stat().st_size / 1024
    print(f"Built {pdf_path} ({size_kb:.1f} KB)")
    if pdf_path.stat().st_size > 5 * 1024 * 1024:
        raise RuntimeError("Generated PDF exceeds Hack2skill 5 MB limit!")


if __name__ == "__main__":
    main()
