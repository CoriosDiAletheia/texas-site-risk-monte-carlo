"""Monte Carlo simulation.

For each city we drop N random points uniformly inside the city limits. Each point is a
hypothetical property. For every point we count the agency records that fall inside the
search distance set for each database in config.py, in the style of a Phase I ESA database search, and record the distance to the nearest record.

Because the points are independent and uniform, the share of points with >= 1 record is an
unbiased estimate of the share of the city's AREA that sits within search distance of a
listed site. Its uncertainty is reported with a 95 % Wilson interval.
"""
import math
import random

from . import config
from .geo import PointIndex, Polygon, Projection, hex_centers, wilson

DBS = list(config.DATABASES)
CDF_STEPS = [round(i * 0.02, 2) for i in range(51)]  # 0.00 .. 1.00 mi
COUNT_BINS = [(0, 0, "0"), (1, 1, "1"), (2, 2, "2"), (3, 4, "3–4"), (5, 9, "5–9"), (10, 19, "10–19"), (20, 10**9, "20+")]


def _listings(x, y, idx, rec_db, rec_open):
    """Per-database counts inside search distance + nearest distance per database (<= 1 mi)."""
    counts = dict.fromkeys(DBS, 0)
    nearest = dict.fromkeys(DBS, math.inf)
    open_lpst = 0
    for i, d in idx.near(x, y, config.MAX_DIST_MI):
        db = rec_db[i]
        if d < nearest[db]:
            nearest[db] = d
        if d <= config.DATABASES[db][3]:
            counts[db] += 1
            if db == "LPST" and rec_open[i]:
                open_lpst += 1
    return counts, nearest, open_lpst


