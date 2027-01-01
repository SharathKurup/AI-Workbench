"""Find places by name without the internet.

The database is made once from the map file by import_places.py.
"""
import difflib
import math
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path

from constants import config

PLACES_DB = Path(config.WORKSPACE_DIR) / "places.db"

# Lower is more important. Decides which "Kolhapur" is meant when there are five.
RANKS = {
    "city": 1, "town": 2, "suburb": 3, "village": 3, "quarter": 4, "neighbourhood": 4,
    "hamlet": 5, "locality": 5, "island": 5, "isolated_dwelling": 6,
    # Some areas of a city are on the map only as a station or a housing zone.
    "station": 7, "residential": 8,
}
SAME_PLACE_KM = 15  # a town can be on the map twice, as a point and as an outline
NEARBY_KM = 60  # for "Hinjewadi, Pune"


class PlaceError(ValueError):
    """The place could not be decided. The message tells the model what to ask."""


def normalize(text: str) -> str:
    """Make spellings comparable: lower case, no accents or punctuation."""
    text = unicodedata.normalize("NFD", text.casefold())
    # Only Latin accents are dropped. In Hindi or Kannada the marks are vowels.
    text = re.sub("[\u0300-\u036f]", "", text)
    text = unicodedata.normalize("NFC", text)
    kept = (c if c.isalnum() or unicodedata.category(c)[0] == "M" else " " for c in text)
    return " ".join("".join(kept).split())


def distance_km(a, b) -> float:
    """Straight-line distance between two places or (lat, lon) pairs."""
    lat1, lon1, lat2, lon2 = (math.radians(v) for v in (*_point(a), *_point(b)))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _point(place):
    return (place["lat"], place["lon"]) if isinstance(place, dict) else place


def label(place: dict) -> str:
    """Name with district and state, such as "Rampur (Rampur district, Uttar Pradesh)"."""
    area = [f"{place['district']} district" if place["district"] else "", place["state"] or ""]
    area = ", ".join(part for part in area if part)
    return f"{place['name']} ({area})" if area else place["name"]


def _connect():
    if not PLACES_DB.exists():
        raise PlaceError("The place list has not been created yet. See docs/route-data.md, step 6.")
    db = sqlite3.connect(PLACES_DB)
    db.row_factory = sqlite3.Row
    return closing(db)


def find_place(query: str) -> dict:
    """Return the one place meant by a name such as "Pune" or "Rampur, Uttar Pradesh".

    Raises PlaceError if it is unknown, or if several places fit equally well.
    """
    with _connect() as db:
        return _find(db, query)


def _find(db, query: str) -> dict:
    name, *areas = [part for part in (normalize(p) for p in query.split(",")) if part and part != "india"] or [""]
    if not name:
        raise PlaceError("No place name was given.")
    matches = _named(db, name)
    if not areas and not any(p["kind"] in ("city", "town") for p in matches) and _is_state(db, name):
        raise PlaceError(f"'{query}' is a state. Ask the user which town in it they mean.")
    if not matches and not areas:
        # "Rampur Uttar Pradesh" without a comma
        words = name.split()
        for split in range(len(words) - 1, 0, -1):
            found = _in_area(db, _named(db, " ".join(words[:split])), " ".join(words[split:]))
            if found:
                return _best(found, query)
    if not matches:
        matches = _similar(db, name)
    for area in areas:
        matches = _in_area(db, matches, area)
    if not matches:
        raise PlaceError(f"'{query}' was not found on the map. Ask the user for another spelling or a nearby town.")
    return _best(matches, query)


def _named(db, key: str) -> list[dict]:
    rows = db.execute("SELECT DISTINCT p.* FROM names n JOIN places p ON p.id = n.place_id WHERE n.key = ?", (key,))
    return [dict(row) for row in rows]


def _is_state(db, key: str) -> bool:
    states = db.execute("SELECT DISTINCT state FROM places WHERE state IS NOT NULL")
    return any(normalize(row[0]) == key for row in states)


