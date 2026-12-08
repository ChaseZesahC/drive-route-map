"""Compute road geometry for every segment of a trip with OSRM.

usage: python route.py spec.json routes.json [--only W1,D5] [--server URL]

spec.json:
{
  "points":   {"port": [113.9445, 22.3175], "peak": [114.1493, 22.2708], ...},   # [lon, lat]
  "segments": {"D1": {"via": ["tst", "peak"]},
               "D5": {"via": ["wkcd", "sc", "airport"], "bearings": [null, "270,60", null]}},
  "near":     {"tsingma": {"seg": "D5", "p": [114.0742, 22.3514]}},  # optional: snap a label point onto a route
  "fixed":    {"hotel": [114.17, 22.30]}                               # optional: points not on any route
}

Output routes.json = {"segments": {key: {dist_km, dur_min, coords, names, flags, via}}, "pts": {name: [lon, lat]}}
and a readable summary next to it (routes_summary.txt). Read the road-name chains before drawing:
  * "A > B > A" usually means a waypoint snapped onto the wrong carriageway and the route U-turns.
  * OSRM knows nothing about plate/permit rules (e.g. FT cars may only use the HZMB); force legal
    paths with extra via points plus "bearings" ("deg,range") for direction of travel.
  * Times are free-flow estimates with no traffic; plan with your own buffer.
"""
import argparse
import time
from pathlib import Path

from common import http_json, load, save, utf8_stdout

DEFAULT_SERVER = 'https://router.project-osrm.org'


def flags_for(names, waypoints, via):
    out = []
    for i in range(len(names) - 2):
        if names[i] == names[i + 2] and names[i] != names[i + 1]:
            out.append(f'possible U-turn: {names[i]} > {names[i + 1]} > {names[i + 2]}')
    for name, w in zip(via, waypoints):
        if w.get('distance', 0) > 300:
            out.append(f'waypoint {name} snapped {w["distance"]:.0f} m away (onto {w.get("name") or "unnamed road"})')
    return out


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument('spec')
    ap.add_argument('out')
    ap.add_argument('--only', help='comma-separated segment keys to (re)compute; others are kept from out')
    ap.add_argument('--server', default=DEFAULT_SERVER)
    ap.add_argument('--profile', default='driving')
    a = ap.parse_args()
    spec = load(a.spec)
    P = spec['points']
    res = load(a.out) if (a.only and Path(a.out).exists()) else {'segments': {}, 'pts': {}}
    keys = a.only.split(',') if a.only else list(spec['segments'])
    for n, key in enumerate(keys):
        sg = spec['segments'][key]
        via = sg['via']
        coords = ';'.join(f'{P[v][0]},{P[v][1]}' for v in via)
        url = f'{a.server}/route/v1/{a.profile}/{coords}?overview=full&geometries=geojson&steps=true'
        if sg.get('bearings'):
            url += '&bearings=' + ';'.join(b or '' for b in sg['bearings'])
        if n:
            time.sleep(1.5)
        d = http_json(url)
        if d.get('code') != 'Ok':
            raise SystemExit(f'{key}: OSRM said {d.get("code")}: {d.get("message")}')
        r = d['routes'][0]
        names = []
        for leg in r['legs']:
            for s in leg['steps']:
                nm = s.get('name') or s.get('ref') or ''
                if nm and (not names or names[-1] != nm):
                    names.append(nm)
        res['segments'][key] = {
            'dist_km': round(r['distance'] / 1000, 1), 'dur_min': round(r['duration'] / 60),
            'coords': [[round(x, 6), round(y, 6)] for x, y in r['geometry']['coordinates']],
            'names': names, 'flags': flags_for(names, d['waypoints'], via), 'via': via,
            'snapped': {v: w['location'] for v, w in zip(via, d['waypoints'])}}
    # point table: route endpoints are exact; middle via points use the snapped location
    pts = {}
    for key, sg in res['segments'].items():
        via, c = sg['via'], sg['coords']
        for i, v in enumerate(via):
            loc = c[0] if i == 0 else c[-1] if i == len(via) - 1 else sg['snapped'][v]
            pts.setdefault(v, [round(loc[0], 6), round(loc[1], 6)])
    for name, nr in spec.get('near', {}).items():
        c = res['segments'][nr['seg']]['coords']
        lon, lat = nr['p']
        best = min(c, key=lambda q: (q[0] - lon) ** 2 + (q[1] - lat) ** 2)
        pts[name] = best
    for name, xy in spec.get('fixed', {}).items():  # labels not on any route
        pts[name] = xy
    res['pts'] = pts
    save(a.out, res, compact=True)
    lines = []
    for key, sg in res['segments'].items():
        lines.append(f"{key}  {sg['dist_km']} km  ~{sg['dur_min']} min free-flow  via {' > '.join(sg['via'])}")
        lines.append('    ' + ' > '.join(sg['names']))
        for f in sg['flags']:
            lines.append('    !! ' + f)
    txt = '\n'.join(lines)
    Path(a.out).with_name(Path(a.out).stem + '_summary.txt').write_text(txt + '\n', encoding='utf-8')
    print(txt)


if __name__ == '__main__':
    main()
