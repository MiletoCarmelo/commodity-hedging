"""Export the executed notebooks to docs/html, served by GitHub Pages.

Run from the repo root: python docs/build_html.py
"""
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "html"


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
    links = []
    for path in sorted((ROOT / "notebooks").glob("*.ipynb")):
        nb = nbformat.read(path, as_version=4)
        body, _ = exporter.from_notebook_node(nb)
        (OUT / f"{path.stem}.html").write_text(body, encoding="utf-8")
        links.append(f'<li><a href="{path.stem}.html">{path.stem[:2]} · {_title(nb, path.stem)}</a></li>')
    (OUT / "index.html").write_text(
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Notebooks</title><style>body{font-family:-apple-system,sans-serif;margin:24px;line-height:1.6}"
        "a{text-decoration:none}li{margin:10px 0}</style></head><body><h1>Notebooks</h1><ul>"
        + "".join(links) + "</ul></body></html>",
        encoding="utf-8",
    )
    print(f"{len(links)} notebooks -> {OUT}")


if __name__ == "__main__":
    main()
