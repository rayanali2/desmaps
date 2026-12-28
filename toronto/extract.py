"""Extract a downtown Toronto walking tile from a supplied OSM extract.

Two passes over the .osm.pbf: the first collects water relation members, the
second gathers geometry, the walkable network, roads for display, rail lines,
water polygons and named landmarks. The network rule is identical to the
measured study in experiments/scale (foot paths plus streets usable on foot).

Needs osmium and numpy; never fetches anything. Run with a Python that has
them, for example the study virtualenv:

    PYTHONPATH=. venv/bin/python -m toronto.extract Toronto.osm.pbf

Output: toronto/data/raw_tile.json plus toronto/data/provenance.json.
Contains information from OpenStreetMap contributors, ODbL 1.0.
"""

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import osmium

from experiments.scale import toronto_counts as TC

# Downtown core. Centre chosen so Union Station, the CN Tower, St. Lawrence
# Market, the Eaton Centre and the south edge of the university all fit.
CENTRE_LAT, CENTRE_LON = 43.6520, -79.3830
HALF_M = 1300  # extraction box half-side; build crops to a smaller tile
ROUND = 0.1  # stored coordinate precision, metres

KX = math_kx = None  # set in main from TC constants
CYX = None


def to_xy(lon, lat):
    return np.array([(lon - TC.LON) * TC.KX - CYX[0], (lat - TC.LAT) * TC.KY - CYX[1]])


def simplify(points, tolerance):
    """Pure-python Douglas-Peucker for a small polyline."""
    points = [tuple(p) for p in points]
    if len(points) <= 2:
        return points
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        (ax, ay), (bx, by) = points[i], points[j]
        dx, dy = bx - ax, by - ay
        span = dx * dx + dy * dy
        worst, worst_i = 0.0, None
        for k in range(i + 1, j):
            px, py = points[k][0] - ax, points[k][1] - ay
            t = min(1.0, max(0.0, (px * dx + py * dy) / span)) if span else 0.0
            gx, gy = px - t * dx, py - t * dy
            d = gx * gx + gy * gy
            if d > worst:
                worst, worst_i = d, k
        if worst**0.5 > tolerance:
            keep.add(worst_i)
            stack += [(i, worst_i), (worst_i, j)]
    return [points[i] for i in sorted(keep)]


def length(points):
    return float(sum(np.hypot(*(np.array(b) - np.array(a))) for a, b in zip(points, points[1:])))


# Landmark short labels and OSM names to look for inside the tile.
LANDMARKS = [
    ("Union Station", "UNION", ["Union Station", "Toronto Union Station"]),
    ("CN Tower", "CN TOWER", ["CN Tower"]),
    ("CF Toronto Eaton Centre", "EATON", ["CF Toronto Eaton Centre", "Toronto Eaton Centre"]),
    ("St. Lawrence Market", "MARKET", ["St. Lawrence Market South", "St. Lawrence Market"]),
    ("Rogers Centre", "ROGERS", ["Rogers Centre", "SkyDome"]),
    ("Scotiabank Arena", "ARENA", ["Scotiabank Arena"]),
    ("Nathan Phillips Square", "NATHAN PHILLIPS", ["Nathan Phillips Square"]),
    ("Toronto City Hall", "CITY HALL", ["Toronto City Hall"]),
    ("Old City Hall", "OLD CITY HALL", ["Old City Hall"]),
    ("Roy Thomson Hall", "RTH", ["Roy Thomson Hall"]),
    ("Art Gallery of Ontario", "AGO", ["Art Gallery of Ontario"]),
    ("Ripley's Aquarium", "AQUARIUM", ["Ripley's Aquarium of Canada"]),
    ("Metro Toronto Convention Centre", "MTCC", ["Metro Toronto Convention Centre - North Building"]),
    ("Hockey Hall of Fame", "HHOF", ["Hockey Hall of Fame"]),
    ("Meridian Hall", "MERIDIAN", ["Meridian Hall"]),
    ("Fairmont Royal York", "ROYAL YORK", ["Fairmont Royal York Hotel"]),
    ("Gooderham Building", "FLATIRON", ["Gooderham Building"]),
    ("Cathedral of St. James", "ST JAMES", ["Cathedral Church of St. James"]),
    ("University College, U of T", "U OF T", ["University College"]),
    ("Massey Hall", "MASSEY", ["Massey Hall"]),
    ("Toronto Railway Museum", "RAIL MUSEUM", ["Toronto Railway Museum"]),
    ("Berczy Park", "BERCZY", ["Berczy Park"]),
]