def _similar(db, key: str) -> list[dict]:
    """Forgive a small spelling mistake, but not for the many small villages.

    Stations come last. Some areas, such as Dombivli, are on the map only as one.
    """
    return _similar_kind(db, key, ("city", "town", "suburb")) or _similar_kind(db, key, ("station",))


def _similar_kind(db, key: str, kinds: tuple) -> list[dict]:
    marks = ",".join("?" * len(kinds))
    keys = [row[0] for row in db.execute(
        "SELECT DISTINCT n.key FROM names n JOIN places p ON p.id = n.place_id "
        f"WHERE p.kind IN ({marks}) AND substr(n.key, 1, 1) = ? AND length(n.key) BETWEEN ? AND ?",
        (*kinds, key[0], len(key) - 2, len(key) + 2))]
    close = difflib.get_close_matches(key, keys, n=1, cutoff=0.85)
    return [p for p in _named(db, close[0]) if p["kind"] in kinds] if close else []


def _in_area(db, matches: list[dict], area: str) -> list[dict]:
    """Keep the places in a state or district, or else close to a town of that name."""
    if not matches:
        return []
    inside = [p for p in matches if area in (normalize(p["state"] or ""), normalize(p["district"] or ""))]
    if inside:
        return inside
    try:
        center = _best(_named(db, area), area)
    except PlaceError:
        return []
    near = sorted((distance_km(p, center), i) for i, p in enumerate(matches))
    return [matches[i] for km, i in near[:1] if km <= NEARBY_KM]


def _best(matches: list[dict], query: str) -> dict:
    """Pick the clearly most important match, or ask."""
    if not matches:
        raise PlaceError(f"'{query}' was not found on the map.")
    matches = sorted(matches, key=lambda p: (RANKS.get(p["kind"], 9), -(p["population"] or 0)))
    separate = []
    for place in matches:
        if all(distance_km(place, other) > SAME_PLACE_KM for other in separate):
            separate.append(place)
    top = [p for p in separate if RANKS.get(p["kind"], 9) == RANKS.get(separate[0]["kind"], 9)]
    if len(top) == 1 or (top[0]["population"] or 0) > 5 * (top[1]["population"] or 1e9):
        return top[0]
    options = "; ".join(label(p) for p in top[:5])
    more = f" and {len(top) - 5} more" if len(top) > 5 else ""
    raise PlaceError(f"Several places are called '{query}'. Ask the user which one they mean: {options}{more}.")


def nearest_name(point: tuple, within_km: float = 3) -> str | None:
    """Name a place that helps the reader recognise a (lat, lon) point.

    A town is better known than a village, so it wins even if it is a bit further.
    """
    lat, lon = point
    margin = within_km / 100
    with _connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT * FROM places WHERE kind IN ('city', 'town', 'suburb', 'village') "
            "AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
            (lat - margin, lat + margin, lon - margin, lon + margin))]
        near = [place for place in rows if distance_km(place, point) <= within_km]
        if not near:
            return None
        nearest = min(near, key=lambda place: (place["kind"] == "village", distance_km(place, point)))
        name = nearest["name"]
        # Mahad village near Khopoli is not the town of Mahad, 79 km away.
        if nearest["kind"] == "village" and any(
                place["kind"] in ("city", "town") for place in _named(db, normalize(name))):
            return f"{name} village"
        return name


def towns_along(line: list[tuple], limit: int = 8, within_km: float = 6) -> list[dict]:
    """Return the larger towns near a route, in travel order. `line` holds (lat, lon)."""
    lats, lons = [p[0] for p in line], [p[1] for p in line]
    margin = 0.1
    with _connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT * FROM places WHERE (kind = 'city' OR (kind = 'town' AND population >= 50000)) "
            "AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
            (min(lats) - margin, max(lats) + margin, min(lons) - margin, max(lons) + margin))]
    found = []
    for place in rows:
        km, position = min((distance_km(place, point), i) for i, point in enumerate(line))
        if km <= within_km and not any(distance_km(place, other) < SAME_PLACE_KM for _, other in found):
            found.append((position, place))
    found.sort(key=lambda item: -(item[1]["population"] or 0))
    return [place for _, place in sorted(found[:limit], key=lambda item: item[0])]
