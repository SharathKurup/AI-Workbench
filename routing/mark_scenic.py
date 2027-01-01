"""Copy a map and mark how scenic each road is, as the tag aiw:scenic = 1, 2 or 3.

OSRM sees one road at a time and knows nothing about what lies around it. So this
draws forests, water, hills and towns on a grid of about 500 m squares, and then
checks which squares each road passes through.

    python mark_scenic.py <map.osm.pbf> <marked.osm.pbf>
"""
import math
import os
import sys
import time

import osmium
from osmium.filter import TagFilter
from osmium.osm import WAY

CELL = 0.005  # degrees, about 550 m
WEST, SOUTH, EAST, NORTH = 67.0, 5.0, 99.0, 38.0
COLUMNS, ROWS = round((EAST - WEST) / CELL), round((NORTH - SOUTH) / CELL)
ROADS = {"trunk", "primary", "secondary", "tertiary", "unclassified"}

AREAS = {
    "forest": [("natural", "wood"), ("landuse", "forest"), ("leisure", "nature_reserve"),
               ("boundary", "national_park")],
    "water": [("natural", "water"), ("landuse", "reservoir"), ("waterway", "riverbank")],
    "town": [("landuse", "residential"), ("landuse", "commercial"), ("landuse", "industrial"), ("landuse", "retail")],
}
LINES = {"water": [("natural", "coastline")], "hills": [("natural", "ridge"), ("natural", "cliff")]}
# Kind, tags, and how many squares around the point count as near it.
POINTS = [("hills", [("natural", "peak"), ("natural", "saddle"), ("mountain_pass", "yes")], 3),
          ("sight", [("tourism", "viewpoint"), ("waterway", "waterfall")], 1)]


def cell(lon: float, lat: float) -> tuple[int, int]:
    return int((lon - WEST) / CELL), int((lat - SOUTH) / CELL)


class Grid:
    """One byte per square: 1 if the feature is there."""

    def __init__(self):
        self.cells = bytearray(COLUMNS * ROWS)

    def fill(self, row: int, first: int, last: int):
        first, last = max(0, first), min(COLUMNS - 1, last)
        if 0 <= row < ROWS and first <= last:
            self.cells[row * COLUMNS + first:row * COLUMNS + last + 1] = b"\x01" * (last - first + 1)

    def spot(self, lon: float, lat: float, around: int = 0):
        column, row = cell(lon, lat)
        for r in range(row - around, row + around + 1):
            self.fill(r, column - around, column + around)

    def ring(self, points: list):
        """Fill a shape: on each row, everything between pairs of crossings is inside."""
        crossings = {}
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            if y1 == y2:
                continue
            if y1 > y2:
                x1, y1, x2, y2 = x2, y2, x1, y1
            # Rows whose middle lies between the two ends.
            for row in range(math.ceil((y1 - SOUTH) / CELL - 0.5), math.ceil((y2 - SOUTH) / CELL - 0.5)):
                y = SOUTH + (row + 0.5) * CELL
                crossings.setdefault(row, []).append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        for row, xs in crossings.items():
            xs.sort()
            for a, b in zip(xs[::2], xs[1::2]):
                self.fill(row, int((a - WEST) / CELL), int((b - WEST) / CELL))

    def near(self, column: int, row: int, around: int = 0) -> bool:
        for r in range(max(0, row - around), min(ROWS, row + around + 1)):
            start = r * COLUMNS
            if any(self.cells[start + max(0, column - around):start + min(COLUMNS, column + around + 1)]):
                return True
        return False


def kind_of(tags, table: dict) -> str | None:
    return next((kind for kind, pairs in table.items() if any(tags.get(k) == v for k, v in pairs)), None)


def read_surroundings(source: str) -> dict[str, Grid]:
    grids = {name: Grid() for name in ("forest", "water", "town", "hills", "sight")}
    wanted = [pair for table in (AREAS, LINES) for pairs in table.values() for pair in pairs]
    wanted += [pair for _, pairs, _ in POINTS for pair in pairs]
    for item in osmium.FileProcessor(source).with_areas(TagFilter(*wanted)).with_filter(TagFilter(*wanted)):
        tags = item.tags
        if item.type_str() == "n":
            for kind, pairs, around in POINTS:
                if any(tags.get(k) == v for k, v in pairs) and item.location.valid():
                    grids[kind].spot(item.lon, item.lat, around)
        elif item.type_str() == "w":
            kind = kind_of(tags, LINES)
            if kind:
                for node in item.nodes:
                    if node.location.valid():
                        grids[kind].spot(node.lon, node.lat)
        elif item.type_str() == "a":
            kind = kind_of(tags, AREAS)
            if kind:
                for outer in item.outer_rings():
                    points = [(n.lon, n.lat) for n in outer if n.location.valid()]
                    if points:
                        grids[kind].spot(*points[0])  # so that a small lake is not lost
                        grids[kind].ring(points)
    return grids


def bends(points: list) -> tuple[float, float]:
    """Return the length in km, and the degrees of turning per km."""
    length = turned = 0
    last = None
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dx, dy = (x2 - x1) * 111.32 * math.cos(math.radians(y1)), (y2 - y1) * 110.54
        step = math.hypot(dx, dy)
        if step < 0.005:
            continue
        angle = math.degrees(math.atan2(dy, dx))
        if last is not None:
            turned += abs((angle - last + 180) % 360 - 180)
        length, last = length + step, angle
    return length, turned / length if length else 0


def score(points: list, grids: dict[str, Grid]) -> int:
    cells = list(dict.fromkeys(cell(lon, lat) for lon, lat in points))

    def share(kind, around=0):
        return sum(grids[kind].near(c, r, around) for c, r in cells) / len(cells)

    if share("town") > 0.5:
        return 0
    km, turning = bends(points)
    return min(3, (share("forest") > 0.4) + (share("water", 1) > 0.3) + (share("hills") > 0.3)
               + (share("sight") > 0) + (km > 0.3 and turning > 150))


def main(source: str, target: str):
    started = time.time()
    grids = read_surroundings(source)
    print(f"Read the surroundings in {time.time() - started:.0f} s. Squares:",
          {name: sum(grid.cells) for name, grid in grids.items()}, flush=True)

    counts = [0, 0, 0, 0]
    part = target.replace(".osm.pbf", ".part.osm.pbf")
    with osmium.SimpleWriter(part, overwrite=True) as writer:
        # Everything that is not a road goes straight to the new file.
        roads = (osmium.FileProcessor(source).with_locations()
                 .handler_for_filtered(writer)
                 .with_filter(osmium.filter.EntityFilter(WAY))
                 .with_filter(TagFilter(*(("highway", road) for road in ROADS))))
        for way in roads:
            points = [(n.lon, n.lat) for n in way.nodes if n.location.valid()]
            level = score(points, grids) if len(points) > 1 else 0
            counts[level] += 1
            writer.add(way.replace(tags={**dict(way.tags), "aiw:scenic": str(level)}) if level else way)
    os.replace(part, target)  # a file with the final name is always complete
    print(f"Marked {sum(counts):,} roads in {time.time() - started:.0f} s. Level 0 to 3: {counts}", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
