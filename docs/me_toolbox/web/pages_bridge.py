"""Browser entry point (GitHub Pages build): the calculators as JSON strings, run by Pyodide."""
import contextlib
import io
import json

from me_toolbox.web.calculators import run, spec_list
from me_toolbox.web.server import fmt


def specs_json():
    return json.dumps(spec_list())


def run_calc(calc_id, values_json):
    notes = io.StringIO()
    try:
        with contextlib.redirect_stdout(notes):  # library prints warnings and notes
            results = run(calc_id, json.loads(values_json))
    except Exception as err:  # same error text as the local server
        return json.dumps({'ok': False, 'error': f'{type(err).__name__}: {err}'})
    return json.dumps({'ok': True, 'results': [[label, fmt(value)] for label, value in results],
                       'notes': list(dict.fromkeys(line for line in notes.getvalue().splitlines() if line))})
