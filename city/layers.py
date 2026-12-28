"""City-wide map layers, simplified once so the graph can stay small.

    ../osm/venv/bin/python -m city.layers ../osm/Toronto.osm.pbf

Reads the packed network and, for the lake shore, highways outside the city and
the neighbouring towns, the supplied OSM extract. Never fetches anything.
Writes city/data/layers.json.gz in city metres (origin: the city's south-west
corner, as in pack.py). © OpenStreetMap contributors, ODbL 1.0.
"""

import gzip
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

import osmium
import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import linemerge, polygonize, unary_union

from . import pack
from .extract import xy

OUT = Path(__file__).resolve().parent / "data" / "layers.json.gz"
LAKE = 1206310  # OSM relation: Lake Ontario
# What the widest view can show. The extract ends just inside the east side.
WINDOW = box(-12000, -4000, 51400, 34500)
EAST = 58000
TWINS = 32  # metres: two carriageways closer than this are drawn once


def scan(pbf, shift):
    """Shore ways of the lake, every motorway, and the towns around the city."""
    role = {}
    for o in osmium.FileProcessor(pbf, osmium.osm.RELATION):
        if o.id == LAKE:
            role = {m.ref: m.role for m in o.members if m.type == "w"}
    shore, fast, towns = [], [], []
    for o in osmium.FileProcessor(pbf, osmium.osm.NODE | osmium.osm.WAY).with_locations():
        if o.is_node():
            if o.tags.get("place") in ("city", "town") and o.tags.get("name") != "Toronto":
                towns.append((o.tags["name"], *shift(xy(o.lon, o.lat))))
            continue
        # Most shore ways carry no tags at all, so they are found by number.
        if o.id not in role and o.tags.get("highway") != "motorway":
            continue
        line = [shift(xy(v.lon, v.lat)) for v in o.nodes if v.location.valid()]
        if len(line) > 1:
            if o.id in role:
                shore.append(line)
            else:
                fast.append((line, o.tags.get("ref", "")))
    return shore, fast, towns


def lines_of(shape):
    if shape.geom_type == "LineString":
        return [] if shape.is_empty else [shape]
    return [l for g in getattr(shape, "geoms", []) for l in lines_of(g)]


def polygons_of(shape):
    if shape.geom_type == "Polygon":
        return [shape]
    return [p for g in getattr(shape, "geoms", []) for p in polygons_of(g)]


def lake_of(shore):
    lines = [LineString(l) for l in shore]
    faces = list(polygonize(unary_union([*lines, WINDOW.boundary])))
    faces = [f for f in faces if WINDOW.contains(f.representative_point())]
    lake = next(f for f in faces if f.contains(Point(26000, 1500)))
    # Carry the open water a little past the end of the extract.
    edge = [p for p in lake.exterior.coords if abs(p[0] - WINDOW.bounds[2]) < 1]
    return lake.union(box(WINDOW.bounds[2] - 5, WINDOW.bounds[1], EAST, max(p[1] for p in edge)))


def once(strokes, least):
    """Longest first; stretches that run beside a drawn line are left out."""
    kept, taken = [], []
    for line in sorted(strokes, key=lambda l: -l.length):
        close = shapely.intersects(taken, line).nonzero()[0] if taken else []
        parts = [line]
        if len(close):
            near = unary_union([taken[i] for i in close])
            parts = lines_of(line.difference(near))
            # Short overlaps are crossings, not twins: put them back.
            back = [l for l in lines_of(line.intersection(near)) if l.length < 6 * TWINS]
            if parts and back:
                parts = lines_of(linemerge(MultiLineString(parts + back)))
        for p in parts:
            if p.length > least:
                kept.append(p)
                taken.append(p.buffer(TWINS, cap_style="flat"))
    return kept


