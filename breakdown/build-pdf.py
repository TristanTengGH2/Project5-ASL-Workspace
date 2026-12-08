"""Render breakdown.md to breakdown.html and print it to breakdown.pdf with headless Chrome."""
import pathlib, subprocess, markdown
here = pathlib.Path(__file__).parent
body = markdown.markdown((here / "breakdown.md").read_text(), extensions=["tables", "sane_lists", "md_in_html", "nl2br"])
css = """
@page { size: Letter; margin: 0.7in 0.75in; }
body { font: 10.5pt/1.42 system-ui, -apple-system, 'Segoe UI', sans-serif; color: #12202e; max-width: 7in; margin: 0 auto; }
h1 { font-size: 26pt; margin: 0.2em 0 0.1em; color: #162d44; }
h2 { font-size: 15pt; color: #162d44; border-bottom: 2px solid #ea7765; padding-bottom: 2px; margin-top: 1.4em; break-after: avoid; }
img { max-width: 100%; height: auto; break-inside: avoid; }
p > img[alt^="Diagram"], p > img[alt^="The How"], p > img[alt^="The Handshape home"] { display: block; margin: 0.6em auto; max-height: 3in; width: auto; }
table { border-collapse: collapse; width: 100%; font-size: 10pt; break-inside: avoid; }
th, td { border: 1px solid #b8c4d0; padding: 4px 8px; text-align: left; vertical-align: top; }
th { background: #e8eff6; }
em { color: #3b5168; }
a { color: #1a5c9a; }
li { margin-bottom: 0.25em; }
"""
html = f"<!doctype html><html lang='en'><head><meta charset='utf-8'><title>Handshape: Project Breakdown</title><style>{css}</style></head><body>{body}</body></html>"
(here / "breakdown.html").write_text(html)
subprocess.run(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                f"--print-to-pdf={here / 'breakdown.pdf'}", f"file://{here / 'breakdown.html'}"], check=True, capture_output=True)
