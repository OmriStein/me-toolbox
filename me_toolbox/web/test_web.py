import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import TestCase

from me_toolbox.web.calculators import CALCULATORS, run
from me_toolbox.web.server import Handler


class TestCalculators(TestCase):
    def test_every_calculator_runs_with_defaults(self):
        for calc_id in CALCULATORS:
            with self.subTest(calculator=calc_id):
                self.assertTrue(run(calc_id, {}))

    def test_guide_names_real_fields(self):
        from me_toolbox.web.calculators import GUIDE
        for calc_id, guide in GUIDE.items():
            names = {f['name'] for f in CALCULATORS[calc_id]['inputs']}
            self.assertLessEqual({lever[0] for lever in guide.get('levers', [])}, names, calc_id)
            if 'next' in guide:
                target, carry, _ = guide['next']
                self.assertLessEqual(set(carry), {f['name'] for f in CALCULATORS[target]['inputs']}, calc_id)

    def test_input_is_converted_from_text(self):
        # the page sends numbers and JSON as text
        result = dict(run('transmission', {'power': '5000'}))
        self.assertIn('Centre distance', result)


class TestApi(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_page_and_spec_list(self):
        page = urllib.request.urlopen(self.base + '/').read().decode()
        self.assertIn('me_toolbox', page)
        specs = json.load(urllib.request.urlopen(self.base + '/api/calculators'))
        self.assertEqual({s['id'] for s in specs}, set(CALCULATORS))

    def test_calculate_round_trip(self):
        req = urllib.request.Request(self.base + '/api/calculators/compression_spring',
                                     data=b'{}', headers={'Content-Type': 'application/json'})
        data = json.load(urllib.request.urlopen(req))
        labels = [label for label, _ in data['results']]
        self.assertIn('Spring index C', labels)

    def test_bad_input_returns_400_with_message(self):
        body = json.dumps({'wire_diameter': '0', 'spring_diameter': '0'}).encode()
        req = urllib.request.Request(self.base + '/api/calculators/compression_spring', data=body,
                                     headers={'Content-Type': 'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req)
        self.assertEqual(ctx.exception.code, 400)


class TestPagesBridge(TestCase):
    def test_run_calc_returns_json_results(self):
        from me_toolbox.web.pages_bridge import run_calc
        data = json.loads(run_calc('compression_spring', '{}'))
        self.assertTrue(data['ok'])
        self.assertIn('Spring index C', [label for label, _ in data['results']])

    def test_run_calc_reports_errors(self):
        from me_toolbox.web.pages_bridge import run_calc
        data = json.loads(run_calc('bolt', '{"diameter": "3"}'))  # M3 is outside the 8.8 table
        self.assertFalse(data['ok'])
        self.assertIn('Diameter', data['error'])


class TestFormat(TestCase):
    def test_library_value_types(self):
        import mpmath
        import numpy as np
        import sympy
        from me_toolbox.web.server import fmt
        for value, text in [(sympy.true, 'yes'), (np.bool_(False), 'no'), (mpmath.mpf('19819.8442'), '1.982e+04'),
                            (sympy.sqrt(2), '1.414'), (20, '20'), (None, 'None'), ((1.23456, 'a'), '1.235, a'),
                            ({'n': 0.5}, 'n: 0.5')]:
            self.assertEqual(fmt(value), text)
