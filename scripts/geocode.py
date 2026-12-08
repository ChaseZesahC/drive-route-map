"""Look up coordinates for place names with OpenStreetMap Nominatim.

usage: python geocode.py "Mira Place, Tsim Sha Tsui" "Choi Sha Street, Wu Kai Sha" [--out hits.json]

Nominatim allows about 1 request per second; this script waits between queries.
English or local-script names usually match better than translated Chinese.
"""
import argparse
import time
import urllib.parse

from common import http_json, save, utf8_stdout


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument('queries', nargs='+')
    ap.add_argument('--out')
    ap.add_argument('--limit', type=int, default=3)
    ap.add_argument('--lang', default='zh-CN,en')
    a = ap.parse_args()
    res = []
    for i, q in enumerate(a.queries):
        if i:
            time.sleep(1.2)
        url = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(
            {'q': q, 'format': 'jsonv2', 'limit': a.limit, 'accept-language': a.lang})
        hits = http_json(url)
        res.append({'q': q, 'hits': [{'name': h['display_name'], 'lon': round(float(h['lon']), 6),
                                      'lat': round(float(h['lat']), 6), 'type': h.get('type')} for h in hits]})
        print(f'{q}:')
        for h in res[-1]['hits']:
            print(f"   [{h['lon']}, {h['lat']}]  {h['name'][:90]}")
        if not hits:
            print('   (no match: try the English name, a street, or a nearby station)')
    if a.out:
        save(a.out, res)


if __name__ == '__main__':
    main()
