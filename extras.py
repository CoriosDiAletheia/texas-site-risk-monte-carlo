"""Follow-up analyses on the same public data. Run after main.py (or on its own: it downloads what it needs).

    python extras.py                 # all of them, writes data/processed/*.json
    python extras.py --points 5000   # quicker
"""
import argparse
import datetime
import json
import time

from sitrisk import config, fetch, lifetimes, sensitivity


def save(name, data):
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    path = config.PROCESSED / f"{name}.json"
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(f"  wrote {path.relative_to(config.ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--points", type=int, default=config.N_POINTS, help="random sites per city")
    args = ap.parse_args()
    t0 = time.time()
    cities, records, _ = fetch.load_all()

    print("1/2  Case lifetimes (statewide)")
    st = fetch.cached("lpst_status", False, fetch._lpst_status)
    life = lifetimes.run(st["data"], datetime.date.fromisoformat(st["downloaded"]))
    save("lpst_lifetimes", life)
    for name, g in life["groups"].items():
        print(f"     {name:<10} n={g['n']:>6,}  open={g['open']:>4}  median {g['median_years']} years")

    print("2/2  Search radius and position error (six cities)")
    sens = sensitivity.run(cities, records, args.points)
    save("lpst_sensitivity", sens)
    for c in sens["cities"]:
        r, e = c["radius"], c["position_error"]["by_shift_ft"]
        print(f"     {c['name']:<12}" + "  ".join(f"{k} mi {v['share'][0]:.1%}" for k, v in r.items())
              + "  | flips " + "  ".join(f"{k} ft {v['flip_share']:.2%}" for k, v in e.items()))
    print(f"Done in {time.time() - t0:.0f} s.")


if __name__ == "__main__":
    main()
