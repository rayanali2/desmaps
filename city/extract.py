"""Extract Toronto's walkable streets and paths from a supplied OSM extract.

    ../osm/venv/bin/python -m city.extract ../osm/Toronto.osm.pbf

Keeps every street a person can walk along and every separate foot path.
Drops what only repeats a street: sidewalks, crossings, driveways and parking
aisles. A path that used to meet a street through its sidewalk is joined to the
nearest point of a street instead. Never fetches anything.

Writes city/data/network.json.gz. © OpenStreetMap contributors, ODbL 1.0.
"""

import gzip
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import osmium
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, polygonize, unary_union

from experiments.scale.toronto_counts import policy

OUT = Path(__file__).resolve().parent / "data" / "network.json.gz"
R = 6371008.8
LAT0, LON0 = 43.72, -79.38
KX, KY = math.radians(1) * R * math.cos(math.radians(LAT0)), math.radians(1) * R

MAJOR = {"primary", "secondary", "primary_link", "secondary_link", "trunk", "trunk_link"}
MIDDLE = {"tertiary", "tertiary_link"}
FAST = {"motorway"}
REPEATS = {"sidewalk", "crossing", "traffic_island", "access_aisle", "link"}
JOIN = 45  # metres a path may be from the street it is joined to
SPUR = 60  # shorter dead-end paths are dropped


def grade(tags):
    """1 main road, 2 through street, 3 local street, 4 path, 0 dropped, -1 repeats a street."""
    kind, p = tags.get("highway"), policy(tags)
    if not p:
        return 0
    if p == 1:
        return -1 if tags.get("footway") in REPEATS or kind == "steps" and tags.get("footway") else 4
    if kind == "service":
        return 3 if tags.get("name") and tags.get("service") is None else -1
    if kind == "track":
        return 4
    return 1 if kind in MAJOR else 2 if kind in MIDDLE else 3


def xy(lon, lat):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def scan(pbf):
    ways, fast, rails, coast, named = [], [], [], [], []
    member_of, rel_tags = defaultdict(list), {}
    for o in osmium.FileProcessor(pbf, osmium.osm.RELATION):
        t = dict(o.tags)
        what = None
        if t.get("boundary") == "administrative" and t.get("name") in ("Toronto", "City of Toronto"):
            what = "city"
        elif t.get("natural") == "water":
            what = "water"
        elif t.get("leisure") in ("park", "nature_reserve", "golf_course"):
            what = "park"
        if what:
            rel_tags[o.id] = (what, t)
            for m in o.members:
                if m.type == "w" and m.role != "inner":
                    member_of[m.ref].append(o.id)
    parts = defaultdict(list)
    rings = {"water": [], "park": []}
    pos = {}
    for o in osmium.FileProcessor(pbf).with_locations():
        if o.is_node():
            t = o.tags
            if "name" in t and ("place" in t or t.get("station") == "subway"
                                or t.get("railway") in ("station", "halt") or "tourism" in t):
                named.append((dict(t), *xy(o.lon, o.lat)))
            continue
        if not o.is_way():
            continue
        t = dict(o.tags)
        use = o.id in member_of
        hw = t.get("highway")
        kind = grade(t) if hw else 0
        area = None
        if t.get("natural") == "water" or t.get("waterway") == "riverbank":
            area = "water"
        elif t.get("leisure") in ("park", "nature_reserve", "golf_course"):
            area = "park"
        rail = t.get("railway") == "subway" or t.get("railway") == "light_rail"
        poi = "name" in t and (t.get("tourism") or t.get("amenity") in ("university", "college", "hospital")
                               or t.get("shop") == "mall" or t.get("leisure") in ("stadium", "park")
                               or t.get("building") == "stadium" or t.get("railway") == "station")
        if not (use or kind or hw in FAST or area or rail or poi):
            continue
        line, refs = [], []
        for v in o.nodes:
            if v.location.valid():
                p = xy(v.lon, v.lat)
                line.append(p)
                refs.append(v.ref)
        if len(line) < 2:
            continue
        for r in member_of.get(o.id, ()):
            parts[r].append(line)
        if kind:
            pos.update(zip(refs, line))
            ways.append((kind, refs, t.get("name", "")))
        if hw in FAST:
            fast.append(line)
        if rail and t.get("service") is None:
            rails.append(line)
        if area and refs[0] == refs[-1] and len(line) > 3:
            rings[area].append(line)
        if poi:
            c = np.mean(line, axis=0)
            named.append((t, float(c[0]), float(c[1])))
    city = None
    for r, (what, t) in rel_tags.items():
        polys = list(polygonize(unary_union([LineString(l) for l in parts[r]]))) if parts[r] else []
        if what == "city":
            shape = unary_union(polys) if polys else None
            if shape is not None and (city is None or shape.area > city.area):
                city = shape
        else:
            rings[what] += [list(p.exterior.coords) for p in polys]
    return dict(ways=ways, pos=pos, fast=fast, rails=rails, rings=rings, named=named, city=city)


