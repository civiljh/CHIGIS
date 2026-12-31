<div align="center">

<h1>CHIGIS</h1>

<p><b>Cultural Heritage Intelligence Geographic Information System</b><br>Gyeongju Preliminary Cultural Heritage Risk Assessment GIS</p>

<p>Experimental · Public demo · Research prototype</p>

<p><a href="README.md">English</a> · <a href="README.ko.md" lang="ko">한국어</a></p>

<p><b><a href="https://chigis-deploy.onrender.com">Open the live site</a></b></p>

<p><sub>It runs on a free server, so the first visit after a quiet spell takes about a minute to load.</sub></p>

</div>

<img alt="The first screen: overall risk for the whole of Gyeongju in five color classes" src="docs/images/map.en.webp" width="100%">

<p align="center">
<a href="#what-it-does">What it does</a> ·
<a href="#known-limits">Known limits</a> ·
<a href="#quick-start">Quick start</a> ·
<a href="#documents">Documents</a> ·
<a href="#data-sources-and-licenses">Data and licenses</a>
</p>

CHIGIS is an experimental, web-based GIS that helps decide where in Gyeongju, South Korea, a preliminary cultural heritage survey should come first. It combines public map data into relative spatial indicators, and shows data confidence and model sensitivity separately. It is meant for exploratory screening and research. It does not confirm where archaeological sites are, estimate the probability of finding one, or replace official heritage surveys and regulatory decisions.

The colors rank places within Gyeongju by survey priority. They are not the probability of finding a site.

## Take a look

<table>
<tr>
<td width="50%" valign="top"><img alt="A cell in Gampo with its risk, data confidence and prediction uncertainty shown separately" src="docs/images/cell-detail.en.webp" width="100%"><br><b>One cell, three separate measures.</b> Risk, data confidence and prediction uncertainty are never merged, and places with weak evidence say so.</td>
<td width="50%" valign="top"><img alt="The review of a made-up development zone" src="docs/images/zone-review.en.webp" width="100%"><br><b>Reviewing a development zone.</b> Draw a zone, enter the plan, and see what to check first. The zone in the picture is made up.</td>
</tr>
</table>

<img alt="Three alternatives of an example plan with made-up zones, side by side" src="docs/images/alternatives.en.webp" width="100%">

**Comparing development alternatives.** Group zones into alternatives and read them side by side. The small print is the difference from the baseline. There is no ranking. The picture shows the built-in example plan, whose zones are made up.

<img alt="Changes in land use between a 1936 map and today" src="docs/images/oldmap-change.en.webp" width="100%">

**Reading an old map.** AI read the symbols on a topographic map revised in 1936–1937 and compared the land use with today. Experts have not checked the reading, and it is not used in the risk index.

<sub>Maps and data in the pictures: Korea Heritage Service, © OpenStreetMap contributors, © OpenMapTiles (OpenFreeMap), Copernicus WorldDEM-30, ESA WorldCover 2021, Stanford Libraries (original: Government-General of Korea, Japanese Land Survey Department). See <a href="#data-sources-and-licenses">Data sources and licenses</a> for the terms.</sub>

## What it does

