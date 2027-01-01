"""Create the place list for the route tool from an OpenStreetMap file (.osm.pbf).

Run it once from `backend/`, and again after downloading a newer map:

    python app/import_places.py ../osrm/data/map.osm.pbf

Nothing is sent anywhere. A map mostly stores a town as one point, but some exist
only as an outline, and some points have lost their "city" tag by mistake. So this
reads the points, the outlines, and the headquarters named by each district.
"""
import os
import re
import sqlite3
import sys
import time
from array import array

import numpy as np
import osmium

from places import PLACES_DB, RANKS, normalize

_NAME_TAG = re.compile(r"(?:name|alt_name|old_name|official_name|short_name|int_name|loc_name)(?::[a-z]{2,3})?")
_STATION = re.compile(r"[\s(]+(?:(?:railway|metro|rail)\s+)?(?:station|junction|halt)\)?$", re.IGNORECASE)
# What to read: anything with a name and one of these tags.
_PLACE_FILTERS = (osmium.filter.KeyFilter("name"), osmium.filter.KeyFilter("place", "railway", "landuse"))
STATE, DISTRICT = "4", "5"


def _read(path, entity, *filters):
    processor = osmium.FileProcessor(path, entity)
    for item in filters:
        processor = processor.with_filter(item)
    return processor


def _kind(tags):
    """Return what sort of place this is, or None if it is not one."""
    if tags.get("place") in RANKS:
        return tags["place"]
    if tags.get("railway") in ("station", "halt"):
        return "station"
    return "residential" if tags.get("landuse") == "residential" else None


def _describe(tags, kind):
    """Return (main name, kind, population, all names), or None without a name."""
    name = tags.get("name:en") or tags.get("name")
    if not name:
        return None
    names = {part.strip() for tag in tags if _NAME_TAG.fullmatch(tag.k) for part in tag.v.split(";")}
    if kind == "station":  # "Hadapsar Railway Station" is also found as "Hadapsar"
        names |= {_STATION.sub("", part) for part in names}
    names = {normalize(part) for part in names}
    digits = re.sub(r"\D", "", tags.get("population", ""))
    population = int(digits) if 0 < len(digits) < 10 else None
    return name, kind, population, names - {""}


def _inside(segments, lats, lons):
    """Return the indexes of the points inside an outline.

    A point is inside if a line from it to the east crosses the outline an odd
    number of times. `lats` must be sorted, so that each short piece of the
    outline is compared only with the few points at its own height.
    """
    y1, x1, y2, x2 = segments
    first = np.searchsorted(lats, np.minimum(y1, y2), side="left")
    last = np.searchsorted(lats, np.maximum(y1, y2), side="left")
    count = last - first
    piece = np.repeat(np.arange(len(count)), count)
    point = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count) + np.repeat(first, count)
    crossing = x1[piece] + (lats[point] - y1[piece]) * (x2[piece] - x1[piece]) / (y2[piece] - y1[piece])
    hits = np.bincount(point[lons[point] < crossing], minlength=len(lats))
    return np.nonzero(hits % 2)[0]