# Extra names worth a map label when they appear in the data.
PLACE_LABELS = [
    "Yonge-Dundas Square", "Sankofa Square", "Roundhouse Park", "Harbourfront Centre",
    "Queen's Park", "Osgoode Hall", "Four Seasons Centre", "Princess of Wales Theatre",
    "TIFF Bell Lightbox", "St. Andrew's", "Grange Park", "Berczy Park",
    "David Pecaut Square", "Trinity Square", "Cloud Gardens", "Devonian Pond",
]

PARK_LEISURE = {"park", "garden", "playground", "common"}
PARK_LANDUSE = {"grass", "recreation_ground", "village_green", "greenfield"}

MAJOR = {"primary", "secondary", "tertiary", "primary_link", "secondary_link",
         "tertiary_link", "trunk", "trunk_link", "motorway", "motorway_link"}
DISPLAY = {"motorway", "trunk", "motorway_link", "trunk_link", "construction"}
RAIL = {"rail"}
WATER_KEYS = ("water", "riverbank")


def policy(tags):
    return TC.policy(tags)


def collect(pbf):
    """Two passes. Returns everything the tile build needs."""
    water_members = set()
    reader = osmium.FileProcessor(pbf)
    for o in reader:
        if o.is_relation():
            t = dict(o.tags)
            if t.get("natural") == "water" or t.get("waterway") in WATER_KEYS:
                for m in o.members:
                    if m.type == "w":
                        water_members.add(m.ref)

    xy, ways = {}, {}
    node_xy = {}
    named = []  # (name, tags-dict, kind, xy-centre, ring or None)
    water_ways, rails, display, buildings, parks = [], [], [], [], []
    reader = osmium.FileProcessor(pbf).with_locations()
    for o in reader:
        if o.is_node():
            t = dict(o.tags)
            if t.get("name") and o.location.valid():
                p = to_xy(o.lon, o.lat)
                if abs(p[0]) <= HALF_M and abs(p[1]) <= HALF_M:
                    node_xy[o.id] = p
                    named.append((t["name"], t, "node", p, None))
            continue
        if not o.is_way():
            continue
        t = dict(o.tags)
        refs = [n.ref for n in o.nodes]
        locs = [n.location for n in o.nodes]
        line = [to_xy(l.lon, l.lat) for l in locs if l.valid()]
        if len(line) < 2:
            continue
        inside = any(abs(p[0]) <= HALF_M and abs(p[1]) <= HALF_M for p in line)
        near = inside or any(abs(p[0]) <= HALF_M + 400 and abs(p[1]) <= HALF_M + 400 for p in line)
        is_water = o.id in water_members or t.get("natural") in ("water", "coastline") or \
            t.get("waterway") in WATER_KEYS
        if is_water and near:
            water_ways.append((o.id, t, line, refs[0] == refs[-1]))
        if not inside:
            continue
        kind = t.get("railway")
        if kind in RAIL:
            rails.append(line)
        closed = refs[0] == refs[-1]
        if closed and t.get("building"):
            buildings.append((line, t.get("building")))
        if closed and (t.get("leisure") in PARK_LEISURE or t.get("landuse") in PARK_LANDUSE):
            parks.append(line)
        hw = t.get("highway")
        if hw in DISPLAY and policy(t) == 0:
            display.append((line, hw))
        grade = policy(t) if hw else 0
        if grade:
            ways[o.id] = (grade, refs, line, t)
        if t.get("name"):
            named.append((t["name"], t, "way", line, line if refs[0] == refs[-1] else None))
    return dict(named=named, water=water_ways, rails=rails, display=display,
                buildings=buildings, parks=parks, highways=ways)


