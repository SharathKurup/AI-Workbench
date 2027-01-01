"""Road distance, time and route between places, without the internet.

Places come from a local list (places.py) and routes from your own OSRM server.
All numbers are worked out here, because small models make mistakes with sums.
"""
import math
import re

import requests

from constants import config
from log_config import writelog
from places import PlaceError, find_place, label, nearest_name, towns_along
from .tools import Tool

MAX_STOPS = 8
FAR_FROM_ROAD_M = 3000
MAX_DIRECTIONS = 15  # for the whole route
# OSRM times assume an empty road, so the average speed is limited to these.
AVERAGE_KMH = {"motorcycle": config.BIKE_SPEED_KMH, "car": config.CAR_SPEED_KMH}


def duration_text(hours: float) -> str:
    """Round to 5 minutes, so that an estimate does not look exact."""
    minutes = max(5, round(hours * 12) * 5)
    hours, minutes = divmod(minutes, 60)
    parts = [f"{hours} h" if hours else "", f"{minutes} min" if minutes else ""]
    return " ".join(part for part in parts if part)


def _stops(value) -> list[str]:
    """Models send a list, one name, or names separated by semicolons."""
    items = value if isinstance(value, list) else str(value or "").split(";")
    return [str(item).strip() for item in items if str(item).strip().lower() not in ("", "none", "null")]


def _ask_osrm(server: str, points: list[dict], exclude: str | None) -> dict:
    coordinates = ";".join(f"{p['lon']:.5f},{p['lat']:.5f}" for p in points)  # longitude first
    params = {"overview": "full", "geometries": "geojson", "steps": "true", "alternatives": "3"}
    if exclude:
        params["exclude"] = exclude
    try:
        response = requests.get(
            f"{server}/route/v1/driving/{coordinates}", params=params, timeout=(5, 60))
        data = response.json()
    except (requests.RequestException, ValueError) as e:
        writelog(f"OSRM request failed: {e}", "error")
        raise ValueError("The route server did not answer. Tell the user to start it with "
                         "'docker compose up -d' in the osrm folder, and to check the OSRM addresses in .env.")
    if data.get("code") == "NoRoute":
        raise ValueError("There is no road route between these places on the map.")
    if data.get("code") != "Ok":
        raise ValueError(f"The route server could not find a route: {data.get('message') or data.get('code')}")
    return data


def _main_roads(legs: list[dict]) -> list[str]:
    """Return the road numbers that cover most of the route, such as "NH48"."""
    meters, total = {}, 0
    for step in (step for leg in legs for step in leg["steps"]):
        total += step["distance"]
        road = (step.get("ref") or "").split(";")[0].strip()
        if road:
            meters[road] = meters.get(road, 0) + step["distance"]
    longest = sorted(meters, key=meters.get, reverse=True)[:4]
    return [road for road in longest if meters[road] >= 0.05 * total]


def _turn(step: dict) -> str:
    """Say how a road is joined, such as "Turn left onto"."""
    kind, side = step["maneuver"]["type"], step["maneuver"].get("modifier") or "straight"
    if "roundabout" in kind or kind == "rotary" or kind == "exit rotary":
        return "At the roundabout, take"
    if kind == "depart":
        return "Start on"
    if side == "uturn":
        return "Make a U-turn onto"
    if kind == "merge":
        return "Merge onto"
    side = side.split()[-1]  # "slight left" and "sharp left" are both "left"
    if side == "straight" or kind == "new name":
        return "Continue on"
    return f"Keep {side} onto" if kind in ("fork", "continue") or "ramp" in kind else f"Turn {side} onto"


def _road_name(step: dict) -> str:
    name, number = (step.get("name") or "").strip(), re.sub(r"\s*;\s*", "/", step.get("ref") or "").strip()
    number = number if re.search(r"\d", number) else ""  # the map has refs such as "NA"
    return f"{name} ({number})" if name and number and name != number else name or number


