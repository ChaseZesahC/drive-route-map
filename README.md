# drive-route-map

A [Claude Code](https://docs.claude.com/en/docs/claude-code) skill that turns a self-drive plan into one
self-contained HTML page: real coastline, routes computed on the OpenStreetMap road network, numbered stops,
switchable plan variants (e.g. sunny / rainy day), a timetable with per-leg distances, an overview map and
checklists.

![Example: a one-day drive in Hong Kong](docs/example-map.png)

Open [`docs/example.html`](docs/example.html) in a browser for the full example page (the config is in
[`examples/hk_day/`](examples/hk_day/)).

中文说明见[下方](#中文说明)。

## What you get

- Map geometry is embedded in the page (about 100–150 KB) and nothing loads at runtime, so the page works as
  a local file, on any static host, and inside sandboxed page hosts such as Claude artifacts.
- Light and dark mode, desktop and phone layouts. Clicking a row in the timetable highlights that stop.
- Each trip lives in a small folder (`spec.json` for points and legs, `trip.json` for text and layout), so
  it's easy to tweak a plan and rebuild.

## Install

Requires Python 3.10+, and Chrome, Chromium or Edge for the screenshot check.

```
git clone https://github.com/ChaseZesahC/drive-route-map ~/.claude/skills/drive-route-map
pip install -r ~/.claude/skills/drive-route-map/requirements.txt
```

(Or clone anywhere and symlink/junction the folder into `~/.claude/skills/`. Use a venv if you prefer and tell
Claude which Python to use.)

Then ask Claude something like *"Plan a one-day drive around Hong Kong: pick up friends in Tsim Sha Tsui at
9:30, drop them at the airport by 16:00"*. The skill triggers on route-planning requests in English or
Chinese.

### Optional: local land data (recommended for regular use)

Without it, coastlines come from the public Overpass API, which works but is slow and sometimes busy. With it,
cutting the land for a map takes under a second, offline.

```
curl -L -o land.zip https://osmdata.openstreetmap.de/download/land-polygons-split-4326.zip   # ~0.9 GB
python scripts/land_import.py land.zip ~/drive-route-map/data/land.sqlite                    # Asia, ~310 MB
python scripts/land_import.py land.zip ~/drive-route-map/data/land.sqlite --bbox -180 -90 180 90   # or the world
```

Delete `land.zip` and the `extract` folder afterwards. Set `DRIVE_ROUTE_ROOT` (data and trips folder,
default `~/drive-route-map`) or `DRIVE_ROUTE_DB` (database path) to put things elsewhere.

## How it works

| Step | Script | Notes |
|---|---|---|
| Coordinates | `geocode.py` | Nominatim, 1 request per 1.2 s |
| Routes | `route.py` | OSRM; prints the road-name chain of every leg and flags U-turns and off-road snaps. Force legal paths with via points and bearings |
| Land | `land.py` | Local database, else Overpass coastline stitched into land polygons |
| Page | `build_page.py` | Injects config and geometry into `templates/route_page.html` |
| Check | `shot.py` | Desktop and 390 px phone screenshots |

[`SKILL.md`](SKILL.md) has the full workflow and the config schema.

## Data, services and limits

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. The generated
  page carries this attribution; keep it.
- Routing uses the public [OSRM demo server](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server)
  by default. It is meant for light use: a trip takes a dozen requests, spaced 1.5 s apart. For heavy use,
  run your own OSRM and pass `--server`.
- Geocoding uses [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) (max 1 request/s).
  Use public landmarks, not home addresses.
- Routers don't know plate, permit or local driving rules. The skill tells Claude to check them and force
  legal paths, but check the result yourself and follow on-road signs and navigation on the day.

## License

Code: MIT (see [LICENSE](LICENSE)). The example page and image contain OpenStreetMap data (ODbL).

---

## 中文说明

一个 Claude Code 技能:把自驾行程做成一个独立的 HTML 页面,包括真实海岸线、按 OpenStreetMap 路网算出的走线、编号站点、可切换的方案(比如晴天版/雨天版)、带每段公里数的时间表、过境小地图和出发前清单。

**安装:** 把仓库克隆到 `~/.claude/skills/drive-route-map`,再 `pip install -r requirements.txt`。然后直接对 Claude 说"帮我规划一下香港一日自驾,9:30 在尖沙咀接朋友,16:00 前送到机场"之类的话即可触发。

**本地陆地数据(可选,常用建议装):** 按上面的命令下载 OSM 陆地多边形(约 0.9 GB),导入亚洲部分约 310 MB。不装也能用,海岸线会改从 Overpass 公共接口取,慢一些。

**注意:** 路线引擎不知道车牌和通行规定(比如粤车南下只能走港珠澳大桥、大屿山南部封闭道路不能进),技能会让 Claude 查证并强制改走合规路线,但出发前请自己核对,当天以路牌和手机导航为准。地图数据 © OpenStreetMap contributors(ODbL),页面页脚的署名请保留。
