# /// script
# requires-python = ">=3.10"
# dependencies = ["nbconvert>=7.16", "nbformat>=5.10", "ipython>=8"]
# ///
"""Build a static site from a notebook into docs/ (served by GitHub Pages).

    uv run build.py                 # notebook.ipynb -> docs/
    uv run build.py other.ipynb -o site

Output:
    docs/index.html           the notebook page (plots embedded inline)
    docs/assets/jupyter.css   nbconvert's JupyterLab styles
    docs/assets/notebook.css  our styles (copied from style/notebook.css)
    docs/.nojekyll            so GitHub Pages serves the files as-is

Files the notebook writes into docs/assets/ itself (fig.savefig, variables.tex, ...)
are left alone, so the build never deletes them.

Links in the notebook that point into the output dir (e.g. `docs/assets/x`) are
rewritten relative to index.html, so they work both in Jupyter and on the site.

The notebook is not executed: run all cells and save it before building.
"""

from __future__ import annotations

import argparse
import html
import re
import shutil
from pathlib import Path

import nbformat
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parent
STYLESHEET = ROOT / "style" / "notebook.css"
# Files the notebook should have written into the output dir; warn if missing.
EXPECTED = ["assets/variables.tex", "assets/scatter.png", "assets/histograms.png"]


def notebook_title(nb, fallback: str) -> str:
    for cell in nb.cells:
        if cell.cell_type == "markdown":
            match = re.search(r"^#\s+(.+)$", cell.source, re.MULTILINE)
            if match:
                return match.group(1).strip()
    return fallback


def split_head_styles(page: str) -> tuple[str, str]:
    """Move the <style> blocks in <head> into one CSS string; return (page, css)."""
    head_end = page.index("</head>")
    head, rest = page[:head_end], page[head_end:]
    blocks = re.findall(r"<style[^>]*>(.*?)</style>", head, flags=re.DOTALL)
    head = re.sub(r"\s*<style[^>]*>.*?</style>", "", head, flags=re.DOTALL)
    links = (
        '\n<link rel="stylesheet" href="assets/jupyter.css"/>'
        '\n<link rel="stylesheet" href="assets/notebook.css"/>\n'
    )
    return head + links + rest, "\n\n".join(b.strip() for b in blocks) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("notebook", nargs="?", default="notebook.ipynb", type=Path)
    parser.add_argument("-o", "--out", default="docs", type=Path)
    args = parser.parse_args()

    nb_path: Path = args.notebook if args.notebook.is_absolute() else ROOT / args.notebook
    out: Path = args.out if args.out.is_absolute() else ROOT / args.out
    assets = out / "assets"

    # Never write into a non-empty dir we didn't create.
    if out.exists() and any(out.iterdir()) and not (out / ".nojekyll").exists():
        raise SystemExit(f"{out} exists and was not created by build.py; refusing to overwrite it")
    assets.mkdir(parents=True, exist_ok=True)

    nb = nbformat.read(nb_path, as_version=4)
    title = notebook_title(nb, nb_path.stem)

    exporter = HTMLExporter(template_name="lab")
    exporter.exclude_input_prompt = True
    exporter.exclude_output_prompt = True
    page, _ = exporter.from_notebook_node(nb, resources={"metadata": {"name": title}})

    page, jupyter_css = split_head_styles(page)
    page = re.sub(r"<title>.*?</title>", f"<title>{html.escape(title)}</title>", page, count=1, flags=re.DOTALL)
    # `docs/assets/x` is right from the notebook's dir, but index.html lives inside docs/.
    if out.is_relative_to(nb_path.parent):
        prefix = re.escape(out.relative_to(nb_path.parent).as_posix() + "/")
        page = re.sub(rf'(href|src)="(?:\./)?{prefix}', r'\1="', page)

    (out / "index.html").write_text(page, encoding="utf-8")
    (assets / "jupyter.css").write_text(jupyter_css, encoding="utf-8")
    shutil.copyfile(STYLESHEET, assets / "notebook.css")
    (out / ".nojekyll").touch()

    print(f"Built {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}/index.html from {nb_path.name}")
    for rel in EXPECTED:
        if (out / rel).is_file():
            print(f"  asset:   {rel}")
        else:
            print(f"  warning: {out.name}/{rel} not found (run the notebook first)")


if __name__ == "__main__":
    main()
