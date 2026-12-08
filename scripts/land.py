"""Cut land polygons for a map box.

usage:
  python land.py --bbox 113.86 22.18 114.28 22.45 --out land_main.json            # auto: local DB, else Overpass
  python land.py --bbox 113.40 22.08 114.30 22.72 --out land_ov.json --tol 0.0005  # coarser for an overview map

Sources
  local    Database built by land_import.py (OSM land polygons; default ~/drive-route-map/data/land.sqlite,
           see common.py). Needs shapely. Best quality; works offline. "auto" uses it when the box lies
           inside the area the database was imported for.
  overpass OSM natural=coastline ways stitched into land rings (stdlib only). Public servers are often busy;
           the script retries with backoff. Islands come out right; holes (lagoons) are not kept.
  datav    China admin boundaries from geo.datav.aliyun.com (adcode list). Coarse (good for overview maps only)
           and in GCJ-02 on the mainland: roughly 300-600 m off OSM/WGS-84 routes.

Output: {"bbox": [...], "source": ..., "polys": [[ring, hole, ...], ...]} with rings as [[lon, lat], ...].
"""
import argparse
import math
import sqlite3
import urllib.parse

from common import LAND_DB, dp_ring, http_json, ring_area, save, utf8_stdout


def db_coverage(db):
    """Box the local database was imported for (stored by land_import.py), or None if unusable."""
    try:
        con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
        row = con.execute("SELECT v FROM meta WHERE k = 'bbox'").fetchone()
        con.close()
        return tuple(float(v) for v in row[0].split(',')) if row else None
    except sqlite3.Error:
        return None


def auto_tol(b):
    return max(b[2] - b[0], (b[3] - b[1]) * 1.3) / 4200


def from_local(b, tol, min_area, db):
    import shapely
    con = sqlite3.connect(db)
    rows = con.execute(
        'SELECT wkb FROM land WHERE tx BETWEEN ? AND ? AND ty BETWEEN ? AND ? '
        'AND maxx >= ? AND minx <= ? AND maxy >= ? AND miny <= ?',
        (math.floor(b[0]) - 1, math.floor(b[2]), math.floor(b[1]) - 1, math.floor(b[3]),
         b[0], b[2], b[1], b[3])).fetchall()
    con.close()
    geoms = [shapely.clip_by_rect(shapely.from_wkb(w), *b) for (w,) in rows]
    geoms = [g for g in geoms if not g.is_empty]
    if not geoms:
        return []
    u = shapely.union_all([shapely.make_valid(g) for g in geoms])
    u = shapely.simplify(u, tol, preserve_topology=True)

    def flat(g):
        if g.geom_type in ('MultiPolygon', 'GeometryCollection'):
            for part in g.geoms:
                yield from flat(part)
        else:
            yield g
    polys = []
    for g in flat(u):
        if g.geom_type != 'Polygon' or g.area < min_area:
            continue
        rings = [[[round(x, 5), round(y, 5)] for x, y in list(g.exterior.coords)[:-1]]]
        rings += [[[round(x, 5), round(y, 5)] for x, y in list(i.coords)[:-1]]
                  for i in g.interiors if shapely.Polygon(i).area >= min_area]
        polys.append(rings)
    return polys


def _clip_ring(ring, b):
    X0, Y0, X1, Y1 = b

    def cl(pts, ins, inter):
        out = []
        for i in range(len(pts)):
            c, p = pts[i], pts[i - 1]
            if ins(c):
                if not ins(p):
                    out.append(inter(p, c))
                out.append(c)
            elif ins(p):
                out.append(inter(p, c))
        return out
    ix = lambda x: (lambda p, c: (x, p[1] + (c[1] - p[1]) * (x - p[0]) / (c[0] - p[0])))  # noqa: E731
    iy = lambda y: (lambda p, c: (p[0] + (c[0] - p[0]) * (y - p[1]) / (c[1] - p[1]), y))  # noqa: E731
    r = ring
    for ins, it in ((lambda p: p[0] >= X0, ix(X0)), (lambda p: p[0] <= X1, ix(X1)),
                    (lambda p: p[1] >= Y0, iy(Y0)), (lambda p: p[1] <= Y1, iy(Y1))):
        if not r:
            break
        r = cl(r, ins, it)
    return r


