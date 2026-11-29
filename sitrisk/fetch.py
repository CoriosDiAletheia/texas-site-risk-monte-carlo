"""Download the public data once and cache it in data/raw/.

Sources (all free, no API key):
  * U.S. Census TIGERweb .......... city limits (incorporated places)
  * TCEQ GIS (gisweb.tceq.texas.gov) LPST, State Superfund, IHW, VCP, IOP, Brownfield, Dry cleaner
  * data.texas.gov (hedz-nn4q) ..... LPST case status (open / closed)
  * EPA Envirofacts SEMS ........... federal Superfund sites in Texas (NPL and non-NPL)
"""
import datetime
import json
import time
import urllib.parse
import urllib.request

from . import config


def get_json(url, params=None, timeout=120, tries=4):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers=config.USER_AGENT)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except (OSError, ValueError):
            if n == tries - 1:
                raise
            time.sleep(3 * (n + 1))


def arcgis(url, params):
    """ArcGIS answers HTTP 200 even on errors; an error must never read as 'no records'."""
    d = get_json(url, params)
    if not isinstance(d, dict) or "error" in d:
        raise RuntimeError(f"ArcGIS error from {url}: {str(d)[:300]}")
    return d


def cached(name, refresh, producer):
    path = config.RAW / f"{name}.json"
    if path.exists() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    print(f"  downloading {name} ...", flush=True)
    data = producer()
    data = {"downloaded": datetime.date.today().isoformat(), "data": data}
    config.RAW.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return data


# ------------------------------------------------------------------ city limits
def _cities():
    names = ",".join(f"'{c['name']}'" for c in config.CITIES)
    d = arcgis("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
               "Places_CouSub_ConCity_SubMCD/MapServer/4/query",
               {"where": f"STATE='48' AND BASENAME IN ({names})",
                "outFields": "NAME,BASENAME,GEOID,AREALAND,AREAWATER", "returnGeometry": "true",
                "outSR": 4326, "maxAllowableOffset": 0.0003, "f": "json"})
    out = {}
    for f in d["features"]:
        a = f["attributes"]
        out[a["BASENAME"]] = {"geoid": a["GEOID"], "aland_m2": a["AREALAND"], "awater_m2": a["AREAWATER"],
                              "rings": [[[round(x, 6), round(y, 6)] for x, y in r] for r in f["geometry"]["rings"]]}
    missing = [c["name"] for c in config.CITIES if c["name"] not in out]
    if missing:
        raise RuntimeError(f"TIGERweb did not return: {missing}")
    return out


# ------------------------------------------------------------------ TCEQ layers
def _tceq_layer(layer):
    url = f"{config.TCEQ}/{layer}/query"
    total = int(arcgis(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"})["count"])
    feats = []
    while len(feats) < total:
        d = arcgis(url, {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": 4326,
                         "orderByFields": "OBJECTID", "resultOffset": len(feats), "resultRecordCount": 1000,
                         "f": "json"})
        batch = d.get("features", [])
        if not batch:
            raise RuntimeError(f"{layer}: got {len(feats)} of {total} features")
        feats += batch
    out = []
    for f in feats:
        g, a = f.get("geometry") or {}, f["attributes"]
        if g.get("x") is None or g.get("y") is None:
            continue
        out.append({"lat": round(g["y"], 6), "lon": round(g["x"], 6),
                    "name": (a.get("SITE_NAME") or "").strip(),
                    "addr": ", ".join(p.strip() for p in (a.get("PHYS_ADDR") or "", a.get("CITY") or "") if p and p.strip()),
                    "id": a.get("LPST_ID") or a.get("SF_ID") or a.get("VCP_ID") or a.get("IOP_ID")
                          or a.get("BSA_ID") or a.get("DCRP_ID") or a.get("RN") or a.get("OBJECTID"),
                    "extra": (a.get("LEGAL_STAT") or a.get("PROGRAM") or "")})
    if len(out) < 0.95 * total:
        raise RuntimeError(f"{layer}: only {len(out)} of {total} features have coordinates")
    return out


def _lpst_status():
    rows = get_json("https://data.texas.gov/resource/hedz-nn4q.json",
                    {"$select": "lpst_id,reported_date,closure_date", "$limit": 60000}, timeout=180)
    if len(rows) >= 60000:
        raise RuntimeError("LPST status dataset hit the row limit")
    return {str(r["lpst_id"]).zfill(6): {"reported": (r.get("reported_date") or "")[:10],
                                         "closed": (r.get("closure_date") or "")[:10]} for r in rows}


def _sems():
    rows = get_json("https://data.epa.gov/efservice/sems.envirofacts_site/fk_ref_state_code/equals/TX/"
                    "archived_ind/equals/N/JSON", timeout=240)
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("EPA SEMS did not return the Texas site list")
    out = []
    for s in rows:
        try:
            lat, lon = float(s["primary_latitude_decimal_val"]), float(s["primary_longitude_decimal_val"])
        except (TypeError, ValueError, KeyError):
            continue
        npl = s.get("npl_status_code") in ("F", "P")
        status = s.get("npl_status_name") if npl else (s.get("non_npl_status_name") or s.get("npl_status_name"))
        out.append({"lat": lat, "lon": lon, "name": (s.get("name") or "").strip(),
                    "addr": ", ".join(p for p in (s.get("street_addr_txt"), s.get("city_name")) if p),
                    "id": s.get("site_id"), "db": "NPL" if npl else "SEMS", "extra": status or ""})
    return out


# ------------------------------------------------------------------ public entry point
def load_all(refresh=False):
    """Returns (cities, records, sources). records: list of dicts with db, lat, lon, name, addr, status."""
    sources = {}
    c = cached("cities", refresh, _cities)
    cities, sources["Census TIGERweb (city limits)"] = c["data"], c["downloaded"]

    records = []
    for db, (layer, _) in config.TCEQ_LAYERS.items():
        d = cached(f"tceq_{db.lower()}", refresh, lambda layer=layer: _tceq_layer(layer))
        sources[f"TCEQ {config.DATABASES[db][0]}"] = d["downloaded"]
        for r in d["data"]:
            records.append({**r, "db": db})

    st = cached("lpst_status", refresh, _lpst_status)
    sources["data.texas.gov LPST case status"] = st["downloaded"]
    for r in records:
        if r["db"] == "LPST":
            s = st["data"].get(str(r["id"]).zfill(6) if str(r["id"]).isdigit() else "")
            r["open"] = bool(s) and not s["closed"]
            r["extra"] = ("Open case" if r["open"] else f"Closed {s['closed']}") if s else "Status not published"

    se = cached("epa_sems", refresh, _sems)
    sources["EPA SEMS (Superfund)"] = se["downloaded"]
    records += se["data"]
    return cities, records, sources
