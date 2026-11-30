# Drop a pin in Texas

**How often does a Phase I database search find a listed environmental site?**
A Monte Carlo simulation of 120,000 random sites in Texas' six largest cities, scored with
Phase I-style search distances on public TCEQ and EPA records.

| City | Area (water included) within search distance of ≥ 1 listed site | 95 % CI | Leaking tanks alone (½ mi) |
|---|---|---|---|
| Houston | 70.1 % | 69.5–70.7 % | 66.9 % |
| Dallas | 67.7 % | 67.0–68.3 % | 62.7 % |
| San Antonio | 50.8 % | 50.1–51.5 % | 48.4 % |
| Fort Worth | 49.5 % | 48.8–50.2 % | 46.2 % |
| Austin | 42.0 % | 41.4–42.7 % | 38.8 % |
| El Paso | 37.6 % | 36.9–38.3 % | 36.9 % |

Leaking petroleum storage tanks drive most of it: they alone put 37–67 % of each city inside a
½-mile search radius.

## What it does

1. Downloads city limits (U.S. Census TIGERweb) and nine public point databases: TCEQ leaking
   petroleum tanks (with open/closed status), State Superfund, permitted IHW facilities, Voluntary
   Cleanup, Innocent Owner/Operator, Brownfields, Dry Cleaner remediation, plus EPA SEMS (Superfund
   NPL and non-NPL).
2. Drops 20,000 uniform random points inside each city (rejection sampling, fixed seed 1527).
3. For each point, counts the records inside each database's search distance
   (1 mi NPL and State Superfund, ½ mi tanks and cleanup programs, ¼ mi dry cleaners).
4. Reports the share of points with ≥ 1 listing (= share of the city's area) with a 95 % Wilson
   interval, distance-to-nearest curves, listings-per-site histograms, per-database shares, a
   convergence plot, and a ½-mile hexagon exposure grid.
5. Builds a static, interactive web page in `docs/` (Leaflet + hand-drawn SVG charts).

## Validation

`validate.py` picks 18 spots (the busiest hexagon and two random sites per city) and compares the
project's counts with counts made server-side by TCEQ's own ArcGIS service. Last run: 54 of 54 matched,
**18 of them with at least one record to count** (the other 36 were zero on both sides). Both sides use
TCEQ's records, so this tests the counting, not the accuracy of the data.

## Run it

Python 3.9+ and nothing else: only the standard library.

```
python main.py            # uses cached data if present, simulates, builds docs/index.html
python main.py --refresh  # downloads fresh agency data first (~1 minute)
python main.py --open     # opens the page when done
python validate.py        # checks the counts against TCEQ's server
```

The page works opened straight from disk, or served: `python -m http.server -d docs`.

## Limits

Distances are modeled on ASTM E1527-21 practice but were not checked line by line against the standard,
and some Texas lists (IOP, dry cleaners, IHW permits) may not be named in it. IHW counts every facility in
TCEQ's permit layer, including a few revoked or expired permits.

This is not a site assessment and says nothing about any specific property. Random points include
parks, lakes and highways, not only parcels. Only nine public databases are used; a full Phase I
search covers more (RCRA generators, registered tanks, spills and others), so the shares would only
grow with more lists. Closed leaking-tank cases are counted because a Phase I report lists them too.
Agency coordinates can be off by tens of feet. Distances use a local flat projection per city
(error below 0.5 %).

## Layout

```
main.py            run everything
validate.py        independent check against TCEQ's server
sitrisk/
  config.py        cities, databases, search distances, simulation settings
  fetch.py         downloads and caches public data (data/raw/)
  geo.py           projection, point-in-polygon, grid index, hexagons, Wilson interval
  simulate.py      the Monte Carlo
  build.py         writes docs/
  web/             page template, styles and logic
docs/              the published site (GitHub Pages: Settings → Pages → /docs)
data/processed/    summary.json and validation.json
```

Data: Texas Commission on Environmental Quality, U.S. EPA, U.S. Census Bureau. Basemap © Esri.
Made by [Victor Quintero](https://www.linkedin.com/in/victor-quintero-es/). MIT License.
