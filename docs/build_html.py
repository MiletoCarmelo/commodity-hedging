"""Export the executed notebooks to docs/html, served by GitHub Pages.

Run from the repo root: python docs/build_html.py
"""
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "html"
# phones: wrap long code lines instead of a horizontal scroll that a touch screen cannot reach
MOBILE = ('<meta name="viewport" content="width=device-width, initial-scale=1">'
          "<style>.jp-InputArea pre, .highlight pre, .jp-OutputArea pre "
          "{white-space: pre-wrap !important; word-break: break-word;}</style>")


def _title(nb, fallback):
    for cell in nb.cells:
        if cell.cell_type == "markdown":
            for line in cell.source.splitlines():
                if line.startswith("# "):
                    return line[2:].strip()
    return fallback


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    exporter = HTMLExporter()
    sections = []
    for folder in sorted(p for p in (ROOT / "notebooks").iterdir() if p.is_dir() and p.name[0].isdigit()):
        links = []
        for path in sorted(folder.glob("*.ipynb")):
            nb = nbformat.read(path, as_version=4)
            if not any(c.cell_type == "code" for c in nb.cells):  # skeleton, still to build
                links.append(f'<li style="color:#999">{path.stem.split('_')[0]} · {_title(nb, path.stem)} (to build)</li>')
                continue
            body, _ = exporter.from_notebook_node(nb)
            body = body.replace("</head>", MOBILE + "</head>", 1)
            (OUT / f"{path.stem}.html").write_text(body, encoding="utf-8")
            links.append(f'<li><a href="{path.stem}.html">{path.stem.split('_')[0]} · {_title(nb, path.stem)}</a></li>')
        name = folder.name.split("_", 1)[1].replace("_", " ").capitalize()
        sections.append(f"<h2>{name}</h2><ul>{''.join(links)}</ul>")
    (OUT / "index.html").write_text(
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Notebooks</title><style>body{font-family:-apple-system,sans-serif;margin:24px;line-height:1.6}"
        "a{text-decoration:none}li{margin:10px 0}h2{margin-top:28px}</style></head><body><h1>Notebooks</h1>"
        + "".join(sections) + "</body></html>",
        encoding="utf-8",
    )
    print(f"{len(list(OUT.glob('[0-9]*.html')))} notebooks -> {OUT}")


if __name__ == "__main__":
    main()
