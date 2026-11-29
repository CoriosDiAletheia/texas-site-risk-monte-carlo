"""Small geometry toolkit (standard library only).

Each city is projected to a local flat plane in miles (equirectangular around the city's
center). Inside a single city (< 45 miles across) the distance error of this projection is
below 0.5 %, i.e. under 7 feet on a 1/4-mile radius.
"""
import math

EARTH_MI = 3958.8
DEG = math.pi / 180


class Projection:
    def __init__(self, lat0, lon0):
        self.lat0, self.lon0 = lat0, lon0
        self.ky = EARTH_MI * DEG
        self.kx = EARTH_MI * DEG * math.cos(lat0 * DEG)

    def fwd(self, lat, lon):
        return (lon - self.lon0) * self.kx, (lat - self.lat0) * self.ky

    def inv(self, x, y):
        return self.lat0 + y / self.ky, self.lon0 + x / self.kx


class Polygon:
    """Polygon with holes (even-odd rule), with a horizontal band index for fast point tests."""

    def __init__(self, rings_xy, bands=600):
        self.rings = rings_xy
        xs = [p[0] for r in rings_xy for p in r]
        ys = [p[1] for r in rings_xy for p in r]
        self.xmin, self.xmax, self.ymin, self.ymax = min(xs), max(xs), min(ys), max(ys)
        self.nb = bands
        self.h = (self.ymax - self.ymin) / bands or 1e-9
        self.band = [[] for _ in range(bands)]
        for r in rings_xy:
            for i in range(len(r) - 1):
                (x1, y1), (x2, y2) = r[i], r[i + 1]
                if y1 == y2:
                    continue
                b0 = max(0, int((min(y1, y2) - self.ymin) / self.h))
                b1 = min(bands - 1, int((max(y1, y2) - self.ymin) / self.h))
                for b in range(b0, b1 + 1):
                    self.band[b].append((x1, y1, x2, y2))

    def contains(self, x, y):
        if not (self.xmin <= x <= self.xmax and self.ymin <= y <= self.ymax):
            return False
        b = min(self.nb - 1, int((y - self.ymin) / self.h))
        inside = False
        for x1, y1, x2, y2 in self.band[b]:
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        return inside

    def area(self):
        """Polygon area in square miles (holes subtract because of ring orientation)."""
        s = 0.0
        for r in self.rings:
            s += sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2
        return abs(s)


class PointIndex:
    """Uniform grid for 'all points within R miles' queries."""

    def __init__(self, pts, cell=0.5):
        self.cell, self.grid = cell, {}
        for i, (x, y) in enumerate(pts):
            self.grid.setdefault((int(math.floor(x / cell)), int(math.floor(y / cell))), []).append(i)
        self.pts = pts

    def near(self, x, y, r):
        c, k = self.cell, int(math.ceil(r / self.cell))
        cx, cy = int(math.floor(x / c)), int(math.floor(y / c))
        r2 = r * r
        for gx in range(cx - k, cx + k + 1):
            for gy in range(cy - k, cy + k + 1):
                for i in self.grid.get((gx, gy), ()):
                    px, py = self.pts[i]
                    d2 = (px - x) ** 2 + (py - y) ** 2
                    if d2 <= r2:
                        yield i, math.sqrt(d2)


def hex_centers(poly, size):
    """Centers of a pointy-top hexagon grid (flat-to-flat = size) whose center falls in poly."""
    w = size                     # horizontal spacing
    h = size * math.sqrt(3) / 2  # vertical spacing
    out, row = [], 0
    y = poly.ymin
    while y <= poly.ymax + h:
        x = poly.xmin + (w / 2 if row % 2 else 0)
        while x <= poly.xmax + w:
            if poly.contains(x, y):
                out.append((x, y))
            x += w
        y += h
        row += 1
    return out


def wilson(k, n, z=1.96):
    """95 % Wilson score interval for a binomial share k/n."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - m), min(1.0, c + m)
