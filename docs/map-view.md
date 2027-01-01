# Setting up the route map

After an answer from the route tool, a **Show map** button opens the route on a map beside the chat. The map is a file on your own computer, so it works without the internet once it is set up.

Without this setup, the button still shows the route line, but on an empty background.

**Before you start:** set up the [route data](route-data.md) first. The map is made from the same `osrm/data/map.osm.pbf` file. Commands work in PowerShell, macOS and Linux.

## How it works

| Part | What it does |
|---|---|
| [Planetiler](https://github.com/onthegomap/planetiler) | Turns the map data into one file of small map squares (tiles). Runs once |
| `india.pmtiles` | The map file. It has shapes and names, but no colors |
| Backend, `/map/tiles` | Sends the browser only the small parts of the file it asks for |
| [MapLibre](https://maplibre.org/) | Draws the map in the browser, using the colors in `frontend/src/mapStyle.ts` |

The route line and the markers are drawn on top, so the same map file works for every route.

## What you need

- Docker, with about 6 GB of memory available to it.
- Free disk space of 5 to 10 times the size of your `.osm.pbf` file while it runs.

On a laptop with 8 processor threads, using the 1.6 GB map of India:

| Area | Time | Map file |
|---|---|---|
| All of India | 14 minutes | 1.7 GB |
| Western India only | 7 minutes | 550 MB |

## 1. Create the compose file

Create the folder `maps` in the root of the repository, next to `osrm`. It is ignored by Git. Save this in it as `docker-compose.yml`:

```yaml
# Creates the offline map for the "Show map" button. Nothing here stays running.
# Run these once, from this folder:
#   docker compose run --rm build-map     make the map file (uses the map in ../osrm/data)
#   docker compose run --rm get-fonts     download the letters for place names
# Setup guide: docs/map-view.md
name: workbench-maps

services:
  build-map:
    image: ghcr.io/onthegomap/planetiler:latest
    profiles: ["setup"] # so that "docker compose up" does not start it
    environment:
      JAVA_TOOL_OPTIONS: "-Xmx4g" # about half the size of the map, or more
    command: >-
      openmaptiles
      --osm-path=/osm/map.osm.pbf
      --output=/data/india.pmtiles
      --download-dir=/data/sources
      --tmpdir=/data/tmp
      --languages=en
      --transliterate
      --exclude-layers=poi,housenumber,building
      --force
    volumes:
      - ../osrm/data:/osm:ro # the original map cannot be changed
      - ./data:/data

  get-fonts:
    image: curlimages/curl:latest
    profiles: ["setup"]
    user: root # so that it can write to the folder on Linux
    command:
      - "-fL"
      - "--create-dirs"
      - "-o"
      - "/data/fonts/regular/#1.pbf"
      - "https://raw.githubusercontent.com/protomaps/basemaps-assets/main/fonts/Noto%20Sans%20Regular/{0-255,256-511,512-767,768-1023,7680-7935,8192-8447}.pbf"
      - "-o"
      - "/data/fonts/medium/#1.pbf"
      - "https://raw.githubusercontent.com/protomaps/basemaps-assets/main/fonts/Noto%20Sans%20Medium/{0-255,256-511,512-767,768-1023,7680-7935,8192-8447}.pbf"
    volumes:
      - ./data:/data
```

Change these lines if needed:

- `--osm-path`: the name of your map file in `osrm/data`.
- `--output`: a name that says which area it is.
- `--bounds`: add this line for a smaller area, as west, south, east, north. For example, `--bounds=68.0,14.5,81.0,24.8` covers Gujarat, Maharashtra, Goa and the north of Karnataka. Routes outside it have no background.
- `-Xmx4g`: the memory limit. Use at least half the size of the map file.

## 2. Create the map

Run this from the `maps` folder:

```bash
docker compose run --rm build-map
```

The first run also downloads about 860 MB of coastlines, lakes and borders into `maps/data/sources`, and keeps them for next time. It is finished when it says `Wrote data/india.pmtiles`.

## 3. Download the letters

A map draws place names itself, so it needs the shapes of the letters (1.2 MB):

```bash
docker compose run --rm get-fonts
```

## 4. Check it

Start the backend and frontend, ask "How far is Kalyan from Dapodi by bike?", and choose **Show map** below the answer. Nothing needs to be added to `.env` if you used the file name above.

For another name or place, set `MAP_FILE` in `backend/.env` and restart the backend. The path starts from the `backend` folder:

```dotenv
MAP_FILE=../maps/data/western-india.pmtiles
```

The `fonts` folder must be next to the map file.

## Good to know

- **Answers from before this feature have no button.** Ask again to get one.
- **Buildings, shops and house numbers are left out** to keep the file small. To add them, change `--exclude-layers` and add a layer to `mapStyle.ts`.
- **Keep the credit on the map.** OpenMapTiles and OpenStreetMap require it.
- **To update the map,** run step 2 again after downloading new map data.

## If something goes wrong

| Problem | Fix |
|---|---|
| "No background map has been set up yet" | Check that the `.pmtiles` file is in `maps/data`, or set `MAP_FILE`. |
| The map has no place names | Run step 3 again. |
| The route is on an empty area | It runs outside the area of your map file. Create a larger map. |
| The map stays empty, with the route missing too | Stop `npm run dev` and start it again. It copies a file the map needs. |
| Planetiler stops with an out of memory error | Give Docker more memory, or choose a smaller area. |

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). Map design based on [OpenMapTiles](https://openmaptiles.org/). Letters from Noto Sans, under the SIL Open Font License.
