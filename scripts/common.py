"""Shared helpers for the drive-route-map scripts (stdlib only)."""
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

UA = {'User-Agent': 'drive-route-map/1.0'}
# Working folder for the land database and trip folders. Override with DRIVE_ROUTE_ROOT.
ROOT = Path(os.environ.get('DRIVE_ROUTE_ROOT') or Path.home() / 'drive-route-map')
# Local land database built by land_import.py. Override with DRIVE_ROUTE_DB.
LAND_DB = Path(os.environ.get('DRIVE_ROUTE_DB') or ROOT / 'data' / 'land.sqlite')


def utf8_stdout():
    """Windows consoles default to GBK; force UTF-8 so Chinese road names print."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8')
        except Exception:
            pass


def http_json(url, data=None, tries=6, wait=3, timeout=120):
    """GET/POST returning parsed JSON, retrying with exponential backoff.

    Public OSRM / Overpass / Nominatim servers reset connections or return
    HTML error pages under load; any non-JSON body counts as a failure."""
    last = None
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            body = urllib.request.urlopen(req, timeout=timeout).read()
            return json.loads(body)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(wait)
            wait = min(wait * 2, 60)
    raise RuntimeError(f'request failed after {tries} tries: {url[:160]} ({last})')


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, obj, compact=False):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        if compact:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        else:
            json.dump(obj, f, ensure_ascii=False, indent=1)


def dp(pts, tol):
    """Douglas-Peucker on an open polyline of (x, y)."""
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        L = math.hypot(dx, dy)
        imax, dmax = -1, 0.0
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / L if L else math.hypot(px - ax, py - ay)
            if d > dmax:
                imax, dmax = i, d
        if dmax > tol:
            keep[imax] = True
            stack += [(a, imax), (imax, b)]
    return [p for p, k in zip(pts, keep) if k]


def dp_ring(ring, tol):
    """Simplify a closed ring given without the repeated closing point."""
    if len(ring) < 4:
        return list(ring)
    m = len(ring) // 2
    return dp(ring[:m + 1], tol)[:-1] + dp(ring[m:] + [ring[0]], tol)[:-1]


def ring_area(r):
    return abs(sum(r[i - 1][0] * r[i][1] - r[i][0] * r[i - 1][1] for i in range(len(r)))) / 2
