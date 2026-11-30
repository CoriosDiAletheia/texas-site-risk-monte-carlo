"""Project settings: cities, databases and search distances.

Everything the simulation and the web page need to agree on lives here.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"            # downloaded agency data (cache, not committed)
PROCESSED = ROOT / "data" / "processed"  # simulation results (JSON)
DOCS = ROOT / "docs"                     # the website (GitHub Pages serves this folder)

USER_AGENT = {"User-Agent": "texas-site-risk-monte-carlo/1.0 (public-data research)"}

# Texas' six largest cities by population (2020 Census). BASENAME as written in TIGERweb.
CITIES = [
    {"id": "houston", "name": "Houston"},
    {"id": "san-antonio", "name": "San Antonio"},
    {"id": "dallas", "name": "Dallas"},
    {"id": "austin", "name": "Austin"},
    {"id": "fort-worth", "name": "Fort Worth"},
    {"id": "el-paso", "name": "El Paso"},
]

TCEQ = "https://gisweb.tceq.texas.gov/arcgis/rest/services"

# key: label, short label, color, search distance used here (miles), source.
# Distances are modeled on ASTM E1527-21 practice but were NOT checked line by line against the
# standard, and some Texas lists (IOP, dry cleaners, IHW permits) may not be named in it.
# Only point databases that are public, statewide and downloadable in bulk are used.
# The ASTM standard lists more (RCRA generators, registered tanks, ...), so every share
# reported here could only grow if more lists were added.
DATABASES = {
    "NPL":        ("Federal Superfund (NPL)",               "Superfund NPL",   "#c084fc", 1.0,  "EPA SEMS"),
    "STATE_SF":   ("Texas State Superfund",                 "State Superfund", "#a78bfa", 1.0,  "TCEQ"),
    "SEMS":       ("Federal Superfund, non-NPL (SEMS)",     "SEMS non-NPL",    "#e879f9", 0.5,  "EPA SEMS"),
    "LPST":       ("Leaking petroleum storage tank (LPST)", "Leaking tanks",   "#fb923c", 0.5,  "TCEQ"),
    "IHW":        ("Permitted industrial & hazardous waste facility (IHW)", "IHW permitted", "#f87171", 0.5, "TCEQ"),
    "VCP":        ("Voluntary Cleanup Program (VCP)",       "Voluntary Cleanup", "#2dd4bf", 0.5, "TCEQ"),
    "IOP":        ("Innocent Owner/Operator Program (IOP)", "Innocent Owner",  "#5eead4", 0.5,  "TCEQ"),
    "BROWNFIELD": ("Brownfield site assessment",            "Brownfields",     "#a3e635", 0.5,  "TCEQ"),
    "DRYCLEANER": ("Dry cleaner remediation site",          "Dry cleaners",    "#f472b6", 0.25, "TCEQ"),
}

TCEQ_LAYERS = {  # db -> (ArcGIS layer path, id field)
    "LPST":       ("Public/LPST/MapServer/0", "LPST_ID"),
    "STATE_SF":   ("REM/SuperfundPoints/MapServer/0", "SF_ID"),
    "IHW":        ("IHW/IHW_PRD/MapServer/0", "OBJECTID"),
    "VCP":        ("Public/VCP/MapServer/0", "VCP_ID"),
    "IOP":        ("Public/IOP/MapServer/0", "IOP_ID"),
    "BROWNFIELD": ("Public/Brownfield/MapServer/0", "BSA_ID"),
    "DRYCLEANER": ("Public/DryCleaner/MapServer/0", "DCRP_ID"),
}

# Simulation
N_POINTS = 20_000      # random sites per city
SEED = 1527            # fixed seed -> reproducible results (a nod to ASTM E1527)
MAX_DIST_MI = 1.0      # nothing beyond 1 mile matters for the search distances above
HEX_MI = 0.5           # hexagon size (flat-to-flat) for the exposure map
MAP_SAMPLE = 2_500     # random points drawn on the map per city (all are used in the stats)
