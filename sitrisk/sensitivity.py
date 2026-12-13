"""Two questions about the leaking-tank (LPST) result of the main simulation.

radius_sensitivity  How much does the answer depend on the search distance (1/4, 1/2, 1 mile)?
position_error      If every record were mapped a fixed distance away from its true spot, in a random
                    direction, how many random sites would change their answer?

Both reuse the random points of the main run (same seeds), so the 1/2-mile share matches it exactly.
"""
import math
import random

from . import config
from .geo import PointIndex, Polygon, Projection, wilson

RADII = (0.25, 0.5, 1.0)
SHIFTS_FT = (50, 100, 250, 500)
REPLICATES = 5
FT = 1 / 5280
BASE_RADIUS = 0.5


def city_setup(city, geom, records, i, n):
    """Same projection, polygon and random points as simulate.run_city."""
    rings = geom["rings"]
    lats = [p[1] for r in rings for p in r]
    lons = [p[0] for r in rings for p in r]
    proj = Projection((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    poly = Polygon([[proj.fwd(lat, lon) for lon, lat in r] for r in rings])
    pad = 1.2
    tanks = []
    for r in records:
        if r["db"] != "LPST":
            continue
        x, y = proj.fwd(r["lat"], r["lon"])
        if poly.xmin - pad <= x <= poly.xmax + pad and poly.ymin - pad <= y <= poly.ymax + pad:
            tanks.append((x, y))
    rng, pts = random.Random(config.SEED + i), []
    while len(pts) < n:
        x, y = rng.uniform(poly.xmin, poly.xmax), rng.uniform(poly.ymin, poly.ymax)
        if poly.contains(x, y):
            pts.append((x, y))
    return tanks, pts


def counts_within(tanks, pts, r):
    idx = PointIndex(tanks)
    return [sum(1 for _ in idx.near(x, y, r)) for x, y in pts]


def radius_sensitivity(tanks, pts):
    out = {}
    for r in RADII:
        c = counts_within(tanks, pts, r)
        out[str(r)] = {"share": [round(v, 5) for v in wilson(sum(1 for v in c if v), len(c))],
                       "mean_count": round(sum(c) / len(c), 3)}
    return out


def shift(tanks, miles, rng):
    out = []
    for x, y in tanks:
        a = rng.uniform(0, 2 * math.pi)
        out.append((x + miles * math.cos(a), y + miles * math.sin(a)))
    return out


def position_error(tanks, pts, seed):
    base = counts_within(tanks, pts, BASE_RADIUS)
    hit0 = sum(1 for c in base if c) / len(pts)
    out = {}
    for ft in SHIFTS_FT:
        flips, changed, shares = [], [], []
        for k in range(REPLICATES):
            moved = counts_within(shift(tanks, ft * FT, random.Random(seed * 1000 + ft * 10 + k)), pts, BASE_RADIUS)
            flips.append(sum(1 for a, b in zip(base, moved) if bool(a) != bool(b)) / len(pts))
            changed.append(sum(1 for a, b in zip(base, moved) if a != b) / len(pts))
            shares.append(sum(1 for b in moved if b) / len(pts))
        out[str(ft)] = {"flip_share": round(sum(flips) / REPLICATES, 5),
                        "flip_range": [round(min(flips), 5), round(max(flips), 5)],
                        "count_changed_share": round(sum(changed) / REPLICATES, 5),
                        "hit_share": round(sum(shares) / REPLICATES, 5)}
    return {"hit_share_unmoved": round(hit0, 5), "by_shift_ft": out}


def run(cities, records, n, progress=print):
    out = {"points_per_city": n, "replicates": REPLICATES, "base_radius_mi": BASE_RADIUS, "cities": []}
    for i, c in enumerate(config.CITIES):
        progress(f"  {c['name']} ...")
        tanks, pts = city_setup(c, cities[c["name"]], records, i, n)
        out["cities"].append({"id": c["id"], "name": c["name"], "radius": radius_sensitivity(tanks, pts),
                              "position_error": position_error(tanks, pts, config.SEED + i)})
    return out
