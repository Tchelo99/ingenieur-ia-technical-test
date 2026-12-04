"""Render a markdown file to PDF (pure Python: markdown + xhtml2pdf).

Usage: python scripts/build_pdf.py <input.md> <output.pdf>
"""

import sys
from pathlib import Path

import markdown
from xhtml2pdf import pisa

CSS = """
@page { size: A4; margin: 1cm 1.2cm; }
body { font-family: Helvetica; font-size: 8.4pt; line-height: 1.22; }
h1 { font-size: 13pt; margin: 0 0 3pt 0; }
h2 { font-size: 10pt; margin: 6pt 0 2pt 0; color: #1f3a5f; }
p { margin: 0 0 3pt 0; }
ul, ol { margin: 0 0 3pt 0; }
li { margin: 0; }
table { width: 100%; margin: 2pt 0 3pt 0; }
td, th { border: 0.5pt solid #999; padding: 1.5pt 3pt; font-size: 8pt; vertical-align: top; }
th { background-color: #e8eef5; }
"""


def main(src: str, dst: str) -> None:
    body = markdown.markdown(Path(src).read_text(encoding="utf-8"), extensions=["tables"])
    html = (
        f"<html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>"
    )
    with open(dst, "wb") as out:
        status = pisa.CreatePDF(html, dest=out, encoding="utf-8")
    if status.err:
        sys.exit(f"PDF generation failed: {status.err} error(s)")
    print(f"Written: {dst}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