def _directions(legs: list[dict]) -> list[list[dict]]:
    """Return the main roads of each leg in order, with the turn onto each of them.

    A route can have hundreds of steps, so only the longest stretches are kept.
    """
    stretches = []
    for leg_number, leg in enumerate(legs):
        for step in leg["steps"]:
            road, last = _road_name(step), stretches[-1] if stretches else None
            if last and last["leg"] == leg_number and last["road"] == road:
                last["km"] += step["distance"] / 1000
            else:
                lon, lat = step["maneuver"]["location"]
                stretches.append({"leg": leg_number, "turn": _turn(step), "road": road,
                                  "km": step["distance"] / 1000, "at": (lat, lon)})
    longest = sorted((s["km"] for s in stretches), reverse=True)[:MAX_DIRECTIONS]
    shortest = max(1, longest[-1]) if longest else 1
    result = []
    for number in range(len(legs)):
        in_leg = [s for s in stretches if s["leg"] == number]
        # A short leg keeps its longest road, so that no leg is left empty.
        enough = min(shortest, max(s["km"] for s in in_leg))
        result.append([{"turn": s["turn"], "road": s["road"] or "a road without a name", "km": s["km"],
                        "near": nearest_name(s["at"])} for s in in_leg if s["km"] >= enough])
    return result


def _class_km(legs: list[dict], name: str) -> float:
    """Return how far the route runs on roads marked "motorway", "toll" or "scenic"."""
    meters = 0
    for step in (step for leg in legs for step in leg["steps"]):
        crossings = step["intersections"]
        # A step has no distance per crossing, so count it by its share of them.
        marked = sum(name in crossing.get("classes", []) for crossing in crossings)
        meters += step["distance"] * marked / max(1, len(crossings))
    return meters / 1000


def _thin(line: list, every_km: float = 2) -> list[tuple]:
    """Keep about one point every few km, which is enough to find towns nearby."""
    points, kept_at = [], None
    for lon, lat in line:
        if kept_at is None or abs(lat - kept_at[0]) + abs(lon - kept_at[1]) > every_km / 111:
            kept_at = (lat, lon)
            points.append(kept_at)
    return points + [(line[-1][1], line[-1][0])]


def _simplify(line: list, tolerance_m: float = 10) -> list[list[float]]:
    """Drop points that hardly change the shape (the Douglas-Peucker method).

    A route has thousands of points, and it is saved with the answer.
    """
    east = 111_320 * math.cos(math.radians(line[0][1]))  # meters per degree, which is close enough here
    points = [(lon * east, lat * 110_540) for lon, lat in line]
    keep, parts = {0, len(line) - 1}, [(0, len(line) - 1)]
    while parts:
        first, last = parts.pop()
        (x1, y1), (x2, y2) = points[first], points[last]
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        furthest, index = tolerance_m, None
        for i in range(first + 1, last):
            x, y = points[i][0] - x1, points[i][1] - y1
            along = min(1, max(0, (x * dx + y * dy) / length2)) if length2 else 0
            away = math.hypot(x - along * dx, y - along * dy)
            if away > furthest:
                furthest, index = away, i
        if index is not None:
            keep.add(index)
            parts += [(first, index), (index, last)]
    return [[round(line[i][0], 5), round(line[i][1], 5)] for i in sorted(keep)]


def _option(route: dict, places: list[dict], vehicle: str) -> dict:
    """Describe one of the routes OSRM suggests."""
    legs = []
    for start, end, leg in zip(places, places[1:], route["legs"]):
        km = leg["distance"] / 1000
        hours = max(leg["duration"] / 3600, km / AVERAGE_KMH[vehicle])
        legs.append({"from": start["name"], "to": end["name"], "km": km, "hours": hours})
    ends = {place["name"] for place in places}
    towns = towns_along(_thin(route["geometry"]["coordinates"]))
    return {
        "km": sum(leg["km"] for leg in legs),
        "hours": sum(leg["hours"] for leg in legs),
        "legs": legs,
        "roads": _main_roads(route["legs"]),
        "towns": [town["name"] for town in towns if town["name"] not in ends],
        "motorway_km": _class_km(route["legs"], "motorway"),
        "toll_km": _class_km(route["legs"], "toll"),
        "scenic_km": _class_km(route["legs"], "scenic"),
    }


