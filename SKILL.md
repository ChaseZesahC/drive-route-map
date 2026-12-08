---
name: drive-route-map
description: Use when the user asks to plan a driving route, road trip, day drive, airport drop-off or pick-up run, or a self-drive itinerary and wants it on a real map (自驾路线, 自驾游规划, 行车路线图, 带朋友开车转, 送机/接人路线), or wants an existing route page changed.
---

# Drive route map

Turns a driving plan into one self-contained HTML page: real OSM coastline, routes computed on the OSM road
network, numbered stops, switchable plan variants, a timetable with per-leg km, an optional overview map and
checklists. The page embeds all geometry (about 100–150 KB) and loads nothing at runtime, so it works as a
local file and inside sandboxed page hosts (e.g. Claude artifacts).

Layout
- `<skill>/scripts/` geocode.py, route.py, land.py, build_page.py, land_import.py, shot.py, common.py
- `<skill>/templates/route_page.html` the page; config + data are injected, no per-trip JS
- `<skill>/examples/hk_day/` a complete worked example (spec.json + trip.json)
- Data root `~/drive-route-map` (override with env `DRIVE_ROUTE_ROOT`):
  - `data/land.sqlite` local land polygons (override with env `DRIVE_ROUTE_DB`)
  - `trips/<date>_<place>/` one folder per trip: spec.json, trip.json, build/

`<skill>` is this skill's folder; run every script as `python <skill>/scripts/NAME.py ...` with a Python that
has shapely and pyshp.

## First run on a machine

