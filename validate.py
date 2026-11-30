"""Check of the simulation's distance math against TCEQ's map server (same source data, so it
tests the counting, not the accuracy of the records).

Picks spots in every city (the busiest hexagon plus random ones), asks TCEQ's own ArcGIS
server to count records within the search distance (server-side geodesic buffer), and compares
with the count this project computes from its cached copy. Run after main.py:

    python validate.py
"""
import json
import random

from sitrisk import config
from sitrisk.fetch import arcgis
from sitrisk.geo import Projection

CHECKS = [("LPST", "Public/LPST/MapServer/0", 0.5),
          ("VCP", "Public/VCP/MapServer/0", 0.5),
          ("DRYCLEANER", "Public/DryCleaner/MapServer/0", 0.25)]


def load_city(cid):
    text = (config.DOCS / "data" / f"{cid}.js").read_text(encoding="utf-8")
    line = text.splitlines()[1]
    return json.loads(line.split(" = ", 1)[1].rstrip(";"))


def main():
    order = list(config.DATABASES)
    summary = json.loads((config.PROCESSED / "summary.json").read_text(encoding="utf-8"))
    rng = random.Random(7)
    rows, worst = [], 0
    for c in summary["cities"]:
        data = load_city(c["id"])
        spots = [tuple(c["peak_hex"][:2])] + [tuple(s[:2]) for s in rng.sample(data["sample"], 2)]
        for lat, lon in spots:
            p = Projection(lat, lon)
            for db, layer, mi in CHECKS:
                server = int(arcgis(f"{config.TCEQ}/{layer}/query", {
                    "geometry": f"{lon},{lat}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                    "spatialRel": "esriSpatialRelIntersects", "distance": mi, "units": "esriSRUnit_StatuteMile",
                    "returnCountOnly": "true", "f": "json"})["count"])
                ours = sum(1 for r in data["records"] if order[r[2]] == db
                           and sum(v * v for v in p.fwd(r[0], r[1])) ** 0.5 <= mi)
                worst = max(worst, abs(server - ours))
                rows.append((c["name"], f"{lat:.4f},{lon:.4f}", db, mi, server, ours))
                print(f"{c['name']:<12} {lat:.4f},{lon:.4f}  {db:<10} {mi:<4} TCEQ server {server:>3}   this project {ours:>3}"
                      + ("" if server == ours else "   <-- differs"), flush=True)
    same = sum(1 for r in rows if r[4] == r[5])
    print(f"\n{same} of {len(rows)} checks identical; largest difference: {worst} record(s).")
    (config.PROCESSED / "validation.json").write_text(json.dumps(
        {"checks": rows, "identical": same, "total": len(rows), "max_abs_diff": worst}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