def from_overpass(b, tol, min_area):
    X0, Y0, X1, Y1 = b
    W, H = X1 - X0, Y1 - Y0
    PER = 2 * (W + H)
    m = 0.08 * max(W, H)
    q = (f'[out:json][timeout:180];way["natural"="coastline"]'
         f'({Y0 - m},{X0 - m},{Y1 + m},{X1 + m});out geom;')
    d = http_json('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(),
                  tries=8, wait=10, timeout=200)
    ways = [(e['nodes'], [(g['lon'], g['lat']) for g in e['geometry']]) for e in d['elements'] if e['type'] == 'way']
    starts, ends = {}, {}
    for i, (n, _) in enumerate(ways):
        starts.setdefault(n[0], []).append(i)
        ends.setdefault(n[-1], []).append(i)
    used = [False] * len(ways)
    chains = []
    for i in range(len(ways)):
        if used[i]:
            continue
        used[i] = True
        ids, pts = list(ways[i][0]), list(ways[i][1])
        while ids[-1] != ids[0]:
            nx = [j for j in starts.get(ids[-1], []) if not used[j]]
            if not nx:
                break
            j = nx[0]
            used[j] = True
            ids += ways[j][0][1:]
            pts += ways[j][1][1:]
        while ids[0] != ids[-1]:
            pv = [j for j in ends.get(ids[0], []) if not used[j]]
            if not pv:
                break
            j = pv[0]
            used[j] = True
            ids = ways[j][0][:-1] + ids
            pts = ways[j][1][:-1] + pts
        chains.append((ids[0] == ids[-1], pts))
    inside = lambda p: X0 <= p[0] <= X1 and Y0 <= p[1] <= Y1  # noqa: E731

    def cross(p, q2):
        best = None
        for ax in (X0, X1):
            if (p[0] - ax) * (q2[0] - ax) < 0:
                t = (ax - p[0]) / (q2[0] - p[0])
                y = p[1] + t * (q2[1] - p[1])
                if Y0 <= y <= Y1 and (best is None or t < best[0]):
                    best = (t, (ax, y))
        for ay in (Y0, Y1):
            if (p[1] - ay) * (q2[1] - ay) < 0:
                t = (ay - p[1]) / (q2[1] - p[1])
                x = p[0] + t * (q2[0] - p[0])
                if X0 <= x <= X1 and (best is None or t < best[0]):
                    best = (t, (x, ay))
        return best[1] if best else None

    def tpos(p):
        x, y = p
        e = 1e-9
        if abs(y - Y0) < e:
            return x - X0
        if abs(x - X1) < e:
            return W + (y - Y0)
        if abs(y - Y1) < e:
            return W + H + (X1 - x)
        return 2 * W + H + (Y1 - y)
    corners = [(0, (X0, Y0)), (W, (X1, Y0)), (W + H, (X1, Y1)), (2 * W + H, (X0, Y1))]
    rings, pieces, dangling = [], [], 0
    for closed, pts in chains:
        if closed:
            c = _clip_ring(pts[:-1], b)
            if len(c) >= 3:
                rings.append(c)
            continue
        if inside(pts[0]) or inside(pts[-1]):
            dangling += 1
            continue
        cur = None
        for k in range(1, len(pts)):
            p, q2 = pts[k], pts[k - 1]
            if inside(p) != inside(q2):
                xp = cross(q2, p)
                if inside(p):
                    cur = [xp]
                elif cur is not None:
                    cur.append(xp)
                    pieces.append(cur)
                    cur = None
            if inside(p) and cur is not None:
                cur.append(p)
    usedp = [False] * len(pieces)
    for i in range(len(pieces)):
        if usedp[i]:
            continue
        ring, j = [], i
        for _ in range(len(pieces) + 1):
            usedp[j] = True
            ring += pieces[j]
            t = tpos(pieces[j][-1])
            dd, k = min(((tpos(pc[0]) - t) % PER, k) for k, pc in enumerate(pieces) if (not usedp[k]) or k == i)
            for ct, cp in sorted(corners, key=lambda c: (c[0] - t) % PER):
                if 0 < (ct - t) % PER < dd:
                    ring.append(cp)
            if k == i:
                break
            j = k
        rings.append(ring)
    if dangling:
        print(f'note: {dangling} coastline chains end inside the box (incomplete data); they were skipped')
    polys = []
    for r in rings:
        if ring_area(r) < min_area:
            continue
        s = dp_ring(r, tol)
        if len(s) >= 3:
            polys.append([[[round(x, 5), round(y, 5)] for x, y in s]])
    return polys


