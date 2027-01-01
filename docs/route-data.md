# Setting up route data (OSRM)

[OSRM](https://project-osrm.org/) is a free route server that runs on your own computer. Give it two places and it returns the road distance, driving time and route, without an API key or an internet connection.

AI Workbench uses it for the `get_route` tool, which answers questions such as "How far is Hubballi from Pune by bike?". Place names are looked up in a local list made from the same map, so nothing is sent to the internet.

It needs a map, which you download once and prepare in two steps. The commands below work in PowerShell, macOS and Linux. Run them from the root of this repository. The `osrm/` folder is ignored by Git.

## Before you start

You need [Docker](https://www.docker.com/) and a map from [Geofabrik](https://download.geofabrik.de/), which publishes free extracts of OpenStreetMap. The size of the map decides how much memory and time you need.

Preparing all of India needs about 23 GB of disk space, including the download. Measured on a laptop with 32 GB of memory and 8 threads (June 2026):

| Step | Time | Peak memory |
|---|---|---|
| Download (1.6 GB) | Depends on your connection | - |
| Extract | 1 h 9 min | 24 GB |
| Contract | 3 h 5 min | 19 GB |
| Run the server | Starts in seconds | Very little with `--mmap` |

**Less memory?** Choose a smaller map, such as one of India's zones. The Southern Zone is about a third of the size of India, and the Western Zone about an eighth. A route cannot leave the map: Pune is in the Western Zone and Hubballi in the Southern Zone, so that trip needs the map of all of India.

**Docker's memory limit:** on Windows, Docker Desktop can use only part of your memory, often half. For a large map, raise it in `C:\Users\<you>\.wslconfig`, then run `wsl --shutdown` and start Docker again:

```ini
[wsl2]
memory=26GB
swap=16GB
```

Leave some memory for Windows, and close other programs while the map is prepared.

## 1. Download the map

Create the folder `osrm/data`. Open [Geofabrik's page for India](https://download.geofabrik.de/asia/india.html), or any other region, and download the `.osm.pbf` file. Save it as `osrm/data/map.osm.pbf`.

## 2. Extract the roads

This keeps the roads a car may use, with their speeds. The rules come from the profile `car.lua`, which is included in the image.

```bash
docker run --rm -v "${PWD}/osrm/data:/data" osrm/osrm-backend osrm-extract -p /opt/car.lua /data/map.osm.pbf
```

## 3. Contract the map

This works out shortcuts in advance, so that routes can be found quickly later. It takes the longest.

```bash
docker run --rm -v "${PWD}/osrm/data:/data" osrm/osrm-backend osrm-contract /data/map.osrm
```

## 4. Start the server

Create `osrm/docker-compose.yml`. If your map file has another name, change `map.osrm` to match it:

```yaml
name: osrm

services:
  osrm:
    image: osrm/osrm-backend
    container_name: osrm
    # --mmap reads the map from disk when needed, instead of loading it all into memory.
    command: osrm-routed --mmap /data/map.osrm
    ports:
      - "127.0.0.1:5000:5000" # only this computer can connect
    volumes:
      - ./data:/data:ro # the server cannot change the map
    restart: unless-stopped # starts again with Docker
```

Then start it from the `osrm` folder:

```bash
cd osrm
docker compose up -d
```

Use `docker compose down` to stop it. The map is not affected, because it stays in `osrm/data`.

On macOS, port 5000 may already be in use by AirPlay. Use another one, such as `127.0.0.1:5001:5000`.

## 5. Check it

Open this address in a browser. It asks for the route from Pune to Hubballi:

<http://127.0.0.1:5000/route/v1/driving/73.8567,18.5204;75.1240,15.3647?overview=false>

The answer should contain `"code":"Ok"`, a `distance` in meters and a `duration` in seconds. Note that **longitude comes first**, unlike in most map apps.

To avoid motorways, where motorcycles are not always allowed, add `&exclude=motorway`. To avoid roads marked as toll roads, use `&exclude=toll`. The two cannot be combined with the standard car profile.

## 6. Create the place list

OSRM knows roads, but not place names. This reads the names of cities, towns and villages from the map file into `backend/workspace/places.db`. Run it from `backend/` with the virtual environment active:

```bash
pip install -r requirements.txt
python app/import_places.py ../osrm/data/map.osm.pbf
```

For all of India it took 1.5 to 3 minutes, and the list holds about 350,000 places in 55 MB.

## 7. Turn the tool on

Add the address to `backend/.env`, then restart the backend:

```dotenv
OSRM_BASE_URL=http://127.0.0.1:5000
```

Times are estimates. OSRM assumes empty roads, so the app limits the average speed to 55 km/h for a motorcycle and 65 km/h for a car. Set `BIKE_SPEED_KMH` or `CAR_SPEED_KMH` to match your own travel, without breaks.

## Good to know

- **Mistakes in the map affect the tool.** Anyone can edit OpenStreetMap, so a place may be missing or misspelled. Towns, villages, city areas and railway stations are included so far, not landmarks.
- **Directions are a summary.** They list the main roads in order and leave out small turns. Use a navigation app on the way.
- **Keep `map.osm.pbf`.** The prepared files hold only roads. Petrol pumps, restaurants and hotels are in the original file.
- **Roads are chosen by car rules.** OSRM has no motorcycle profile, so the app avoids motorways for motorcycles and adjusts the time.
- **To update the map**, download it again and repeat steps 2, 3 and 6, with the server stopped.

## If something goes wrong

| Problem | Fix |
|---|---|
| Stops without an error, or exit code 137 | Docker ran out of memory. Raise its limit or use a smaller map. |
| `Input file ... not found` | The step before did not finish. Run it again. |
| `NoSegment`, or a place far from where you asked | The place is outside the map, or latitude and longitude are swapped. |
| The container is not shown in Docker Desktop | Turn off **Only show running containers** on the Containers page. |
| The assistant does not use the tool | Check `OSRM_BASE_URL`, restart the backend, and start a new chat. |
| "The route server did not answer" | Run `docker compose up -d` in the `osrm` folder. |
| Port 5000 is already in use | Use another port, such as `127.0.0.1:5001:5000`, and change `OSRM_BASE_URL` to match. |

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the Open Database License.