def _choose_server(vehicle: str, avoid: str, scenic: bool) -> tuple[str, str | None]:
    """Return the route server to ask, and the kind of road it must leave out."""
    if vehicle == "motorcycle":
        # These servers already leave out every road where motorcycles are banned.
        server = config.OSRM_SCENIC_URL if scenic else config.OSRM_BIKE_URL
        if server:
            return server, None
        # The car rules can leave out motorways or tolls, not both. Motorcycles may not use
        # most motorways and pay no toll on national highways, so motorways matter more.
        return config.OSRM_BASE_URL, "motorway"
    return config.OSRM_BASE_URL, "toll" if "toll" in avoid else "motorway" if "motorway" in avoid else None


def get_route(origin: str, destination: str, via=None, vehicle="car", avoid="none", directions=False,
              scenic=False) -> dict:
    vehicle = "motorcycle" if re.search(r"motor|bike|two.?wheeler|scooter", str(vehicle).lower()) else "car"
    avoid = str(avoid or "none").strip().lower()
    names = [str(origin or "").strip(), *_stops(via), str(destination or "").strip()]
    if len(names) > MAX_STOPS + 2:
        raise ValueError(f"Too many stops. The limit is {MAX_STOPS}.")

    places, problems = [], []
    for name in names:
        try:
            places.append(find_place(name))
        except PlaceError as e:
            problems.append(str(e))
    if problems:  # report all of them, so the user is asked only once
        raise ValueError(" ".join(dict.fromkeys(problems)))

    server, exclude = _choose_server(vehicle, avoid, scenic)
    is_scenic = bool(scenic and server == config.OSRM_SCENIC_URL)
    data_used = "scenic motorcycle" if is_scenic else "motorcycle" if server == config.OSRM_BIKE_URL else "car"
    writelog(f"Route server: {data_used} data at {server} (vehicle={vehicle}, scenic={bool(scenic)}, "
             f"left out: {exclude or 'nothing extra'})")
    data = _ask_osrm(server, places, exclude)
    options = [(_option(route, places, vehicle), route) for route in data["routes"]]
    if not is_scenic:
        # OSRM may choose a longer way that saves time only at its own speeds. Compare its
        # suggestions at the average speed used here. A scenic route is not about time.
        options.sort(key=lambda option: option[0]["hours"])
    best, best_route = options[0]

    notes = []
    motorway, toll = best["motorway_km"], best["toll_km"]
    avoided = "Motorways" if vehicle == "motorcycle" or exclude == "motorway" else "Toll roads" if exclude else None
    if is_scenic:
        notes.append(f"This is the scenic route. About {best['scenic_km']:.0f} km is near forest, water or hills, or has many bends.")
    elif scenic:
        notes.append("Scenic routes are not set up for this vehicle, so this is the normal route.")
    if motorway >= 1 and vehicle == "motorcycle":
        notes.append(f"About {motorway:.0f} km is on motorways where the map says motorcycles are allowed.")
    elif avoided == "Motorways":
        notes.append("Motorways are avoided.")
    if exclude == "toll":
        notes.append("Roads marked as toll roads on the map are avoided. Some may not be marked.")
    elif vehicle == "motorcycle" and (toll >= 1 or "toll" in avoid):
        asked = "The user asked to avoid tolls, but this route does not. Say so and give the reason: " if "toll" in avoid else ""
        notes.append(f"{asked}Toll roads are not avoided, because motorcycles pay no toll on national highways "
                     "in India. Some private toll roads do charge.")
    elif toll >= 1:
        notes.append(f"At least {toll:.0f} km is on roads marked as toll roads.")
    for place, point in zip(places, data["waypoints"]):
        if point["distance"] > FAR_FROM_ROAD_M:
            notes.append(f"{place['name']} is {point['distance'] / 1000:.0f} km from the nearest road on the map.")

    return {
        "places": [label(place) for place in places],
        "vehicle": vehicle,
        "average_kmh": AVERAGE_KMH[vehicle],
        **best,
        "directions": _directions(best_route["legs"]) if directions else None,
        "others": [option for option, _ in options[1:]],
        "notes": notes,
        # For the map in the browser. format_route leaves it out, so the model never sees it.
        "map": {
            "stops": [{"name": place["name"], "lat": place["lat"], "lon": place["lon"]} for place in places],
            "line": _simplify(best_route["geometry"]["coordinates"]),
            "distance": _distance_text(best["km"]),
            "time": duration_text(best["hours"]),
            "vehicle": vehicle,
            "roads": best["roads"],
            "style": "Scenic" if is_scenic else None,
            "avoided": avoided,
        },
    }


