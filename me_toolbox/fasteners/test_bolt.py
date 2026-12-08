from unittest import TestCase
from math import pi, sqrt
from numpy.testing import assert_allclose

from me_toolbox.fasteners import Bolt


class TestBolt(TestCase):

    def setUp(self):
        diameter = 10
        pitch = 1.5
        length = 20
        thread_length = 15
        grade = '12.9'
        E = 207e3

        Sy, Sut, Sp = Bolt.get_strength_prop(diameter, grade)
        self.bolt = Bolt(diameter, pitch, length, thread_length, Sy, Sut, Sp, E)

    def test_height(self):
        self.assertAlmostEqual(self.bolt.height, self.bolt.pitch * sqrt(3) / 2)

    def test_mean_diam(self):
        # dm - mean diameter, average of the nominal and minor diameters
        self.assertAlmostEqual(self.bolt.mean_diameter,
                               0.5 * (self.bolt.diameter + self.bolt.minor_diameter))

    def test_root_diam(self):
        # dr - minor diameter, Table 8-1 of Shigley
        self.assertAlmostEqual(self.bolt.minor_diameter,
                               self.bolt.diameter - 1.226869 * self.bolt.pitch)

    def test_pitch_diam(self):
        # dp - pitch diameter, Table 8-1 of Shigley
        self.assertAlmostEqual(self.bolt.pitch_diameter,
                               self.bolt.diameter - 0.649519 * self.bolt.pitch)

    def test_head_diam(self):
        self.assertAlmostEqual(self.bolt.head_diameter, 1.5 * self.bolt.diameter)

    def test_unthreaded_length(self):
        self.assertAlmostEqual(self.bolt.shank_length,
                               self.bolt.length - self.bolt.thread_length)

    def test_nominal_area(self):
        self.assertAlmostEqual(self.bolt.nominal_area,
                               0.25 * pi * self.bolt.diameter ** 2)

    def test_thread_length(self):
        # thread_length is a direct constructor input, not derived
        self.assertAlmostEqual(self.bolt.thread_length, 15)

    def test_stress_area(self):
        self.assertAlmostEqual(self.bolt.stress_area, 57.9895969018452)

    def test_minor_area(self):
        self.assertAlmostEqual(self.bolt.minor_area, 52.29231784971083)

    def test_stainless_strength_prop(self):
        # ISO 3506-1: Sy = Rp0.2, Sp = 0.85 * Rp0.2 (our choice), classes 70/80 only up to M24
        assert_allclose(Bolt.get_strength_prop(12, 'A4-70'), [450, 700, 382.5])
        assert_allclose(Bolt.get_strength_prop(36, 'A2-50'), [210, 500, 178.5])
        with self.assertRaises(Exception):
            Bolt.get_strength_prop(30, 'A2-80')