def from_datav(b, tol, min_area, codes):
    try:  # dissolve internal district borders so only the coast is stroked
        import shapely
        raw = _datav_raw(b, 0, 0, codes)
        u = shapely.union_all([shapely.make_valid(shapely.Polygon(p[0])) for p in raw])
        u = shapely.simplify(u.buffer(tol / 2).buffer(-tol / 2), tol, preserve_topology=True)
        out = []
        for g in getattr(u, 'geoms', [u]):
            if g.geom_type == 'Polygon' and g.area >= min_area:
                out.append([[[round(x, 5), round(y, 5)] for x, y in list(g.exterior.coords)[:-1]]] +
                           [[[round(x, 5), round(y, 5)] for x, y in list(i.coords)[:-1]] for i in g.interiors
                            if shapely.Polygon(i).area >= min_area])
        polys = out
    except ImportError:
        polys = _datav_raw(b, tol, min_area, codes)
    print('note: DataV boundaries are GCJ-02 on the mainland (a few hundred metres off OSM routes); overview use only')
    return polys


def _datav_raw(b, tol, min_area, codes):
    polys = []
    for code in codes:
        d = http_json(f'https://geo.datav.aliyun.com/areas_v3/bound/{code}.json')
        for f in d['features']:
            g = f['geometry']
            parts = g['coordinates'] if g['type'] == 'MultiPolygon' else [g['coordinates']]
            for poly in parts:
                c = _clip_ring([tuple(p) for p in poly[0][:-1]], b)
                if len(c) >= 3 and ring_area(c) >= min_area:
                    s = dp_ring(c, tol)
                    if len(s) >= 3:
                        polys.append([[[round(x, 5), round(y, 5)] for x, y in s]])
    return polys


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument('--bbox', nargs=4, type=float, required=True, metavar=('LON0', 'LAT0', 'LON1', 'LAT1'))
    ap.add_argument('--out', required=True)
    ap.add_argument('--source', default='auto', choices=['auto', 'local', 'overpass', 'datav'])
    ap.add_argument('--datav', default='', help='comma-separated DataV adcodes, e.g. 440000_full,810000_full,820000')
    ap.add_argument('--tol', type=float, help='simplify tolerance in degrees (default: box width / 4200)')
    ap.add_argument('--min-area', type=float, help='drop islands smaller than this (deg^2)')
    ap.add_argument('--db', default=str(LAND_DB))
    a = ap.parse_args()
    b = tuple(a.bbox)
    tol = a.tol or auto_tol(b)
    min_area = a.min_area if a.min_area is not None else (tol * 5) ** 2
    src = a.source
    if src == 'auto':
        cov = db_coverage(a.db) if __import__('os').path.exists(a.db) else None
        covered = cov is not None and cov[0] <= b[0] and b[2] <= cov[2] and cov[1] <= b[1] and b[3] <= cov[3]
        try:
            import shapely  # noqa: F401
            has_shapely = True
        except ImportError:
            has_shapely = False
        src = 'local' if (covered and has_shapely) else 'overpass'
        if src == 'overpass':
            why = 'no shapely' if not has_shapely else ('no local database at ' + a.db if cov is None
                                                         else 'box outside the local database')
            print(f'auto: using Overpass ({why})')
    if src == 'local':
        polys = from_local(b, tol, min_area, a.db)
    elif src == 'overpass':
        polys = from_overpass(b, tol, min_area)
    else:
        polys = from_datav(b, tol, min_area, [c for c in a.datav.split(',') if c])
    npts = sum(len(r) for p in polys for r in p)
    save(a.out, {'bbox': list(b), 'source': src, 'polys': polys}, compact=True)
    print(f'{src}: {len(polys)} polygons, {npts} points, tol {tol:.6f} deg -> {a.out}')


if __name__ == '__main__':
    main()