def network(raw):
    """Undirected multigraph of junctions with a polyline, class and name per link."""
    pos, city = raw["pos"], raw["city"].buffer(30)
    shapely.prepare(city)
    refs = list(pos)
    ok = dict(zip(refs, shapely.contains_xy(city, np.array([pos[r] for r in refs]))))
    adj = defaultdict(dict)
    repeats = set()
    for kind, line, name in raw["ways"]:
        if kind == -1:
            repeats.update(line)
            continue
        for a, b in zip(line, line[1:]):
            if a != b and ok[a] and ok[b]:
                old = adj[a].get(b)
                if old is None or kind < old[0]:
                    adj[a][b] = adj[b][a] = (kind, name)

    def split(targets, points):
        """Join each point to the nearest street, cutting that street if needed."""
        tree = shapely.STRtree([LineString((pos[a], pos[b])) for a, b in targets])
        cuts = defaultdict(list)
        geoms = [Point(pos[p]) for p in points]
        which, near = tree.query_nearest(geoms, max_distance=JOIN, all_matches=False)
        for i, k in zip(which, near):
            a, b = targets[k]
            line = tree.geometries[k]
            at = line.project(geoms[i])
            cuts[k].append((at, points[i], line.length))
        made = 0
        for k, stops in cuts.items():
            a, b = targets[k]
            tag = adj[a][b]
            chain = [a]
            for at, p, full in sorted(stops):
                if at < 8:
                    v = a
                elif full - at < 8:
                    v = b
                else:
                    v = ("cut", k, round(at))
                    if v not in pos:
                        t = at / full
                        pos[v] = tuple(pos[a][i] + t * (pos[b][i] - pos[a][i]) for i in (0, 1))
                        chain.append(v)
                if v != p and p not in adj[v]:
                    adj[v][p] = adj[p][v] = (4, "")
                    made += 1
            chain.append(b)
            if len(chain) > 2:
                del adj[a][b], adj[b][a]
                for u, v in zip(chain, chain[1:]):
                    adj[u][v] = adj[v][u] = tag
        return made

    # Paths that met a street only through a dropped way get a direct link.
    paths_only = [v for v in adj if v in repeats and all(k == 4 for k, _ in adj[v].values())]
    streets = [(a, b) for a in adj for b, (k, _) in adj[a].items() if k < 4 and str(a) < str(b)]
    joined = split(streets, paths_only)

    # Drop short dead-end paths, then keep the largest connected piece.
    changed = True
    while changed:
        changed = False
        for v in [v for v in adj if len(adj[v]) == 1]:
            chain, far = [v], 0.0
            while True:
                here = chain[-1]
                nxt = [w for w in adj[here] if len(chain) < 2 or w != chain[-2]]
                if len(nxt) != 1 or adj[here][nxt[0]][0] != 4:
                    break
                far += math.dist(pos[here], pos[nxt[0]])
                chain.append(nxt[0])
                if len(adj[nxt[0]]) > 2 or far > SPUR:
                    break
            if len(chain) > 1 and far <= SPUR and len(adj[chain[-1]]) != 1:
                for a, b in zip(chain, chain[1:]):
                    adj[a].pop(b, None)
                    adj[b].pop(a, None)
                changed = True
    left, best = {v for v in adj if adj[v]}, set()
    while left:
        root = left.pop()
        seen, stack = {root}, [root]
        while stack:
            for w in adj[stack.pop()]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        left -= seen
        best = max(best, seen, key=len)

    def joint(v):
        row = adj[v]
        return len(row) != 2 or len({k for k, _ in row.values()}) > 1

    joints = {v for v in best if joint(v)}
    links, seen = [], set()
    for a in joints:
        for b in list(adj[a]):
            chain = [a, b]
            while chain[-1] not in joints:
                chain.append(next(w for w in adj[chain[-1]] if w != chain[-2]))
            key = min((str(chain[0]), str(chain[1])), (str(chain[-1]), str(chain[-2])))
            if chain[0] == chain[-1] or key in seen:
                continue
            seen.add(key)
            kind = adj[a][b][0]
            name = Counter(adj[u][v][1] for u, v in zip(chain, chain[1:])).most_common(1)[0][0]
            links.append((chain[0], chain[-1], [pos[v] for v in chain], kind, name))
    # Of parallel links between two junctions only the shortest can be walked.
    size = lambda l: sum(map(math.dist, l, l[1:]))
    short = {}
    for a, b, line, kind, name in links:
        key = frozenset((a, b))
        if key not in short or size(line) < size(short[key][2]):
            short[key] = (a, b, line, kind, name)
    return joints, list(short.values()), joined