def main():
    net = pack.load()[0]
    x0, y0 = pack.corner(net)
    shift = lambda p: (p[0] - x0, p[1] - y0)
    move = lambda l: [shift(p) for p in l]
    shore, motorways, towns = scan(sys.argv[1], shift)
    city = Polygon(move(net["city"])).buffer(0)
    lake = lake_of(shore)
    land = city.difference(lake)

    def rings(polys, tolerance, least, clip=None):
        shape = unary_union([Polygon(p).buffer(0) for p in polys])
        shape = shape if clip is None else shape.intersection(clip)
        out = [p for q in polygons_of(shape.simplify(tolerance)) for p in polygons_of(q.buffer(0))
               if p.area > least]
        return [ring(p.exterior) for p in sorted(out, key=lambda p: -p.area)]

    def ring(line):
        pts = [(round(x), round(y)) for x, y in line.coords]
        return [p for p, q in zip(pts, pts[1:]) if p != q]

    def path(line):
        pts = [(round(x), round(y)) for x, y in line.coords]
        return [pts[0]] + [q for p, q in zip(pts, pts[1:]) if p != q]

    near = city.buffer(1500)
    inside = lake.intersection(near).simplify(7)
    # Fine shore along the city, coarse shore beyond it.
    whole = unary_union([lake.difference(near).simplify(60), inside])
    # Close the hairline seams between the two.
    whole = whole.buffer(25, join_style="mitre").buffer(-25, join_style="mitre")
    whole = max(polygons_of(whole), key=lambda p: p.area)
    islands = [i for i in (Polygon(r) for r in whole.interiors) if i.area > 6000]
    links = net["links"]

    def strokes(kinds):
        rows = {i: (a, b, move(p)) for i, (a, b, p, k, _) in enumerate(links) if k in kinds}
        out = []
        for trail in pack.trails(rows):
            line = []
            for i, forward in trail:
                p = rows[i][2] if forward else rows[i][2][::-1]
                line += p if not line else p[1:]
            out.append(LineString(line))
        return out

    main_roads = once(strokes({1}), 150)
    beside = unary_union([l.buffer(TWINS, cap_style="flat") for l in main_roads])
    collectors = [p for l in once(strokes({2}), 200) for p in lines_of(l.difference(beside))
                  if p.length > 200]
    fast = once(lines_of(linemerge([LineString(l) for l, _ in motorways]).intersection(WINDOW)), 400)
    # Both tracks stay: they part around stations, and thinning them left gaps.
    subway = [LineString(move(l)) for l in net["subway"]]

    # Where a street name can sit: its long straight stretches, with a heading.
    named = defaultdict(list)
    for a, b, p, k, name in links:
        if name and k < 3:
            named[re.sub(r" (East|West|North|South)$", "", name)].append((k, LineString(move(p))))
    streets = []
    for name, rows in named.items():
        lines = once(lines_of(linemerge([l for _, l in rows])), 250)
        spots = []
        for line in lines:
            count = max(1, round(line.length / 350))
            for i in range(count):
                at = (i + 0.5) / count * line.length
                p, q, m = (line.interpolate(at + d) for d in (-110, 110, 0))
                turn = math.atan2(q.y - p.y, q.x - p.x)
                spots.append((round(m.x), round(m.y), round(math.degrees(turn), 1)))
        if spots:
            main = sum(l.length for k, l in rows if k == 1) * 2 > sum(l.length for _, l in rows)
            streets.append((name, int(main), round(sum(l.length for l in lines)), spots))
    streets.sort(key=lambda s: (-s[1], -s[2]))

    data = dict(
        attribution="© OpenStreetMap contributors, ODbL 1.0",
        lake=[ring(whole.exterior)],
        islands=[ring(p.exterior) for p in sorted(islands, key=lambda p: -p.area)],
        city=ring(city.exterior),
        border=[path(l) for l in lines_of(linemerge(lines_of(
            city.exterior.difference(lake.buffer(30)).simplify(15)))) if l.length > 200],
        water=rings([move(p) for p in net["water"]], 7, 30000, near.difference(lake)),
        parks=rings([move(p) for p in net["parks"]], 10, 60000, land),
        fast=[path(l.simplify(12 if l.intersects(city) else 60)) for l in fast],
        subway=[path(l.simplify(8)) for l in subway],
        main=[path(l.simplify(12)) for l in main_roads],
        collectors=[path(l.simplify(14)) for l in collectors],
        streets=streets,
        towns=[(n, round(x), round(y)) for n, x, y in towns],
    )
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    for k, v in data.items():
        if k not in ("attribution", "streets", "towns", "city"):
            print(k, len(v), "shapes", sum(map(len, v)), "points")
    print("lake km2", round(whole.area / 1e6), "streets", len(streets), "towns", towns)


if __name__ == "__main__":
    main()
