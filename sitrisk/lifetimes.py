"""How long do leaking-tank (LPST) cases stay open?

Uses the statewide TCEQ case list (reported date, closure date). Many recent cases have not closed
yet, so a plain median of the closed ones is too short. The Kaplan-Meier estimator handles that:
a case with no closure date counts as "still open on the download date", not as missing.

"Open" here means the public dataset shows no closure date. It is not a site status check.
"""
import datetime

COHORTS = [(1985, 1994), (1995, 2004), (2005, 2014), (2015, 2026)]
YEAR = 365.25


def _date(s):
    return datetime.date.fromisoformat(s) if s else None


def clean(status, asof):
    """status: {id: {"reported", "closed"}} -> (cases, dropped). cases: [(reported, years, closed?)]."""
    cases, dropped = [], {"no_report_date": 0, "closed_before_reported": 0, "date_after_download": 0}
    for v in status.values():
        rep, clo = _date(v["reported"]), _date(v["closed"])
        if rep is None:
            dropped["no_report_date"] += 1
        elif rep > asof or (clo and clo > asof):
            dropped["date_after_download"] += 1
        elif clo and clo < rep:
            dropped["closed_before_reported"] += 1
        else:
            cases.append((rep, ((clo or asof) - rep).days / YEAR, clo is not None))
    return cases, dropped


def kaplan_meier(durations):
    """durations: [(years, closed?)] -> [(t, share still open)], starting at (0, 1)."""
    at_risk, s, curve = len(durations), 1.0, [(0.0, 1.0)]
    events = {}
    for t, closed in durations:
        e = events.setdefault(t, [0, 0])
        e[0 if closed else 1] += 1
    for t in sorted(events):
        closed, censored = events[t]
        if closed:
            s *= 1 - closed / at_risk
            curve.append((t, s))
        at_risk -= closed + censored
    return curve


def share_open(curve, t):
    """Estimated share of cases still open t years after being reported."""
    s = 1.0
    for u, v in curve:
        if u > t:
            break
        s = v
    return s


def time_to(curve, share):
    """First time the still-open share drops to `share` or below; None if it never does."""
    return next((t for t, s in curve if s <= share), None)


def run(status, asof):
    cases, dropped = clean(status, asof)
    groups = {"all": cases}
    for a, b in COHORTS:
        groups[f"{a}-{b}"] = [c for c in cases if a <= c[0].year <= b]
    out = {"asof": asof.isoformat(), "rows": len(status), "used": len(cases), "dropped": dropped, "groups": {}}
    for name, g in groups.items():
        km = kaplan_meier([(t, closed) for _, t, closed in g])
        followed = max(t for _, t, _ in g)
        out["groups"][name] = {
            "n": len(g), "open": sum(1 for c in g if not c[2]),
            "median_years": round(time_to(km, 0.5), 2),
            "share_open_at": {str(y): round(share_open(km, y), 4) for y in (1, 2, 5, 10, 20) if y <= followed},
            "curve": [[q / 4, round(share_open(km, q / 4), 4)] for q in range(0, 81) if q / 4 <= followed],
        }
    still = [c for c in cases if not c[2]]
    years = {}
    for c in still:
        years[c[0].year] = years.get(c[0].year, 0) + 1
    ages = sorted(c[1] for c in still)
    out["open_cases"] = {"n": len(still), "by_report_year": dict(sorted(years.items())),
                         "median_age_years": round(ages[len(ages) // 2], 2),
                         "older_than": {str(y): sum(1 for a in ages if a > y) for y in (10, 20, 30)}}
    return out