def _distance_text(km: float) -> str:
    return f"{km:.0f} km" if km >= 10 else f"{km:.1f} km"


def format_route(result) -> str:
    if not isinstance(result, dict):
        return str(result)
    lines = [
        f"Route: {' to '.join(result['places'])}",
        f"Road distance: {_distance_text(result['km'])}",
        f"Estimated time by {result['vehicle']}: {duration_text(result['hours'])}, "
        f"without breaks, at an average of up to {result['average_kmh']:g} km/h",
    ]
    if len(result["legs"]) > 1:
        lines += [f"- {leg['from']} to {leg['to']}: {_distance_text(leg['km'])}, {duration_text(leg['hours'])}"
                  for leg in result["legs"]]
    if result["roads"]:
        lines.append(f"Main roads: {', '.join(result['roads'])}")
    if result["towns"]:
        lines.append(f"Towns within a few km of the route, not always on it: {', '.join(result['towns'])}")
    for other in result["others"]:
        way = ", ".join(other["towns"][:4] or other["roads"]) or "other roads"
        lines.append(f"Another way: {_distance_text(other['km'])}, {duration_text(other['hours'])}, near {way}")
    lines += [f"Note: {note}" for note in result["notes"]]
    if result["directions"]:
        lines.append("Directions, main roads only. Small turns are left out, so a navigation app is still needed:")
        for leg, steps in zip(result["legs"], result["directions"]):
            if len(result["legs"]) > 1:
                lines.append(f"{leg['from']} to {leg['to']}:")
            lines += [f"- {step['turn']} {step['road']}"
                      + (f" near {step['near']}" if step["near"] else "")
                      + f", for {_distance_text(step['km'])}" for step in steps]
    else:
        lines.append("Directions are not included. If the user asks for them, call this tool again for them. "
                     "Do not write directions yourself.")
    return "\n".join(lines)


async def route_execute(args):
    return get_route(args.get("origin"), args.get("destination"), args.get("via"),
                     args.get("vehicle") or "car", args.get("avoid"),
                     str(args.get("directions")).strip().lower() == "true",
                     str(args.get("scenic")).strip().lower() == "true")


route_tool = Tool(
    name="get_route",
    description=(
        "Get the road distance, travel time and route between places in the local map. "
        "Use it for every question about how far a place is, how long a ride or drive takes, or which way to go. "
        "Do not use get_websearch or get_location for that, and never estimate a distance, a time or directions yourself. "
        "Call it again for each change to the route, such as another place to pass through. "
        "It has no routes for bicycles, so do not use it if the user says cycle, cycling or bicycle."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "origin": {
                "type": "string",
                "description": "Start, as the user wrote it. Add the state or district if known: 'Rampur, Uttar Pradesh'.",
            },
            "destination": {"type": "string", "description": "End, written like the origin."},
            "via": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Places to pass through, in order. Leave out if the user named none.",
            },
            "vehicle": {
                "type": "string",
                "enum": ["motorcycle", "car"],
                "description": (
                    "'motorcycle' if the user says bike, motorbike or ride: a bike is a motorcycle. "
                    "'car' if the user says drive or names no vehicle. Do not ask which one."
                ),
            },
            "avoid": {
                "type": "string",
                "enum": ["none", "motorways", "tolls"],
                "description": "What the user wants to avoid. Motorcycles avoid motorways without asking.",
            },
            "scenic": {
                "type": "boolean",
                "description": "true only if the user asks for a scenic, beautiful, quiet or fun route.",
            },
            "directions": {
                "type": "boolean",
                "description": "true if the user asks for directions or which roads to take.",
            },
        },
        "required": ["origin", "destination"],
    },
    execute=route_execute,
    instruction=(
        "Give the distance, the time and the main roads, using the numbers exactly as they are. "
        "Say that the time is without breaks. If the tool asks which place is meant, ask the user."
    ),
    example=(
        'User: "How far is Hubballi from Pune by bike?" '
        '-> <call:get_route origin="Pune" destination="Hubballi" vehicle="motorcycle"/>'
    ),
    format_output=format_route,
)
