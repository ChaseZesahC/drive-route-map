"""Build the local land database from OSM land polygons (run once, or to refresh).

usage (needs shapely + pyshp):
  python land_import.py land-polygons-split-4326.zip ~/drive-route-map/data/land.sqlite             # Asia (default)
  python land_import.py land-polygons-split-4326.zip ~/drive-route-map/data/land.sqlite --bbox -180 -90 180 90   # world

Source: https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip (about 0.9 GB, updated daily,
ODbL, (c) OpenStreetMap contributors). Polygons are pre-split on a 1-degree grid, so each row is small and
a map box only reads the tiles it touches. Only features overlapping --bbox are kept (Asia: about 310 MB);
the box is stored in the database so land.py knows what it covers. The shapefile is unpacked next to the
zip (folder "extract"); delete the zip and that folder afterwards.
"""
import argparse
import math
import sqlite3
import sys
import time
import zipfile
from pathlib import Path

import shapefile
import shapely
from shapely.geometry import shape

ASIA = (25.0, -12.0, 180.0, 82.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('zip')
    ap.add_argument('db')
    ap.add_argument('--bbox', nargs=4, type=float, default=ASIA)
    a = ap.parse_args()
    X0, Y0, X1, Y1 = a.bbox
    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    work = Path(a.zip).parent / 'extract'
    work.mkdir(exist_ok=True)
    with zipfile.ZipFile(a.zip) as z:
        members = [m for m in z.infolist() if m.filename.lower().endswith(('.shp', '.shx', '.dbf', '.prj', '.cpg'))]
        stamp = max(m.date_time for m in members)
        for m in members:
            target = work / Path(m.filename).name
            if not target.exists() or target.stat().st_size != m.file_size:
                with z.open(m) as src, open(target, 'wb') as dst:
                    while chunk := src.read(1 << 22):
                        dst.write(chunk)
    shp = next(work.glob('*.shp'))
    tmp_db = Path(a.db).with_suffix('.building')
    if tmp_db.exists():
        tmp_db.unlink()
    con = sqlite3.connect(tmp_db)
    con.execute('CREATE TABLE land (tx INTEGER, ty INTEGER, minx REAL, miny REAL, maxx REAL, maxy REAL, wkb BLOB)')
    con.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)')
    r = shapefile.Reader(str(shp))
    total = len(r)
    kept, batch, t0 = 0, [], time.time()
    for i, s in enumerate(r.iterShapes()):
        bx0, by0, bx1, by1 = s.bbox
        if bx1 < X0 or bx0 > X1 or by1 < Y0 or by0 > Y1:
            continue
        g = shape(s.__geo_interface__)
        batch.append((math.floor((bx0 + bx1) / 2), math.floor((by0 + by1) / 2), bx0, by0, bx1, by1,
                      shapely.to_wkb(g)))
        kept += 1
        if len(batch) >= 5000:
            con.executemany('INSERT INTO land VALUES (?,?,?,?,?,?,?)', batch)
            batch.clear()
            print(f'{i + 1}/{total} read, {kept} kept, {time.time() - t0:.0f}s', flush=True)
    if batch:
        con.executemany('INSERT INTO land VALUES (?,?,?,?,?,?,?)', batch)
    con.execute('CREATE INDEX land_tile ON land (tx, ty)')
    meta = {'source': 'https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip',
            'license': 'ODbL, (c) OpenStreetMap contributors',
            'data_date': '%04d-%02d-%02d' % stamp[:3], 'bbox': ','.join(map(str, a.bbox)),
            'features': str(kept), 'imported': time.strftime('%Y-%m-%d %H:%M')}
    con.executemany('INSERT INTO meta VALUES (?,?)', meta.items())
    con.commit()
    con.execute('VACUUM')
    con.close()
    r.close()
    if Path(a.db).exists():
        Path(a.db).unlink()
    tmp_db.rename(a.db)
    print(f'done: {kept} of {total} features -> {a.db} ({Path(a.db).stat().st_size / 2**20:.0f} MB), data {meta["data_date"]}')
    sys.exit(0)


if __name__ == '__main__':
    main()