- **Map**: Move and zoom around Gyeongju, choose a basemap, and read coordinates and scale. If the basemap server is down, the map switches to a plain background and keeps working.
- **Find by address**: Enter a Korean road-name address, lot number or building name to go there. If the building's position is not known, the map shows an estimated circle or the extent of the neighborhood, and says so. This needs [address data that you build first](#find-a-place-by-address).
- **Analysis results**: View overall risk, risk by heritage type, environmental similarity, data confidence and prediction uncertainty one at a time, in five classes or as a continuous scale, with designated areas, rivers and the city boundary on top. Click the map to see the three measures for that 100 m cell.
- **Evidence for a score**: The panel of a selected cell shows the conditions behind each type's score, how much heritage lies in those conditions, why confidence was reduced, which data could not be used, and the limits and sources. How the method was tested, and how machine learning models and a pretrained satellite model compared, is under "Limitations" in "Info".
- **Development zones**: Draw a polygon, circle or freehand shape, or make a zone from an address or coordinates. Edit it, enter the development conditions and analyze it. You see the three measures inside and around the zone, the area that may be excavated, overlapping designated heritage, and points to check in the law. Zones are stored **only in your browser**.
- **Zone files**: Import polygons saved as longitude/latitude (EPSG:4326) GeoJSON from QGIS and similar tools, and export a zone's shape, conditions and analysis summary as GeoJSON. Imported files are read in the browser and are not uploaded. The attributes are described in the [zone file format](docs/API.md#8-구역-파일-geojson).
- **Zone comparison**: Put the three measures, designated heritage, development impact and points to check for two or three analyzed zones side by side in one table. It gives no ranking or recommendation.
- **Development alternatives**: Group several zones and their development conditions into alternatives, up to six in a plan, and see them side by side on one screen (`/alternatives/`). Overlapping land and the same heritage site are counted once. Choose a baseline to see the differences, keep an earlier state as a version, and save or load a plan as a file. Plans are stored **only in your browser**. There is no ranking, total score or recommendation. Make zones on the map first, then open the screen from the zone panel or the "More" menu. If you have no zones yet, the screen offers an example plan with made-up zones.
- **Report**: Open a preliminary review report for an analyzed zone in a new tab, add your comments, and save it as a PDF from the browser's print dialog.
- **Historical map (optional)**: Lay the 1:50,000 topographic map revised in 1936–1937 over today's map with adjustable opacity. It is for viewing only. You need to [build it](#historical-map-overlay-optional) first.
- **Old map alignment (optional, trial)**: Compare the current way of aligning the old map with an automatic one on a single screen (`/georef/`), including offsets and an error map. You can switch control points off, move them, add new ones and recalculate. You need to [build it](#automatic-old-map-alignment-optional-trial) first.
- **Old map reading (optional)**: Switch between the 1936 land use read by AI, the present land and the change between them (`/oldmap/`). It shows how the city as a whole changed and how closely the reading matches the labels, with 90% ranges. You need to [build it](#old-map-reading-optional) first.
- **Heritage connections (optional)**: See which people, temples and books a heritage site's description mentions, and which sites lie nearby (`/graph/`). You need to [build it](#knowledge-graph-optional) first.
- **Data quality and terms of use**: One screen (`/quality/`) lists the source, retrieval date, terms and check results of every dataset, and the data that could not be included. There is no combined quality score.
- **More**: One menu lists every other screen, in the toolbar and in the header of each screen. Screens without results are left out.
- **Info**: One panel holds the guide, cautions, limitations, notes about the maps, and data sources.
- **English and Korean**: The site **opens in English**, and the EN/KO switch at the top right changes the language. Your map position and zones stay as they are, and the browser remembers your choice. English names of heritage sites and laws are unofficial.

Risk, data confidence and prediction uncertainty are **different values** and are never combined. The method and the test results are in the [model card](docs/MODEL_CARD.md).

## What it does not do

- It **does not pinpoint** undiscovered heritage.
- It makes no permit, preservation or legal decisions. Those belong to the responsible authorities and experts.
- The risk index is **reference material** for setting survey priorities. It is neither the probability of finding a site nor a measure of prediction accuracy. A low score does not mean that nothing is there.

## Known limits

- **In testing, it could not be shown to beat a simpler method.** When some heritage sites were left out and the index was recalculated, the top 15% of the area by risk contained 48.3% of the sites left out (90% range 27.7–61.8%). That is more than chance (15%), but using only the distance to known heritage gave 54.1% (26.3–70.4%). The index does help to rule out low-priority land: the top 65% of the area contained 95.0% of the sites, against 85.4% for distance alone.
- **It works poorly far from known heritage.** In a test with no known heritage within 5 km, the top 15% of the area contained only 4.4% (2.0–8.2%) of the sites, which is worse than chance.
- **The evidence is designated and registered heritage only.** Undesignated sites and excavation records are not included. Land that has not been surveyed is not treated as land without heritage.
- **The 100 m cell is a unit of calculation**, not a positional accuracy.
- **There is no login.** Only the size of a request and the number of calculations running at once are limited.

These figures come from analysis `R1-cae9fed240`. The [model card](docs/MODEL_CARD.md) has the test method and full tables, and [known limitations](docs/KNOWN_LIMITATIONS.md) lists the rest.

## Requirements

- git
- [uv](https://docs.astral.sh/uv/), which manages the Python 3.13 environment and packages for the backend. You do not need to install Python yourself.
- Node.js 22.22.2, 24.15, or 26 or later (with npm), to build the screens.
- An internet connection, to install packages and download data. The basemap is an external service.
- About 1.7 GB of disk space: 0.9 GB for backend packages, 0.7 GB for frontend packages, and 0.1 GB for data and results. The uv and npm download caches and the test browser (Chromium, about 0.7 GB) are extra.

**Tested on** Ubuntu 26.04.1 under WSL2 on Windows (12 cores, 12 GB of memory for WSL) with uv 0.13.10, Node.js 26.13.1 and npm 11.20.0. uv, Node.js and the test browser were already installed on that PC. **Not tested on** Windows directly (PowerShell), macOS, other Linux distributions, Firefox, Safari, or a real phone.

## Quick start

```bash
git clone https://github.com/civiljh/CHIGIS.git
cd CHIGIS/backend
uv sync --locked            # install the backend
uv run chigis fetch         # download the data
uv run chigis build         # build the analysis results
uv run python -m chigis.address  # build the address search data
cd ../frontend
npm ci                      # install the frontend packages
npm run build               # build the screens
cd ../backend
uv run chigis serve         # start the server; press Ctrl+C to stop
```

Open <http://127.0.0.1:8000> in a browser. It worked if the map of Gyeongju is colored by risk and the status bar at the bottom shows an analysis ID and "Analysis data ready".

Times were measured on 2026-12-23 in a freshly cloned folder on a Linux file system.

| Command | Time | Conditions |
|---|---|---|
| `uv sync --locked` | under 1 s | packages already in the uv cache |
| `uv run chigis fetch` | 26 s | details of the 242 heritage sites already downloaded; about 8 minutes from scratch ([details](#download-the-data)) |
| `uv run chigis build` | 3 min 5 s | peak memory about 1.3 GB |
| `uv run python -m chigis.address` | 39 s | 2026-12-24, limited to 4 CPUs |
| `npm ci` | 10 s | packages already in the npm cache |
| `npm run build` | 9 s | |
| `uv run chigis serve` | reachable within 2 s | |

A first installation also has to download the packages. That time was not measured.

## Installation

`uv sync --locked` in `backend` installs exactly what is in `uv.lock`, and `npm ci` in `frontend` installs exactly what is in `package-lock.json`. See [frontend/README.md](frontend/README.md) for the development server and folder structure.

## Download the data

Run these in the `backend` folder.

```bash
uv run chigis fetch                              # download only what is missing
uv run chigis fetch --only khs_designated_boundary
uv run chigis fetch --help                       # all options
```

- It downloads the Korea Heritage Service's designated areas, protection zones and heritage classes, the city boundary and rivers, elevation, land cover, and the address search data. It checks them and records their sources. They are saved in `data/raw/` and are not committed.
- The first run requests details for 242 heritage sites one by one, with at least 1.5 seconds between requests to keep the load on the Korea Heritage Service's server low. At a measured 1.9 seconds per request, that comes to about 8 minutes. Responses are kept, so later runs request only what is missing.
- If the server refuses, the command stops at once. What was downloaded stays, so wait at least 30 minutes and run the same command to continue.
- The boundary, rivers, addresses, building positions and roads are built from snapshots in the repository (`data/snapshots/`). For elevation and land cover, only the Gyeongju area is read from public archives (about 19 MB).
- The terms of use and check results are in the [data catalog](docs/DATA_CATALOG.md), on the "Data quality and terms of use" screen (`/quality/`), and at `GET /api/v1/datasets`.

### Check whether the data has changed

```bash
uv run chigis check-updates                      # have the boundaries or the heritage list changed since the download?
uv run chigis check-updates --again              # check again even if the last check was less than 20 hours ago
```

- It compares the source with what `chigis fetch` downloaded, using only two requests to the Korea Heritage Service (about 400 KB for boundaries and 1.6 MB for the list).
- It prints the names and codes of the sites that changed and what to do next. **It does not change your data or analysis.** A new analysis can change the analysis ID and the scores, so a person decides whether to apply the update.
- Exit codes: 0 (no change), 3 (changed), 2 (refused by the server), 1 (any other error).
- Downloaded files and results stay in `data/updates/` (about 2 MB each time). You can delete them.
- Elevation and land cover are fixed editions, and the boundary, rivers and address data come from copies in the repository, so they are not checked.

To check every day, schedule the command. Replace `<repo>` with the real path. These two examples have not been run as scheduled jobs.

cron on Linux or WSL (one line in `crontab -e`):

```
0 9 * * * cd <repo>/backend && $HOME/.local/bin/uv run chigis check-updates >> $HOME/chigis-check-updates.log 2>&1
```

Windows Task Scheduler running the command in WSL (once, in PowerShell):

```powershell
$action = New-ScheduledTaskAction -Execute 'wsl.exe' -Argument '-e bash -lc "cd <repo>/backend && uv run chigis check-updates >> ~/chigis-check-updates.log 2>&1"'
$trigger = New-ScheduledTaskTrigger -Daily -At 09:00
Register-ScheduledTask -TaskName 'CHIGIS check-updates' -Action $action -Trigger $trigger
```

## Analysis

Run these in the `backend` folder.

```bash
uv run chigis build                              # build the grid, risk, test results and map data in data/build/
uv run chigis build --help                       # all options
uv run chigis model-card                         # rewrite the model card (docs/MODEL_CARD.md) from the results
uv run chigis compare-models                     # optional: compare with random forest and XGBoost, writes docs/MODEL_COMPARISON.md
```

- It took 3 minutes 5 seconds on the test PC. Progress is shown in five steps.
- It needs all five of these from `chigis fetch`: heritage boundaries, heritage attributes, city boundary and rivers, elevation, and land cover. If a file is missing, it names the file and stops, and the previous results stay as they were.
- The same data and settings give the same analysis ID and scores. As of 2026-12-23 the ID is `R1-cae9fed240`. It can change if the source data changes.
- `chigis compare-models` is optional. It does not change the risk index. The comparison goes into [model comparison](docs/MODEL_COMPARISON.md) and under "Limitations" in "Info" (which leaves it out if you have not run it). It took about 8 minutes on the test PC alongside other work, with a peak of about 2.5 GB of memory across all processes.

### Find a place by address

This builds the table that finds places by road-name address, lot number or building name. It is not used in the risk index. Without it, a search tells you how to build it. Run it in `backend` after `chigis fetch`.

```bash
uv run python -m chigis.address                  # positions for 77,855 addresses in data/address/
uv run python -m chigis.address --entrances <file>  # if you have the official location summary database
```

- **The building's position is known for only 14% of addresses.** That is how many buildings have coordinates in openly available data. Another 65% are estimated from the shape of the road and the building number and shown as a circle of 150, 300 or 500 m, and for 20% only the neighborhood is known. When a position is estimated, click the actual place on the map.
- **For exact positions**, apply for the "위치정보요약DB" (location summary database, Gyeongsangbuk-do) at the [address industry support service](https://business.juso.go.kr) and pass the file with `--entrances`. The service verifies your identity and reviews your purpose. Do not commit the file. This option was written from the format description and tested with made-up samples, not with a real file.
- Searches run inside your own server. The address you enter is not sent elsewhere or logged, and no internet connection is needed.
- [ADR-0013](docs/DECISIONS/0013-address-search.md) explains how positions were set and checked.

### Historical map overlay (optional)

Lays a 1:50,000 topographic map, surveyed in 1914–1915 and revised in 1936–1937, over today's map. It is not used in the risk index, and everything else works without it. Run it in `backend` after `chigis build`.

```bash
uv run chigis fetch --only stanford_topo50k_1936 # download four sheets from Stanford Libraries (about 46 MB)
uv run python -m chigis.histmap                  # build map tiles in data/histmap/ (13 MB)
```

- On the test PC the download took about 40 seconds (four requests) and the build 2 minutes 23 seconds, with a peak of about 1.4 GB of memory.
- Reload the page and "Historical map" appears in the "Layers" panel. You do not need to restart the server.
- Positions on the old map can be off by tens of meters (median 32 m and at most 68 m, measured at 11 mountain peaks). It does not cover the northern, southern and western edges of the city.

### Knowledge graph (optional)

Builds links between heritage sites and people, temples and books, and between heritage sites, from their names, descriptions, designated areas and protection zones. It is not used in the risk index, and everything else works without it. Run it in `backend` after `chigis build`.

```bash
uv run python -m chigis.graph                    # build data/graph/graph.json
```

- PostGIS is not required. Spatial links are calculated with Shapely.
- If you have PostGIS, run `uv sync --group postgis`, set `CHIGIS_DATABASE_URL`, and run the command. It loads the shapes and links into the `chigis_graph` schema and calculates the spatial links in SQL. If the result differs from Shapely's, it stops without writing a file. The database must already have the PostGIS extension. Only tables in the `chigis_graph` schema are dropped and recreated.
- The connection address can contain a password, so screens and error messages show only the host and database name. Do not commit `.env`.
- Running `uv sync` again without the group removes the PostGIS driver (psycopg).
- SQL examples that combine text links and spatial links are in `backend/src/chigis/graph/sql/examples.sql`.

Afterwards, "Explore heritage connections" appears in the "More" menu and the "Info" panel, and "Explore connections" next to each heritage site in cell and zone results. Both open `/graph/` in the same window.

- Pick a heritage site, person, temple or book to see the names in its description, the sites that overlap it or lie within 500 m, the sentences behind each link, and their positions. You can also look for a path to another item.
- A line means that a name is mentioned or that two sites are close. It does not prove a historical relationship or a shared period.

### Automatic old map alignment (optional, trial)

Finds control points for the old map automatically by matching its contour lines with elevation data, compares seven coordinate transformations, and builds a trial map and an error map. It is not used in the risk index or in the "Historical map" layer. It needs the old map (`uv run chigis fetch --only stanford_topo50k_1936`) and `chigis build`. Run it in `backend`.

```bash
uv run python -m chigis.georef                   # build georef.json and georef.pmtiles in data/georef/
```

- It took 3 minutes 35 seconds on the test PC (limited to 4 CPUs), with a peak of about 1.4 GB of memory. The results take about 14 MB.
- At the end it prints the number of control points per sheet, the comparison of transformations, and a verdict measured at separately chosen peaks. [ADR-0009](docs/DECISIONS/0009-automatic-georeferencing.md) explains how to read them.

Afterwards, "Align the old map (trial)" appears in the "More" menu, and "Compare with another alignment (trial)" under the historical map on the map screen. Both open `/georef/` in the same window. The second link shows only if the [historical map](#historical-map-overlay-optional) has been built too.

- Under "View", switch between the current method and the trial, and turn on the arrows (20 times the actual offset), the error map and the check points. The verdict and tables are always shown.
- Under "Edit control points", choose a sheet, switch points off, move or add them, and press "Recalculate" to get new offsets for the seven transformations. The picture of the old map does not change.
- Edited control points are not saved. You can download them as a `.points` file in the format QGIS reads (it has not been opened in QGIS itself).

### Old map reading (optional)

Finds the vegetation symbols on the topographic map revised in 1936–1937, reads the old land use of each 100 m cell (rice paddy, dry field and yard, village, forest, wasteland, sand and waterside), and compares it with today's land cover (ESA WorldCover 2021). The labels used to check the reading were made by AI looking at the map and **have not been reviewed by experts.** It does not look for symbols of heritage or archaeological sites, and it is not used for risk, confidence or uncertainty. It needs the old map (`uv run chigis fetch --only stanford_topo50k_1936`), `chigis build`, and the automatic alignment above. Run it in `backend`.

```bash
uv run python -m chigis.oldmap --jobs 2          # build oldmap.json and two tile files in data/oldmap/
```

- `--jobs` is the number of processes that share the sheets (default 1). The result is the same for any number. It took 13 minutes on the test PC (limited to 4 CPUs, `--jobs 2`), with a peak of about 2.5 GB of memory.
- At the end it prints the results on the test cells and the shares for the whole city. [ADR-0012](docs/DECISIONS/0012-oldmap-reading.md) explains how to read them.

Afterwards, "Land use read from the 1936 map" appears in the "More" menu, in the "Info" panel and under the historical map on the map screen. It opens `/oldmap/` in the same window.

- Switch between "Old land use", "Present land" and "Change". White stripes mark cells with low certainty, and changes are shown only where certainty is high.
- Click a cell to see its values. You can also overlay the old map image and the symbols that were found (from zoom 12).
- The cell counts in the legend are counted from the map. For shares of the city, use "Whole city", which was measured on random cells.

### Satellite embedding comparison (optional)

Trains a small classifier on a public pretrained satellite embedding (AlphaEarth Foundations 2021, CC BY 4.0) and the positions of designated heritage in Gyeongju, and compares it with the current risk index under the same conditions. It does not modify the model that made the embedding or the risk index. Run it in `backend` after `chigis build`.

```bash
uv run chigis fetch --only aef_embeddings_2021   # downloads about 1.3 GB (1.1 GB on disk)
uv run python -m chigis.embedding --jobs 4       # writes docs/EMBEDDING_COMPARISON.md and data/embedding/embedding.json
```

- On the test PC the download took 10 minutes 29 seconds and the build 2 minutes 10 seconds (limited to 4 CPUs), with a peak of about 1.9 GB of memory across all processes.
- The results are in [satellite embedding comparison](docs/EMBEDDING_COMPARISON.md). If `data/embedding/embedding.json` exists, they also appear under "Limitations" in "Info".

## Build the screens

```bash
cd frontend
npm run build                                    # build the static site in frontend/out
```

- The backend serves `frontend/out` at `/`. It checks the folder once at startup, so restart the server after a build.
- To change the basemap address, see the [environment variables in frontend/README.md](frontend/README.md#환경변수).

## Run

```bash
cd backend
uv run chigis serve                              # http://127.0.0.1:8000
uv run chigis serve --port 9000                  # another port
uv run chigis serve --reload                     # for development: restart when the source changes
uv run chigis serve --help                       # all options
```

Check the status from another terminal.

```bash
curl http://127.0.0.1:8000/api/v1/health
# {"status":"ok","app":"CHIGIS","version":"0.1.0","data_ready":true,"time":"…"}
```

- `data_ready` is `true` when `data/build/manifest.json` exists and contains an `analysis_id`.
- By default the server accepts connections only from this PC (`127.0.0.1`). It has no login, so before you open it to the internet, read the [decision record for the public server](docs/DECISIONS/0015-public-server.md) and [known limitations](docs/KNOWN_LIMITATIONS.md).
- Interactive API documentation is at `/api/docs` (it loads scripts from an external CDN, so it needs the internet; the server itself provides the schema at `/api/openapi.json`). The formats are described in the [API document](docs/API.md).
- Paths that start with `/api` never fall through to the screens. They answer with a JSON error.

## Demo

The [demo script](docs/DEMO_SCRIPT.md) (5–7 minutes) has the steps, what you see and what to say. An automated test goes through the same steps beforehand.

```bash
cd frontend
npx playwright install chromium                  # first time only
npm run e2e:demo                                 # check the demo steps against the real server and results
```

- It needs the built screens (`npm run build`) and the analysis results (`data/build`). If they are missing, it says what to run and stops.
- The test starts its own server on port 8132 and compares the figures on screen with the API responses. Its two tests take about 2 minutes 20 seconds.
- The first test uses the real basemap and needs the internet. Without it, run only the second with `npm run e2e:demo -- -g 끊겨도`.
- If Chromium does not start on Linux because system libraries are missing, use `npx playwright install-deps chromium` (needs administrator rights). The test PC already had them, so this command was not tried.

### Move the demo to another PC

Clone the repository on the new PC and copy four folders from the old one. You can then skip the download, the analysis and the screen build.

```bash
git clone https://github.com/civiljh/CHIGIS.git
cd CHIGIS/backend
uv sync --locked                                 # needs the internet (or a uv cache)
# copy data/build, data/address, data/raw and frontend/out from the old PC to the same places in CHIGIS, then
uv run chigis serve                              # http://127.0.0.1:8000
```

- Use folders built from the same version (commit) of the code.
- On 2026-12-23, before address search existed, the other three folders (`data/build`, `data/raw`, `frontend/out`) were copied into a fresh clone, and the second demo test passed with the network fully disconnected. That was on the same PC. It has not been tried on a different one.
- If you built the historical map or other optional results, copy `data/histmap`, `data/graph`, `data/georef`, `data/oldmap` and `data/embedding` too.
- The map and analysis work without `data/raw`, but the "Data quality and terms of use" screen then shows "Not retrieved yet".
- You do not need Node.js just to give the demo. To run `npm run e2e:demo` on the new PC, first run `npm ci` and `npx playwright install chromium` in `frontend` (needs the internet).

## Settings

Nothing is required. To change a default, use an environment variable or a `.env` file in the repository root (copy `.env.example`). Empty values are ignored. Command-line options come first, then environment variables, `.env` and the defaults.

| Variable | Default | Meaning |
|---|---|---|
| `CHIGIS_DATA_DIR` | `data/` in the repository | Data folder |
| `CHIGIS_FRONTEND_DIR` | `frontend/out/` in the repository | Folder with the built screens |
| `CHIGIS_HOST` | `127.0.0.1` | Server address |
| `CHIGIS_PORT` | `8000` | Server port (1–65535) |
| `CHIGIS_MAX_BODY_KB` | `512` | Largest request body in KB. Anything larger gets a 413 |
| `CHIGIS_MAX_CALCULATIONS` | `2` | Number of calculations that may run at once. Further requests get a 429 |
| `CHIGIS_PRELOAD` | `false` | If `true`, load the results and the address index at startup instead of on first use |
| `CHIGIS_DATABASE_URL` | empty | PostGIS connection address for the spatial links of the [knowledge graph](#knowledge-graph-optional). If empty, no database is used |

Relative paths start from the folder where you run the server, so absolute paths are safer. The defaults are worked out for a development environment made with `uv sync`, which is linked to the source folder. The basemap address (`NEXT_PUBLIC_BASEMAP_STYLE_URL`) is fixed when the screens are built and is described in [frontend/README.md](frontend/README.md#환경변수).

## Troubleshooting

| Symptom | What to do |
|---|---|
| No risk colors on the map, and "There is no analysis data yet" | `data/build` is missing or its files do not match. In `backend`, run `uv run chigis fetch` and `uv run chigis build`, then reload the page. |
| `http://127.0.0.1:8000` returns a 503 instead of the screen | `frontend/out` is missing. Run `npm run build` in `frontend` and restart the server. |
| The server does not start because the port is in use | Use another port, for example `uv run chigis serve --port 9000`. |
| `chigis fetch` stops because the server refused | Wait at least 30 minutes and run the same command to continue. |
| Only a plain background, no basemap | The external basemap server could not be reached. The analysis still works, and you can press "Try again". |
| Installing and building are very slow in WSL | Clone into a Linux folder (such as `~/CHIGIS`) instead of `/mnt/c`. |

## Checks

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest -q

cd ../frontend
npm run lint && npm run typecheck && npm run test
npx playwright install chromium                  # first time only
npm run build && npm run e2e                     # browser tests (made-up analysis data, port 8123)
npm run e2e:demo                                 # demo steps (real analysis results, port 8132)
```

On the test PC, limited to 4 CPUs, the backend checks took about 4 minutes 20 seconds, the frontend checks 40 seconds, the browser tests 3 minutes 10 seconds and the demo test 2 minutes 20 seconds (2026-12-24). [Test results](docs/TEST_RESULTS.md) has the outcomes and what could not be checked.

## Documents

These documents are in Korean.

- [Demo script](docs/DEMO_SCRIPT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Design decisions (ADR)](docs/DECISIONS/): the "기획서" (plan) and "개발 규칙" (development rules) they mention are internal documents that are not in this repository.
- [Data catalog](docs/DATA_CATALOG.md)
- [Model card](docs/MODEL_CARD.md)
- [Model comparison](docs/MODEL_COMPARISON.md): compared with random forest and XGBoost
- [Satellite embedding comparison](docs/EMBEDDING_COMPARISON.md): compared with a classifier trained on a pretrained satellite embedding
- [Reproducing the analysis](docs/REPRODUCIBILITY.md): versions, input hashes and steps, with an English summary
- [Test results](docs/TEST_RESULTS.md): results from a fresh clone, and what could not be checked
- [Changelog](docs/CHANGELOG.md): changes that affect users, with an English summary
- [API](docs/API.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)

## Data sources and licenses

| Data | Provider | Terms of use | Required notice |
|---|---|---|---|
| Designated areas and protection zones | Korea Heritage Service (국가유산청) | Listed as "이용허락범위 제한 없음" (no restriction on use) on the Korean public data portal; the KOGL type was not confirmed | 출처: 국가유산청 |
| Heritage list and detailed attributes | Korea Heritage Service (국가유산청) | Not confirmed (not redistributed) | 출처: 국가유산청 |
| City boundary and rivers | OpenStreetMap contributors | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | © OpenStreetMap contributors |
| Elevation | Copernicus DEM GLO-30 (European Union Copernicus / ESA) | [Copernicus WorldDEM-30 terms](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf) | The two sentences below |
| Land cover | ESA WorldCover 2021 | CC BY 4.0 | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium |
| Addresses and lot numbers (address search) | Ministry of the Interior and Safety, road-name addresses | Listed as "이용허락범위 제한 없음" (no restriction on use) on the Korean public data portal | 출처: 행정안전부 도로명주소 |
| Building positions (address search) | Small Enterprise and Market Service, shop data | Listed as "이용허락범위 제한 없음" (no restriction on use) on the Korean public data portal | 출처: 소상공인시장진흥공단 상가(상권)정보 |
| Road shapes and building numbers (address search) | OpenStreetMap contributors | [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | © OpenStreetMap contributors |
| Basemap (display only) | OpenFreeMap | Free ([terms](https://openfreemap.org/tos/)) | OpenFreeMap © OpenMapTiles Data from OpenStreetMap |
| Historical map (display only, optional) | Stanford Libraries (original: Government-General of Korea, Japanese Land Survey Department) | [Public Domain Mark 1.0](https://creativecommons.org/publicdomain/mark/1.0/) | None required; the screen names the provider |
| Satellite embedding (comparison only, optional) | Google / Google DeepMind, AlphaEarth Foundations 2021 (distributed on [Source Cooperative](https://source.coop/tge-labs/aef)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind. |

Required notices for the Copernicus DEM (original text):

> produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved

> The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30

"Info", the analysis results and the report show the notices and retrieval dates of the data used. `data/snapshots/` in this repository contains OpenStreetMap data (© OpenStreetMap contributors, ODbL 1.0). See the [data catalog](docs/DATA_CATALOG.md) for details.

The code is under the MIT License. See [LICENSE](LICENSE).
