"""Build the GitHub Pages site into docs/. Run again after changing me_toolbox.

python scripts/build_pages.py
"""
import json
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC, DOCS = ROOT / 'me_toolbox', ROOT / 'docs'
PYODIDE = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js'

import sys
sys.path.insert(0, str(ROOT))
from me_toolbox.web.calculators import spec_list  # noqa: E402

# One file with the whole library (one request instead of one per file) and the form specs,
# so the page can draw its forms before Python has started.
shutil.rmtree(DOCS / 'me_toolbox', ignore_errors=True)
bundle = {}
for path in sorted(SRC.rglob('*')):
    if path.suffix in ('.py', '.csv') and '__pycache__' not in path.parts and not path.name.startswith('test_'):
        bundle[path.relative_to(SRC).as_posix()] = path.read_text(encoding='utf-8')
(DOCS / 'me_toolbox.json').write_text(json.dumps(bundle), encoding='utf-8')
(DOCS / 'specs.json').write_text(json.dumps(spec_list()), encoding='utf-8')
files = list(bundle)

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
