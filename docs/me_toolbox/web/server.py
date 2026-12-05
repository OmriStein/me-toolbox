"""Local web server for the calculators (standard library only, no internet needed).

Run with: python -m me_toolbox.web   then open http://127.0.0.1:8000
"""
import contextlib
import io
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from me_toolbox.web.calculators import CALCULATORS, run, spec_list

PAGE = os.path.join(os.path.dirname(__file__), 'index.html')


def fmt(value):
    """Text for one result value (numbers to 4 significant digits, lists and dicts inline)."""
    if hasattr(value, 'tolist'):  # numpy scalars and arrays
        value = value.tolist()
    if str(value) in ('True', 'False'):  # Python, numpy and sympy booleans
        return 'yes' if str(value) == 'True' else 'no'
    if not isinstance(value, (str, list, tuple, dict)):
        try:  # sympy and mpmath numbers come out of the library too
            value = float(value)
        except (TypeError, ValueError):
            pass
    if isinstance(value, float):
        return f'{value:.4g}'
    if isinstance(value, (list, tuple)):
        return ', '.join(fmt(v) for v in value)
    if isinstance(value, dict):
        return ', '.join(f'{k}: {fmt(v)}' for k, v in value.items())
    return str(value)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, content_type):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj), 'application/json; charset=utf-8')

    def do_GET(self):
        if self.path == '/favicon.ico':
            return self._send(204, b'', 'image/x-icon')
        if self.path in ('/', '/index.html'):
            with open(PAGE, 'rb') as f:
                self._send(200, f.read(), 'text/html; charset=utf-8')
        elif self.path == '/api/calculators':
            self._json(200, spec_list())
        else:
            self._json(404, {'error': 'not found'})

    def do_POST(self):
        calc_id = self.path.rsplit('/', 1)[-1]
        if not self.path.startswith('/api/calculators/') or calc_id not in CALCULATORS:
            return self._json(404, {'error': 'unknown calculator'})
        try:
            length = int(self.headers.get('Content-Length', 0))
            values = json.loads(self.rfile.read(length) or b'{}')
            notes = io.StringIO()
            with contextlib.redirect_stdout(notes):  # library prints warnings and notes
                results = run(calc_id, values)
            self._json(200, {'results': [[label, fmt(value)] for label, value in results],
                             'notes': list(dict.fromkeys(line for line in notes.getvalue().splitlines() if line))})
        except Exception as err:  # bad input, out-of-range data or a library error
            self._json(400, {'error': f'{type(err).__name__}: {err}'})

    def log_message(self, *args):  # keep the terminal quiet
        pass


def serve(port=8000, open_browser=True):
    httpd = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    url = f'http://127.0.0.1:{port}/'
    print(f'me_toolbox web app running at {url} (Ctrl+C to stop)')
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
