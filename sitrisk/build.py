"""Writes the website into docs/ (GitHub Pages can serve that folder as is).

docs/index.html        page + the summary numbers inlined
docs/assets/app.*      styles and logic (copied from sitrisk/web/)
docs/data/<city>.js    heavy per-city layers (hexagons, random sites, records), loaded on demand.
                       They are .js, not .json, so the page also works opened straight from disk.
"""
import json
import shutil
import time

from . import config

WEB = config.ROOT / "sitrisk" / "web"
HEAVY = ("hexes", "sample", "records", "boundary")


def build(results):
    docs = config.DOCS
    (docs / "assets").mkdir(parents=True, exist_ok=True)
    (docs / "data").mkdir(parents=True, exist_ok=True)
    version = time.strftime("%Y%m%d%H%M%S")

    summary = {k: v for k, v in results.items() if k != "cities"}
    summary["version"] = version
    summary["cities"] = [{k: v for k, v in c.items() if k not in HEAVY} for c in results["cities"]]

    for c in results["cities"]:
        heavy = {k: c[k] for k in HEAVY}
        js = ("window.CITY_DATA = window.CITY_DATA || {};\n"
              f"window.CITY_DATA[{json.dumps(c['id'])}] = {json.dumps(heavy, separators=(',', ':'))};\n")
        (docs / "data" / f"{c['id']}.js").write_text(js, encoding="utf-8")

    for name in ("app.css", "app.js"):
        shutil.copyfile(WEB / name, docs / "assets" / name)
    if (WEB / "og.png").exists():  # link-preview image (LinkedIn, Slack, X...)
        shutil.copyfile(WEB / "og.png", docs / "og.png")
    page = (WEB / "index.html").read_text(encoding="utf-8")
    page = page.replace("__SUMMARY__", json.dumps(summary, separators=(",", ":")).replace("</", "<\\/"))
    page = page.replace("__VERSION__", version)
    out = docs / "index.html"
    out.write_text(page, encoding="utf-8")
    (docs / ".nojekyll").write_text("", encoding="utf-8")
    debug = docs / "debug.json"
    if debug.exists():
        debug.unlink()
    return out
