#!/usr/bin/env python3
"""HTML -> PDF A4 par Chromium (Playwright), pied « page/total » sur chaque page.

Usage : html2pdf.py <entrée.html> <sortie.pdf>
"""
import io
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

# Le gabarit du pied n'hérite d'aucun style : sans font-size explicite, Chromium l'écrit si petit qu'il est invisible.
FOOTER = (
    '<div style="width:100%; text-align:center; font-size:8px; color:#666; '
    "font-family:-apple-system, 'Helvetica Neue', Arial, sans-serif; font-variant-ligatures:none;\">"
    'Vendredi Party · Guide for App Review · <span class="pageNumber"></span>/<span class="totalPages"></span></div>'
)


def page_count(pdf):
    try:
        from pypdf import PdfReader
    except ImportError:
        return len(re.findall(rb"/Type\s*/Page\b", pdf))  # « /Pages » exclu par \b
    return len(PdfReader(io.BytesIO(pdf)).pages)


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage : html2pdf.py <entrée.html> <sortie.pdf>")
    src, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
    if not src.is_file():
        sys.exit(f"html2pdf : fichier introuvable : {src}")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(src.as_uri())
        pdf = page.pdf(
            path=str(out),
            format="A4",
            print_background=True,
            margin={"top": "16mm", "bottom": "18mm", "left": "14mm", "right": "14mm"},
            display_header_footer=True,
            header_template="<span></span>",
            footer_template=FOOTER,
        )
        browser.close()
    print(f"html2pdf : {out} écrit, {page_count(pdf)} pages")


if __name__ == "__main__":
    main()
