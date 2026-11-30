"""Texas Site Risk Monte Carlo — run everything.

    python main.py              # uses cached data if present, simulates, builds docs/index.html
    python main.py --refresh    # downloads fresh agency data first
    python main.py --open       # also opens the page in your browser
    python main.py --points 5000  # quicker run with fewer random sites per city

In PyCharm: open this folder as a project and run main.py (a run configuration is included).
Only the Python standard library is used (Python 3.9+).
"""
import argparse
import json
import sys
import time
import webbrowser

from sitrisk import build, config, fetch, simulate


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="download fresh data instead of using the cache")
    ap.add_argument("--points", type=int, default=config.N_POINTS, help="random sites per city")
    ap.add_argument("--seed", type=int, default=config.SEED, help="random seed")
    ap.add_argument("--open", action="store_true", help="open the page when done")
    args = ap.parse_args(argv)
    config.N_POINTS, config.SEED = args.points, args.seed

    t0 = time.time()
    print("1/3  Loading public data")
    cities, records, sources = fetch.load_all(refresh=args.refresh)
    print(f"     {len(records):,} agency records statewide, {len(cities)} cities")

    print("2/3  Running the Monte Carlo simulation")
    results = simulate.run_all(cities, records)
    results["sources"] = sources
    results["databases"] = {k: {"label": v[0], "short": v[1], "color": v[2], "astm_mi": v[3], "source": v[4]}
                            for k, v in config.DATABASES.items()}
    results["db_order"] = list(config.DATABASES)
    vfile = config.PROCESSED / "validation.json"
    if vfile.exists():
        v = json.loads(vfile.read_text(encoding="utf-8"))
        results["validation"] = {"identical": v["identical"], "total": v["total"], "max_abs_diff": v["max_abs_diff"],
                                 "nonzero": sum(1 for r in v["checks"] if r[4] or r[5])}
    results["settings"] = {"points_per_city": config.N_POINTS, "seed": config.SEED, "hex_mi": config.HEX_MI}
    config.PROCESSED.mkdir(parents=True, exist_ok=True)
    summary = {k: v for k, v in results.items() if k != "cities"}
    summary["cities"] = [{k: v for k, v in c.items() if k not in ("hexes", "sample", "records", "boundary")}
                         for c in results["cities"]]
    (config.PROCESSED / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("3/3  Building the web page")
    page = build.build(results)
    print(f"\nDone in {time.time() - t0:.0f} s.")
    print(f"  Page:    {page}")
    print(f"  Summary: {config.PROCESSED / 'summary.json'}")
    print(f"  Across {len(results['cities'])} cities, {results['pooled_p_any']:.1%} of the area sits within "
          f"search distance of at least one listed site.")
    if args.open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    sys.exit(main())