def read_places(path):
    print("1/4 Reading states and districts ...", flush=True)
    areas, outlines, headquarters = [], [], {}
    for relation in _read(path, osmium.osm.RELATION, osmium.filter.KeyFilter("boundary", "place", "landuse")):
        tags = relation.tags
        level = tags.get("admin_level") if tags.get("boundary") == "administrative" else None
        ways = [m.ref for m in relation.members if m.type == "w" and m.role in ("outer", "inner", "")]
        if level in (STATE, DISTRICT):
            name = tags.get("name:en") or tags.get("name")
            if name:
                areas.append((level, re.sub(r"\s+district$", "", name, flags=re.IGNORECASE), ways))
        if level in (STATE, DISTRICT, "6"):
            size = "town" if level == "6" else "city"
            for member in relation.members:
                if member.type == "n" and member.role == "admin_centre" and headquarters.get(member.ref) != "city":
                    headquarters[member.ref] = size
        if kind := _kind(tags):
            described = _describe(tags, kind)
            if described:
                outlines.append((described, ways))

    print("2/4 Reading outlines ...", flush=True)
    wanted = {ref for _, _, ways in areas for ref in ways} | {ref for _, ways in outlines for ref in ways}
    way_nodes = {way.id: [n.ref for n in way.nodes]
                 for way in _read(path, osmium.osm.WAY, osmium.filter.IdFilter(wanted))}
    for way in _read(path, osmium.osm.WAY, *_PLACE_FILTERS):
        kind = _kind(way.tags)
        described = _describe(way.tags, kind) if kind else None
        if described:
            outlines.append((described, [way.id]))
            way_nodes[way.id] = [n.ref for n in way.nodes]

    print("3/4 Reading places ...", flush=True)
    places = []
    for node in _read(path, osmium.osm.NODE, *_PLACE_FILTERS):
        kind = _kind(node.tags)
        if kind:
            headquarters.pop(node.id, None)
            described = _describe(node.tags, kind)
            if described:
                places.append((*described, node.location.lat, node.location.lon))
    ids, lats, lons = array("q"), array("d"), array("d")
    needed = {ref for refs in way_nodes.values() for ref in refs} | set(headquarters)
    for node in _read(path, osmium.osm.NODE, osmium.filter.IdFilter(needed)):
        ids.append(node.id)
        lats.append(node.location.lat)
        lons.append(node.location.lon)
        if node.id in headquarters:
            described = _describe(node.tags, headquarters[node.id])
            if described:
                places.append((*described, node.location.lat, node.location.lon))
    ids, lats, lons = (np.frombuffer(values, dtype=kind) for values, kind in ((ids, "i8"), (lats, "f8"), (lons, "f8")))
    order = np.argsort(ids)
    ids, lats, lons = ids[order], lats[order], lons[order]

    def line(way_id):
        """Return the points of a way, or None if the map file does not have them all."""
        refs = np.array(way_nodes.get(way_id, []), dtype="i8")
        at = np.minimum(np.searchsorted(ids, refs), len(ids) - 1)
        if len(refs) < 2 or not np.array_equal(ids[at], refs):
            return None
        return lats[at], lons[at]

    for described, ways in outlines:
        lines = [points for points in map(line, ways) if points]
        if lines:
            y = np.concatenate([p[0] for p in lines])
            x = np.concatenate([p[1] for p in lines])
            places.append((*described, float(y.min() + y.max()) / 2, float(x.min() + x.max()) / 2))

    print("4/4 Finding the state and district of each place ...", flush=True)
    places.sort(key=lambda place: place[4])
    place_lats = np.array([p[4] for p in places])
    place_lons = np.array([p[5] for p in places])
    found = {STATE: [None] * len(places), DISTRICT: [None] * len(places)}
    for level, name, ways in areas:
        lines = [line(ref) for ref in ways]
        if not lines or any(points is None for points in lines):
            continue  # a neighboring country, cut off at the edge of the map
        segments = [np.concatenate(part) for part in zip(*((y[:-1], x[:-1], y[1:], x[1:]) for y, x in lines))]
        for index in _inside(segments, place_lats, place_lons):
            found[level][index] = name
    return places, found[STATE], found[DISTRICT]


def write_database(places, states, districts):
    """Write a new file and swap it in, so a failed run leaves the old list."""
    PLACES_DB.parent.mkdir(parents=True, exist_ok=True)
    temporary = PLACES_DB.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    db = sqlite3.connect(temporary)
    db.executescript("""
        CREATE TABLE places (id INTEGER PRIMARY KEY, name TEXT, kind TEXT, population INTEGER,
                             state TEXT, district TEXT, lat REAL, lon REAL);
        CREATE TABLE names (key TEXT, place_id INTEGER);
    """)
    db.executemany("INSERT INTO places VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (
        (i, name, kind, population, states[i], districts[i], lat, lon)
        for i, (name, kind, population, _, lat, lon) in enumerate(places)))
    db.executemany("INSERT INTO names VALUES (?, ?)", ((key, i) for i, place in enumerate(places) for key in place[3]))
    db.executescript("CREATE INDEX names_key ON names (key); CREATE INDEX places_kind ON places (kind, lat);")
    db.commit()
    db.close()
    os.replace(temporary, PLACES_DB)


def main():
    if len(sys.argv) != 2 or not os.path.isfile(sys.argv[1]):
        sys.exit("Usage: python app/import_places.py <path to the .osm.pbf file>")
    started = time.monotonic()
    places, states, districts = read_places(sys.argv[1])
    if not places:
        sys.exit("No places were found in this file, so nothing was changed.")
    write_database(places, states, districts)
    print(f"Saved {len(places):,} places to {PLACES_DB} in {time.monotonic() - started:.0f} s.")


if __name__ == "__main__":
    main()