def main():
    raw = scan(sys.argv[1])
    print("city km2", raw["city"].area / 1e6, "bounds", raw["city"].bounds)
    joints, links, joined = network(raw)
    ids = {v: i for i, v in enumerate(sorted(joints, key=str))}
    deg = Counter()
    for a, b, *_ in links:
        deg[a] += 1
        deg[b] += 1
    print("junctions", len(ids), "links", len(links), "paths joined", joined)
    print("degrees", sorted(Counter(deg.values()).items()))
    print("links by class", sorted(Counter(l[3] for l in links).items()))
    r = lambda line: [[round(x, 1), round(y, 1)] for x, y in line]
    city = raw["city"]
    near = city.buffer(3000).envelope

    def clean(polys, least):
        shape = unary_union([Polygon(p).buffer(0) for p in polys]).intersection(near)
        shape = shape.simplify(12)
        parts = shape.geoms if hasattr(shape, "geoms") else [shape]
        return [r(p.exterior.coords) for p in parts if p.geom_type == "Polygon" and p.area > least]

    def merged(lines):
        shape = linemerge([LineString(l) for l in lines]).intersection(near).simplify(12)
        return [r(p.coords) for p in getattr(shape, "geoms", [shape]) if p.length > 60]

    nodes = [None] * len(ids)
    for v, i in ids.items():
        nodes[i] = [round(c, 1) for c in raw["pos"][v]]
    outline = max(getattr(city, "geoms", [city]), key=lambda p: p.area)
    data = dict(
        origin=[LAT0, LON0],
        attribution="© OpenStreetMap contributors, ODbL 1.0",
        nodes=nodes,
        links=[[ids[a], ids[b], r(line), kind, name] for a, b, line, kind, name in links],
        city=r(outline.simplify(20).exterior.coords),
        water=clean(raw["rings"]["water"], 40000),
        parks=clean(raw["rings"]["park"], 60000),
        fast=merged(raw["fast"]),
        subway=merged(raw["rails"]),
        named=[[t, round(x, 1), round(y, 1)] for t, x, y in raw["named"] if city.contains(Point(x, y))],
    )
    OUT.parent.mkdir(exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("water", len(data["water"]), "parks", len(data["parks"]), "fast", len(data["fast"]),
          "subway", len(data["subway"]), "named", len(data["named"]), OUT.stat().st_size)


if __name__ == "__main__":
    main()