def build_graph(highways, half):
    """Junctions and chains inside the box, mirroring the study pipeline."""
    ids, xy, seg = {}, [], []
    for ref, (grade, refs, line, tags) in highways.items():
        line_ids = []
        ok = True
        for r, p in zip(refs, line):
            if r not in ids:
                ids[r] = len(xy)
                xy.append(p)
            line_ids.append(ids[r])
        seg.append((ref, grade, line_ids, tags))
    xy = np.array(xy)
    inside = (np.abs(xy).max(axis=1) <= half)
    graph = defaultdict(set)
    edge_way = defaultdict(list)
    for ref, grade, line, tags in seg:
        for a, b in zip(line, line[1:]):
            if a != b and inside[a] and inside[b]:
                graph[a].add(b)
                graph[b].add(a)
                edge_way[(min(a, b), max(a, b))].append(ref)
    keep, _ = TC.largest(graph)
    joints = {v for v in keep if len(graph[v]) != 2}
    chains = []
    for a in joints:
        for b in graph[a]:
            path = [a, b]
            while path[-1] not in joints:
                path.append(next(v for v in graph[path[-1]] if v != path[-2]))
            if path[-1] != a and (path[0], path[1]) < (path[-1], path[-2]):
                chains.append(path)

    def chain_meta(path):
        names, kinds = Counter(), Counter()
        for a, b in zip(path, path[1:]):
            for ref in edge_way[(min(a, b), max(a, b))]:
                _, grade, _, tags = highways[ref]
                if tags.get("name"):
                    names[tags["name"]] += 1
                kinds[(tags.get("highway") or "?")] += 1
        name = names.most_common(1)[0][0] if names else ""
        hw = kinds.most_common(1)[0][0]
        cls = "major" if hw in MAJOR else ("path" if hw in TC.STRICT or hw == "cycleway" else "street")
        return name, cls, hw

    local = [p for p in chains if np.abs(xy[p[0]]).max() <= half and np.abs(xy[p[-1]]).max() <= half]
    links = defaultdict(set)
    for p in local:
        links[p[0]].add(p[-1])
        links[p[-1]].add(p[0])
    keep2, _ = TC.largest(links)
    idmap = {v: i for i, v in enumerate(sorted(keep2), 1)}
    nodes = [dict(id=i, x=round(float(xy[v][0]), 1), y=round(float(xy[v][1]), 1))
             for v, i in idmap.items()]
    edges, paths = [], []
    for p in local:
        if p[0] not in idmap:
            continue
        name, cls, hw = chain_meta(p)
        pts = xy[p]
        dist = round(float(np.hypot(*np.diff(pts, axis=0).T).sum()), 2)
        shape = [list(map(lambda q: round(float(q), 1), pt)) for pt in simplify(pts, 2.0)]
        pid = len(paths) + 1
        paths.append(dict(id=pid, name=name, kind=cls, highway=hw, length=dist))
        for a, b, g in [(p[0], p[-1], shape), (p[-1], p[0], shape[::-1])]:
            edges.append(dict(id=len(edges) + 1, physical_id=pid, u=idmap[a], v=idmap[b],
                              weight=max(dist, 0.01), geometry=g, kind=cls, name=name))
    return nodes, edges, paths


def clip_line(line, half):
    """Sub-polylines of `line` inside the box, interpolated at the boundary."""
    out, cur = [], []

    def inter(a, b):
        # crossing point of segment a->b with the box
        r = [0, 1]
        for axis in (0, 1):
            for lim in (-half, half):
                d = b[axis] - a[axis]
                if d:
                    t = (lim - a[axis]) / d
                    if 0 < t < 1:
                        r.append(t)
        r.sort()
        return [a + (b - a) * t for t in r]

    for a, b in zip(line, line[1:]):
        pts = inter(np.array(a), np.array(b))
        for p, q in zip(pts, pts[1:]):
            mid = (p + q) / 2
            good = abs(mid[0]) <= half and abs(mid[1]) <= half
            if good:
                if not cur or np.hypot(*(cur[-1] - p)) > 1e-6:
                    cur.append(tuple(p))
                cur.append(tuple(q))
            elif cur:
                out.append(cur)
                cur = []
    if cur:
        out.append(cur)
    return [l for l in out if len(l) > 1]