def run_city(city, geom, records, seed):
    rings = geom["rings"]
    lats = [p[1] for r in rings for p in r]
    lons = [p[0] for r in rings for p in r]
    proj = Projection((min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2)
    poly = Polygon([[proj.fwd(lat, lon) for lon, lat in r] for r in rings])

    # records that can matter: inside the bounding box grown by 1 mile
    pad = config.MAX_DIST_MI + 0.05
    recs = []
    for r in records:
        x, y = proj.fwd(r["lat"], r["lon"])
        if poly.xmin - pad <= x <= poly.xmax + pad and poly.ymin - pad <= y <= poly.ymax + pad:
            recs.append((r, x, y))
    idx = PointIndex([(x, y) for _, x, y in recs])
    rec_db = [r["db"] for r, _, _ in recs]
    rec_open = [bool(r.get("open")) for r, _, _ in recs]

    # ---- Monte Carlo
    rng = random.Random(seed)
    n = config.N_POINTS
    hits_any = 0
    hits_db = dict.fromkeys(DBS, 0)
    hits_open_lpst = 0
    total_listings = 0
    count_hist = [0] * len(COUNT_BINS)
    near_any = [0] * len(CDF_STEPS)
    near_lpst = [0] * len(CDF_STEPS)
    conv_marks = sorted({int(round(10 ** (2 + 0.1 * k))) for k in range(0, 60) if 10 ** (2 + 0.1 * k) <= n} | {n})
    convergence, sample, tried = [], [], 0
    k = 0
    while k < n:
        x = rng.uniform(poly.xmin, poly.xmax)
        y = rng.uniform(poly.ymin, poly.ymax)
        tried += 1
        if not poly.contains(x, y):
            continue
        k += 1
        counts, nearest, open_lpst = _listings(x, y, idx, rec_db, rec_open)
        tot = sum(counts.values())
        total_listings += tot
        if tot:
            hits_any += 1
        for db in DBS:
            if counts[db]:
                hits_db[db] += 1
        if open_lpst:
            hits_open_lpst += 1
        for b, (lo, hi, _) in enumerate(COUNT_BINS):
            if lo <= tot <= hi:
                count_hist[b] += 1
                break
        dmin = min(nearest.values())
        for s, step in enumerate(CDF_STEPS):
            if dmin <= step:
                near_any[s] += 1
            if nearest["LPST"] <= step:
                near_lpst[s] += 1
        if k in conv_marks:
            p, lo, hi = wilson(hits_any, k)
            convergence.append([k, round(p, 5), round(lo, 5), round(hi, 5)])
        if len(sample) < config.MAP_SAMPLE:
            lat, lon = proj.inv(x, y)
            sample.append([round(lat, 5), round(lon, 5), tot])

    # ---- exposure surface on a hexagon grid
    hexes, peak = [], None
    for hx, hy in hex_centers(poly, config.HEX_MI):
        counts, _, open_lpst = _listings(hx, hy, idx, rec_db, rec_open)
        tot = sum(counts.values())
        lat, lon = proj.inv(hx, hy)
        hexes.append([round(lat, 5), round(lon, 5), tot, counts["LPST"]])
        if peak is None or tot > peak[2]:
            peak = hexes[-1]

    p_any = wilson(hits_any, n)
    area_sqmi = (geom["aland_m2"] + geom["awater_m2"]) / 2_589_988.11  # total area: points can fall on water
    in_city = [r for r, x, y in recs if poly.contains(x, y)]
    return {
        "id": city["id"], "name": city["name"],
        "area_sqmi": round(area_sqmi, 1),
        "acceptance": round(n / tried, 4),
        "n": n,
        "p_any": [round(v, 5) for v in p_any],
        "p_db": {db: [round(v, 5) for v in wilson(hits_db[db], n)] for db in DBS},
        "p_open_lpst": [round(v, 5) for v in wilson(hits_open_lpst, n)],
        "mean_listings": round(total_listings / n, 3),
        "count_hist": [[lab, round(c / n, 5)] for (_, _, lab), c in zip(COUNT_BINS, count_hist)],
        "cdf_steps": CDF_STEPS,
        "cdf_any": [round(c / n, 5) for c in near_any],
        "cdf_lpst": [round(c / n, 5) for c in near_lpst],
        "convergence": convergence,
        "records_in_city": {db: sum(1 for r in in_city if r["db"] == db) for db in DBS},
        "lpst_open_in_city": sum(1 for r in in_city if r["db"] == "LPST" and r.get("open")),
        "density_per_sqmi": round(len(in_city) / area_sqmi, 2),
        "peak_hex": peak,
        "hex_mi": config.HEX_MI,
        "hexes": hexes,
        "sample": sample,
        "boundary": [[[round(lat, 5), round(lon, 5)] for lon, lat in r] for r in rings],
        "records": [[round(r["lat"], 5), round(r["lon"], 5), DBS.index(r["db"]), r.get("name") or "",
                     r.get("addr") or "", r.get("extra") or "", 1 if r.get("open") else 0] for r, _, _ in recs],
    }


def run_all(cities_geom, records, progress=print):
    results = []
    for i, c in enumerate(config.CITIES):
        progress(f"  simulating {c['name']} ({config.N_POINTS:,} random sites) ...")
        results.append(run_city(c, cities_geom[c["name"]], records, config.SEED + i))
        r = results[-1]
        progress(f"    -> {r['p_any'][0]:.1%} of the city within search distance of >= 1 record "
                 f"(95% CI {r['p_any'][1]:.1%}-{r['p_any'][2]:.1%}), {len(r['hexes']):,} hexagons")
    w = sum(r["area_sqmi"] for r in results)
    pooled = sum(r["p_any"][0] * r["area_sqmi"] for r in results) / w
    pooled_lpst = sum(r["p_db"]["LPST"][0] * r["area_sqmi"] for r in results) / w
    return {"cities": results, "pooled_p_any": round(pooled, 5), "pooled_p_lpst": round(pooled_lpst, 5),
            "total_area_sqmi": round(w, 1), "total_points": config.N_POINTS * len(results)}