1. `python -c "import shapely, shapefile"`; if it fails, `pip install -r <skill>/requirements.txt` (into the
   user's preferred venv; ask where if they care about disk locations).
2. Local land database: if `data/land.sqlite` is missing, land.py falls back to the public Overpass API
   (works, but slow and sometimes busy). For regular use, offer the one-off download (0.9 GB zip, imported
   Asia ≈ 310 MB, world larger) and run it only after the user agrees:
   ```
   curl -L -o land.zip https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip
   python <skill>/scripts/land_import.py land.zip ~/drive-route-map/data/land.sqlite                      # Asia
   python <skill>/scripts/land_import.py land.zip ~/drive-route-map/data/land.sqlite --bbox -180 -90 180 90 # world
   ```
   Then delete the zip and the `extract` folder next to it. Refresh about once a year.

## Workflow

1. **Pin down constraints first** (ask only what memory and the conversation don't answer): who rides when,
   fixed times (flights, bookings), start/end, vehicle rules (plates, permits, cross-border schemes, EV
   charging standard), weather sensitivity. Verify rules that change the route with a web search and cite
   them on the page (closed roads, tolls, permit zones, assisted-driving rules).
2. **Coordinates**: `python <skill>/scripts/geocode.py "Mira Place, Tsim Sha Tsui" "Ocean Park"`. English or
   local-script names match best. Use public landmarks, never a private home address (requests go to OSM).
3. **Spec** (`trips/X/spec.json`): points + segments (+ `near` label points snapped onto a route, `fixed`
   points off-route). One segment per leg you want to colour or measure separately. See the example.
4. **Routes**: `python <skill>/scripts/route.py spec.json build/routes.json`. Read the printed road-name chains:
   - `!! possible U-turn` → a via point snapped to the wrong carriageway or a bridge deck; move it or drop it.
   - `!! snapped N m away` → the point is off-road; fine for an endpoint like an airport, but check.
   - Routers ignore plate/permit rules (e.g. cross-border plates limited to one bridge, closed roads).
     Force legal paths with extra via points and `"bearings": [null, "250,60", null]`.
   - Re-run one leg with `--only KEY`. Times are free-flow; build the timetable with your own buffers.
5. **Land**: main map `python <skill>/scripts/land.py --bbox LON0 LAT0 LON1 LAT1 --out build/land_main.json`
   (auto = local DB when it covers the box, under 1 s; otherwise Overpass). Overview map: same command with
   its own bbox and a coarser `--tol` (about 1/1800 of the bbox width, e.g. 0.0005 for 0.9°).
   Choose the main bbox to fit all stops with ~5% margin; width:height around 1.4–1.9 reads best.
6. **Config** (`trips/X/trip.json`, schema below) then
   `python <skill>/scripts/build_page.py --config trip.json --routes build/routes.json --land build/land_main.json --land-ov build/land_ov.json --out build/index.html`
7. **Look once**: `python <skill>/scripts/shot.py build [planId]` and read `_shot_desktop.png` and
   `_shot_phone.png`. Fix label collisions with marker `o` offsets and `l` sides, then rebuild.
8. **Deliver**: if the environment has a page/artifact publishing tool, publish `build/index.html` there
   (on Windows pass long paths, not 8.3 short ones like `ADMINI~1`); otherwise give the user the file path.
   On a republish, say what changed.
9. Keep the trip folder (spec, config, routes) so the page can be rebuilt or edited later.

## Config schema (trip.json)

```
title, search (one-paragraph page summary, no personal names), lede, credit?, phone_scroll? (0..1)
main: {ext: [lon0, lat0, lon1, lat1]}
legend: [[style, text], ...]             styles: main, main-dash, alt, alt-dash, solo, solo-dash, faint
places: [{p: [lon, lat], t, c: area|water}]
annotations: [{type: warn, p, lines: [..]}, {type: ev, p, t}, {type: pin, p, t, l}]
shared: {NAME: [...]}                     splice into markers/steps with {"use": "NAME"}
plans: [{
  id (ASCII), tab, heading,
  facts: [[value, label]]                 tokens allowed
  segments: [[key, style]], faint: [keys] (other plan's legs, drawn grey)
  inner_keys? (default = segments), inner_extra? km, total_extra_keys? (keys may repeat), vars: {name: value}
  markers: [{id, t, l: r|l|t|b|tl|tr|bl|br, o?: [dx, dy] px offset with leader, style?: main|alt|solo}]
           numbered in this order
  steps: [{t, n?: id or [ids], title, d, km?: [keys], seg?: label for the km}]
}]
overview?: {title, ext, segments: [[key, style]], points: [{id, t, l, style}], labels: [[t, lon, lat]], note, show_main_rect?}
sections: [{h, plans?: [ids], items: [{b, t, plans?: [ids]}]}]
footer: [{t: text} | {a: link text, href}]
```
Tokens in text: `{{km:KEY}}`, `{{sum:A+B}}`, `{{inner}}` (plan km in the main area), `{{total}}` (inner +
total_extra_keys, rounded to 10), `{{var}}` from plan.vars. Point ids come from routes.json `pts`
(segment endpoints, snapped vias, `near`, `fixed`) or config `points`. Pages open at `#plan-ID` to select a plan.

## Lessons that cost time before

- Admin-boundary outlines (e.g. DataV) are too coarse for a city map and are offset (GCJ-02) on the Chinese
  mainland; use the local DB or Overpass coastline for every map.
- Public Overpass returns 502/"at capacity"; land.py retries with backoff.
- The public OSRM demo server is for light use and resets connections under load; route.py retries and
  spaces calls ~1.5 s. For many trips, run your own OSRM and pass `--server`.
- Nominatim allows about 1 request/s; geocode.py waits 1.2 s between queries.
- A via point on a bridge often snaps to the opposite deck and makes a loop; put via points on approach
  roads instead, or use bearings.
- Two stops < ~1 km apart overlap at phone width: give both `o` offsets in opposite directions.
- Chrome headless has a ~500 px minimum window; shot.py uses a 390 px iframe for the phone check.
- On Windows, print Chinese from Python only after `utf8_stdout()` (common.py); consoles default to GBK.
- Map data © OpenStreetMap contributors (ODbL): keep the attribution line in the page footer.
