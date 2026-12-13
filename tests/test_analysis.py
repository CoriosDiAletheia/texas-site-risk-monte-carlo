"""Offline tests: no downloads, only the standard library.   python -m unittest discover tests"""
import datetime
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sitrisk import lifetimes, sensitivity
from sitrisk.geo import PointIndex, Polygon, Projection, wilson

D = datetime.date


class Geo(unittest.TestCase):
    def test_projection_round_trip_and_scale(self):
        p = Projection(30.0, -97.0)
        lat, lon = p.inv(*p.fwd(30.1, -97.2))
        self.assertAlmostEqual(lat, 30.1, 9)
        self.assertAlmostEqual(lon, -97.2, 9)
        self.assertAlmostEqual(p.fwd(31.0, -97.0)[1], 69.09, 1)  # one degree of latitude, in miles

    def test_polygon_with_hole(self):
        outer = [(0, 0), (4, 0), (4, 4), (0, 4), (0, 0)]
        hole = [(1, 1), (1, 2), (2, 2), (2, 1), (1, 1)]
        p = Polygon([outer, hole])
        self.assertTrue(p.contains(3, 3))
        self.assertFalse(p.contains(1.5, 1.5))
        self.assertFalse(p.contains(5, 1))
        self.assertAlmostEqual(p.area(), 15)

    def test_index_matches_brute_force(self):
        rng = random.Random(1)
        pts = [(rng.uniform(-3, 3), rng.uniform(-3, 3)) for _ in range(400)]
        idx = PointIndex(pts)
        for r in (0.25, 0.5, 1.0):
            x, y = rng.uniform(-2, 2), rng.uniform(-2, 2)
            brute = {i for i, (a, b) in enumerate(pts) if math.hypot(a - x, b - y) <= r}
            self.assertEqual({i for i, _ in idx.near(x, y, r)}, brute)

    def test_wilson_known_value(self):
        p, lo, hi = wilson(50, 100)
        self.assertAlmostEqual(lo, 0.4038, 3)
        self.assertAlmostEqual(hi, 0.5962, 3)


class Lifetimes(unittest.TestCase):
    def test_kaplan_meier_textbook(self):
        # closed at 1 and 3, still open at 2 and 4: S = 3/4 after 1, then 3/4 * 1/2 after 3
        km = lifetimes.kaplan_meier([(1, True), (2, False), (3, True), (4, False)])
        self.assertEqual(km, [(0.0, 1.0), (1, 0.75), (3, 0.375)])
        self.assertEqual(lifetimes.time_to(km, 0.5), 3)
        self.assertEqual(lifetimes.share_open(km, 2.9), 0.75)
        self.assertIsNone(lifetimes.time_to(km, 0.1))

    def test_bad_rows_are_dropped_and_counted(self):
        rows = {"a": {"reported": "2000-01-01", "closed": "2001-01-01"},
                "b": {"reported": "", "closed": "2001-01-01"},
                "c": {"reported": "2002-01-01", "closed": "2001-01-01"},
                "d": {"reported": "2031-01-01", "closed": ""},
                "e": {"reported": "2010-01-01", "closed": ""}}
        cases, dropped = lifetimes.clean(rows, D(2026, 1, 1))
        self.assertEqual(len(cases), 2)
        self.assertEqual(dropped, {"no_report_date": 1, "closed_before_reported": 1, "date_after_download": 1})


class Sensitivity(unittest.TestCase):
    def test_single_tank_share_is_disk_area(self):
        rng = random.Random(3)
        pts = [(rng.uniform(-2, 2), rng.uniform(-2, 2)) for _ in range(40000)]
        out = sensitivity.radius_sensitivity([(0, 0)], pts)
        for r in sensitivity.RADII:
            self.assertAlmostEqual(out[str(r)]["share"][0], math.pi * r * r / 16, delta=0.01)

    def test_shift_moves_every_tank_by_the_same_distance(self):
        a = [(0, 0), (1, 5)]
        for (x, y), (u, v) in zip(a, sensitivity.shift(a, 0.1, random.Random(2))):
            self.assertAlmostEqual(math.hypot(u - x, v - y), 0.1)


if __name__ == "__main__":
    unittest.main()