def _simple(ring):
    """True if no two non-adjacent edges of the ring cross."""
    n = len(ring)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        for j in range(i + 2, n):
            if j == n - 1 and i == 0:
                continue
            c, d = ring[j], ring[(j + 1) % n]

            def cross(p, q, r):
                return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

            if (cross(a, b, c) * cross(a, b, d) < 0
                    and cross(c, d, a) * cross(c, d, b) < 0):
                return False
    return True


def _perimeter_t(p, B):
    """Clockwise position on the box boundary, 0 at the top-left corner."""
    x, y = p
    if abs(x - B) < 1e-3:
        return 2 * B + (B - y)      # right edge, heading down
    if abs(y + B) < 1e-3:
        return 4 * B + (B - x)      # bottom edge, heading left
    if abs(x + B) < 1e-3:
        return 6 * B + (y + B)      # left edge, heading up
    return x + B                    # top edge, heading right


def _boundary_arc(p, q, B, clockwise):
    """Points walking the box boundary from p to q in one direction."""
    per = 8 * B
    tp, tq = _perimeter_t(p, B), _perimeter_t(q, B)
    d = (tq - tp) % per if clockwise else (tp - tq) % per
    corners = [(-B, B), (B, B), (B, -B), (-B, -B)]
    ct = [0, 2 * B, 4 * B, 6 * B, per]

    def point(t):
        t %= per
        for k in range(4):
            if ct[k] <= t <= ct[k + 1]:
                u = (t - ct[k]) / (2 * B)
                a, b = corners[k], corners[(k + 1) % 4]
                return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)

    path = [tuple(p)]
    steps = max(2, int(d // 100) + 1)
    for i in range(1, steps + 1):
        path.append(point(tp + d * i / steps if clockwise else tp - d * i / steps))
    return path


def _contains(ring, pt):
    """Ray casting point-in-polygon."""
    inside = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a[1] > pt[1]) != (b[1] > pt[1]):
            x = a[0] + (pt[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
            if pt[0] < x:
                inside = not inside
    return inside


def water_polygons(water_ways, rel_members, half):
    """Closed rings plus open shoreline closed along the box edge."""
    rings, lines = [], []
    for wid, t, line, closed in water_ways:
        if closed and len(line) >= 4:
            if _simple(line):
                rings.append(line)
            else:
                # A mangled multipolygon ring: treat it as open shoreline so
                # it is closed along the box edge instead of self-crossing.
                lines.extend(clip_line(line, half + 60))
        elif not closed:
            lines.extend(clip_line(line, half + 60))
    # Join open shoreline pieces end to end, any matching orientation.
    joined = []
    for l in lines:
        for j in joined:
            for rev_j, rev_l in ((False, False), (False, True),
                                 (True, False), (True, True)):
                a = j[-1] if not rev_j else j[0]
                b = l[0] if not rev_l else l[-1]
                if np.hypot(*(np.array(a) - np.array(b))) < 1:
                    piece = list(l[1:]) if not rev_l else list(l[::-1][1:])
                    if rev_j:
                        j[:0] = piece
                    else:
                        j.extend(piece)
                    break
            else:
                continue
            break
        else:
            joined.append(list(l))
    B = half
    for l in joined:
        for seg in clip_line(l, B):
            a, b = seg[0], seg[-1]
            # Which arc keeps the water inside? Offset a probe point from the
            # segment midpoint toward the nearest box edge (the water side)
            # and keep the arc whose ring contains it.
            mx, my = seg[len(seg) // 2]
            gaps = [B - abs(mx), B - abs(my)]
            if gaps[1] <= gaps[0]:
                probe = (mx, my + (-60 if my < 0 else 60))
            else:
                probe = (mx + (-60 if mx < 0 else 60), my)
            for cw in (True, False):
                ring = seg + _boundary_arc(b, a, B, cw)
                if _contains(ring, probe):
                    rings.append(ring)
                    break
    return [simplify(r, 4.0) for r in rings if length(r) > 3]


def landmark_points(named, node_list, half):
    """Match curated names to features. Snap each to the nearest junction."""
    found = {}
    for name, tags, kind, geom, ring in named:
        found.setdefault(name, (tags, kind, geom, ring))
    pins = []
    for label, short, alts in LANDMARKS:
        match = next((a for a in alts if a in found), None)
        if not match:
            continue
        tags, kind, geom, ring = found[match]
        if kind == "node":
            centre = np.array(geom)
            foot = None
        else:
            pts = np.array(geom)
            centre = pts.mean(axis=0)
            foot = simplify(geom, 3.0) if ring else None
        pins.append(dict(name=label, short=short, osm_name=match,
                         kind=tags.get("tourism") or tags.get("amenity") or tags.get("leisure")
                         or tags.get("railway") or tags.get("building") or tags.get("shop") or "?",
                         x=round(float(centre[0]), 1), y=round(float(centre[1]), 1),
                         footprint=[[round(float(p[0]), 1), round(float(p[1]), 1)]
                                    for p in (foot or [])]))
    # Nearest junction snap, done in build (needs the cropped graph).
    extra = []
    for want in PLACE_LABELS:
        for name, tags, kind, geom, ring in named:
            if name == want and kind == "way":
                pts = np.array(geom)
                extra.append(dict(name=want, x=round(float(pts[:, 0].mean()), 1),
                                  y=round(float(pts[:, 1].mean()), 1)))
                break
    return pins, extra


def main():
    pbf = Path(sys.argv[1])
    out = Path("toronto/data")
    global CYX
    CYX = ((CENTRE_LON - TC.LON) * TC.KX, (CENTRE_LAT - TC.LAT) * TC.KY)
    got = collect(str(pbf))
    nodes, edges, paths = build_graph(got["highways"], HALF_M)
    pins, places = landmark_points(got["named"], nodes, HALF_M)
    water = water_polygons(got["water"], None, HALF_M)
    def rings(rows):
        out = []
        for line in rows:
            if not any(abs(p[0]) <= HALF_M + 60 and abs(p[1]) <= HALF_M + 60 for p in line):
                continue
            ring = simplify(line, 3.0)
            if len(ring) >= 4 and length(ring) > 20:
                out.append(ring)
        return out
    buildings = rings(l for l, _ in got["buildings"])
    parks = rings(got["parks"])
    rails = [simplify(l, 4.0) for l in got["rails"]
             if any(abs(p[0]) <= HALF_M and abs(p[1]) <= HALF_M for p in l)]
    display = [(simplify(l, 5.0), hw) for l, hw in got["display"]
               if any(abs(p[0]) <= HALF_M and abs(p[1]) <= HALF_M for p in l)]
    sha = hashlib.sha256(pbf.read_bytes()).hexdigest()
    data = dict(
        metadata=dict(
            source="OpenStreetMap", attribution="© OpenStreetMap contributors",
            license="https://opendatacommons.org/licenses/odbl/1-0/",
            units="m", synthetic=False, area="Downtown Toronto",
            projection="local equirectangular",
            origin_lat_lon=[CENTRE_LAT, CENTRE_LON],
            half_m=HALF_M,
            counts=dict(nodes=len(nodes), directed_edges=len(edges), paths=len(paths),
                        pins=len(pins), water_rings=len(water), rail_lines=len(rails),
                        display_roads=len(display), buildings=len(buildings),
                        parks=len(parks))),
        nodes=nodes, edges=edges, paths=paths,
        landmarks=pins, water=water, rails=rails, display=display, places=places,
        buildings=buildings, parks=parks,
    )
    (out / "raw_tile.json").write_text(json.dumps(data))
    (out / "provenance.json").write_text(json.dumps(dict(
        source="OpenStreetMap", attribution="© OpenStreetMap contributors",
        copyright="https://www.openstreetmap.org/copyright",
        license="https://opendatacommons.org/licenses/odbl/1-0/",
        extract="BBBike Toronto OSM extract", extract_sha256=sha,
        extract_file=pbf.name,
        note="Processed locally by toronto/extract.py. Foot gates and foot one-way rules are ignored, matching the measured study.",
    ), indent=2) + "\n")
    print(json.dumps(data["metadata"]["counts"], indent=1))


if __name__ == "__main__":
    main()
