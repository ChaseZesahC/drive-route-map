"""Assemble the route page from a trip config, routes and land files.

usage: python build_page.py --config trip.json --routes routes.json --land land_main.json
                            [--land-ov land_ov.json] --out index.html

The config schema is documented in SKILL.md (see examples/hk_day_loop.config.json).
Shared blocks: put lists under config["shared"] and splice them into a plan's "markers" or
"steps" with {"use": "NAME"}.
"""
import argparse
import html
import math
import re
from pathlib import Path

from common import dp, load, utf8_stdout

TEMPLATE = Path(__file__).resolve().parent.parent / 'templates' / 'route_page.html'


def splice(items, shared):
    out = []
    for it in items:
        if isinstance(it, dict) and 'use' in it:
            out += shared[it['use']]
        else:
            out.append(it)
    return out


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument('--config', required=True)
    ap.add_argument('--routes', required=True)
    ap.add_argument('--land', required=True)
    ap.add_argument('--land-ov')
    ap.add_argument('--out', required=True)
    ap.add_argument('--template', default=str(TEMPLATE))
    a = ap.parse_args()
    cfg = load(a.config)
    R = load(a.routes)
    segs, pts = R['segments'], dict(R['pts'])
    pts.update(cfg.get('points', {}))
    shared = cfg.pop('shared', {})
    for p in cfg['plans']:
        p['markers'] = splice(p['markers'], shared)
        p['steps'] = splice(p['steps'], shared)

    exts = [cfg['main']['ext']] + ([cfg['overview']['ext']] if cfg.get('overview') else [])
    ox = math.floor(min(e[0] for e in exts) * 10) / 10
    oy = math.floor(min(e[1] for e in exts) * 10) / 10
    enc = lambda c: [v for x, y in c for v in (round((x - ox) * 1e4), round((y - oy) * 1e4))]  # noqa: E731

    main_keys, km_keys, ov_keys, problems = set(), set(), set(), []
    for p in cfg['plans']:
        main_keys |= {k for k, _ in p['segments']} | set(p.get('faint', []))
        km_keys |= set(p.get('inner_keys', [])) | set(p.get('total_extra_keys', []))
        for st in p['steps']:
            km_keys |= set(st.get('km', []))
        for m in p['markers']:
            if m['id'] not in pts:
                problems.append(f'plan {p["id"]}: marker point "{m["id"]}" not found in routes pts or config points')
    if cfg.get('overview'):
        ov_keys = {k for k, _ in cfg['overview']['segments']}
        for m in cfg['overview'].get('points', []):
            if m['id'] not in pts:
                problems.append(f'overview point "{m["id"]}" missing')
    for k in main_keys | km_keys | ov_keys:
        if k not in segs:
            problems.append(f'segment "{k}" missing from routes')
    if problems:
        raise SystemExit('config problems:\n  ' + '\n  '.join(problems))

    mw = cfg['main']['ext'][2] - cfg['main']['ext'][0]
    tol_main = cfg.get('route_tol', mw / 10000)
    routes = {k: enc(dp([tuple(c) for c in segs[k]['coords']], tol_main)) for k in main_keys}
    routes_ov = {}
    if ov_keys:
        ow = cfg['overview']['ext'][2] - cfg['overview']['ext'][0]
        routes_ov = {k: enc(dp([tuple(c) for c in segs[k]['coords']], ow / 1500)) for k in ov_keys}
    land_main = [[enc(r) for r in poly] for poly in load(a.land)['polys']]
    land_ov = [[enc(r) for r in poly] for poly in load(a.land_ov)['polys']] if a.land_ov else []
    data = {'o': [ox, oy], 'landMain': land_main, 'landOv': land_ov, 'routes': routes, 'routesOv': routes_ov,
            'km': {k: segs[k]['dist_km'] for k in segs},
            'pts': {k: [round(v[0], 5), round(v[1], 5)] for k, v in pts.items()}}

    import json
    t = Path(a.template).read_text(encoding='utf-8')
    for token in ('/*CONFIG*/null', '/*DATA*/null'):
        if t.count(token) != 1:
            raise SystemExit(f'template must contain {token} exactly once')
    js = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')  # noqa: E731
    t = t.replace('/*CONFIG*/null', js(cfg)).replace('/*DATA*/null', js(data))
    t = re.sub(r'<title>.*?</title>', f'<title>{html.escape(cfg["title"])}</title>', t, count=1)
    t = re.sub(r'<meta name="claude:search" content="[^"]*">',
               f'<meta name="claude:search" content="{html.escape(cfg.get("search", cfg["title"]), quote=True)}">',
               t, count=1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(t, encoding='utf-8')
    print(f'wrote {a.out}: {len(t.encode("utf-8")) // 1024} KB, {len(land_main)} land polygons, '
          f'{len(routes)} main + {len(routes_ov)} overview segments')


if __name__ == '__main__':
    main()
