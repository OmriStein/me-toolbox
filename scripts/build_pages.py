"""Build the GitHub Pages site into docs/. Run again after changing me_toolbox.

python scripts/build_pages.py
"""
import json
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC, DOCS = ROOT / 'me_toolbox', ROOT / 'docs'
PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js'

shutil.rmtree(DOCS / 'me_toolbox', ignore_errors=True)
files = []
for path in SRC.rglob('*'):
    rel = path.relative_to(SRC).as_posix()
    if path.suffix in ('.py', '.csv') and '__pycache__' not in path.parts and not path.name.startswith('test_'):
        out = DOCS / 'me_toolbox' / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, out)
        files.append(rel)
(DOCS / 'me_toolbox' / 'files.json').write_text(json.dumps(sorted(files)))

# the page is the same as the local one, plus the Pyodide loader and backend
html = (SRC / 'web' / 'index.html').read_text(encoding='utf-8')
marker = '<script>\n"use strict";'
assert html.count(marker) == 1, 'index.html changed: update the marker in build_pages.py'
html = html.replace(marker, f'<script src="{PYODIDE}"></script>\n'
                            '<script src="pyodide-backend.js"></script>\n' + marker)
(DOCS / 'index.html').write_text(html, encoding='utf-8')
shutil.copy(SRC / 'web' / 'pyodide-backend.js', DOCS / 'pyodide-backend.js')
# GitHub Pages' Jekyll would drop the __init__.py files the page loads
(DOCS / '.nojekyll').write_text('')
print(f'docs/ built: {len(files)} library files')
