"""Measure walking graph size from an explicitly supplied OSM extract. Never fetches.

python toronto_counts.py EXTRACT.osm.pbf BOUNDARY.shp.json OUT_DIR
Counts go to results/toronto-counts.json. Derived tiles (ODbL) go to OUT_DIR only.
"""

from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import numpy as np
import osmium

LAT, LON, R = 43.6532, -79.3832, 6371008.8
KX, KY = math.radians(1) * R * math.cos(math.radians(LAT)), math.radians(1) * R
STRICT = {"footway", "steps", "pedestrian", "path"}
STREETS = {
    "residential", "living_street", "service", "unclassified", "track", "tertiary", "secondary",
    "primary", "tertiary_link", "secondary_link", "primary_link", "road",
}
OK = {None, "yes", "designated", "permissive"}


def policy(tags):
    """1 for the shipped campus foot policy, 2 for a street usable on foot, 0 for neither."""
    kind = tags.get("highway")
    access = tags.get("foot", tags.get("access"))
    if access not in OK or "access:conditional" in tags or "foot:conditional" in tags:
        return 0
    if tags.get("indoor") == "yes" or tags.get("area") == "yes":
        return 0
    if kind in STRICT or (kind == "cycleway" and tags.get("foot") in {"yes", "designated"}):
        return 1
    return 2 if kind in STREETS else 0


def read(pbf, ring):
    """Segments whose two ends are inside the city polygon."""
    from matplotlib.path import Path as Shape

    ids, xy, ways = {}, [], []
    reader = osmium.FileProcessor(pbf).with_locations().with_filter(osmium.filter.KeyFilter("highway"))
    for row in reader:
        if not row.is_way():
            continue
        tags = dict(row.tags)
        grade = policy(tags)
        if not grade:
            continue
        line = []
        for v in row.nodes:
            if v.location.valid():
                if v.ref not in ids:
                    ids[v.ref] = len(xy)
                    xy.append(((v.lon - LON) * KX, (v.lat - LAT) * KY))
                line.append(ids[v.ref])
        ways.append((grade, line, "name" in tags))
    xy = np.array(xy)
    inside = Shape(np.array(ring)).contains_points(xy)
    return xy, ways, inside


def adjacency(ways, inside, grades):
    graph = defaultdict(set)
    for grade, line, _ in ways:
        if grade in grades:
            for a, b in zip(line, line[1:]):
                if a != b and inside[a] and inside[b]:
                    graph[a].add(b)
                    graph[b].add(a)
    return graph


def largest(graph):
    left, best, count = set(graph), set(), 0
    while left:
        root = left.pop()
        seen, stack = {root}, [root]
        while stack:
            for v in graph[stack.pop()]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        left -= seen
        count += 1
        best = max(best, seen, key=len)
    return best, count


def contract(graph, keep):
    """Collapse degree-two chains. Any junction or dead end can still be an endpoint."""
    joints = {v for v in keep if len(graph[v]) != 2}
    out = []
    for a in joints:
        for b in graph[a]:
            path = [a, b]
            while path[-1] not in joints:
                path.append(next(v for v in graph[path[-1]] if v != path[-2]))
            if path[-1] != a and (path[0], path[1]) < (path[-1], path[-2]):
                out.append(path)
    return joints, out


def simplify(points, tolerance):
    """Iterative Douglas-Peucker."""
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        p, q, mid = points[i], points[j], points[i + 1 : j]
        d = q - p
        span = d @ d
        t = np.clip(((mid - p) @ d) / span, 0, 1) if span else np.zeros(len(mid))
        gap = np.hypot(*(mid - p - t[:, None] * d).T)
        k = int(gap.argmax())
        if gap[k] > tolerance:
            keep.add(i + 1 + k)
            stack += [(i, i + 1 + k), (i + 1 + k, j)]
    return points[sorted(keep)]


def quantiles(values):
    values = sorted(values)
    pick = lambda q: values[min(len(values) - 1, int(q * len(values)))]
    return dict(tiles=len(values), median=pick(0.5), p90=pick(0.9), max=values[-1])


def tile_stats(xy, joints, chains, size):
    """Tile size and how much of a two-level hierarchy its cut edges need."""
    cell = lambda v: tuple(np.floor(xy[v] / size).astype(int).tolist())
    where = {v: cell(v) for v in joints}
    nodes, edges, border = Counter(where.values()), Counter(), defaultdict(set)
    cuts = 0
    for path in chains:
        a, b = where[path[0]], where[path[-1]]
        edges[a] += 1
        if a != b:
            edges[b] += 1
            cuts += 1
            border[a].add(path[0])
            border[b].add(path[-1])
    ports = [len(border[t]) for t in nodes]
    return dict(
        tile_m=size,
        junctions=quantiles(nodes.values()),
        links=quantiles(edges.values()),
        boundary_junctions=quantiles(ports),
        cut_links=cuts,
        overlay_nodes=sum(ports),
        overlay_directed_shortcuts=sum(p * (p - 1) for p in ports) + 2 * cuts,
    )


def tile(xy, joints, chains, centre, radius):
    """Square tile, largest component, in the shape the shipped compiler accepts."""
    near = lambda v: np.abs(xy[v] - centre).max() <= radius
    local = [p for p in chains if near(p[0]) and near(p[-1])]
    links = defaultdict(set)
    for p in local:
        links[p[0]].add(p[-1])
        links[p[-1]].add(p[0])
    keep, _ = largest(links)
    ids = {v: i for i, v in enumerate(sorted(keep), 1)}
    nodes = [dict(id=i, x=round(xy[v][0] - centre[0], 1), y=round(xy[v][1] - centre[1], 1))
             for v, i in ids.items()]
    edges, pid = [], 0
    for p in local:
        if p[0] not in ids:
            continue
        pid += 1
        pts = xy[p]
        length = round(float(np.hypot(*np.diff(pts, axis=0).T).sum()), 2)
        shape = (simplify(pts, 2.0) - centre).round(1).tolist()
        for a, b, g in [(p[0], p[-1], shape), (p[-1], p[0], shape[::-1])]:
            edges.append(dict(id=len(edges) + 1, physical_id=pid, u=ids[a], v=ids[b],
                              weight=max(length, 0.01), geometry=g))
    return dict(nodes=nodes, edges=edges)


def main():
    pbf, boundary, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    t0 = time.time()
    ring = [((x - LON) * KX, (y - LAT) * KY) for x, y in json.loads(Path(boundary).read_text())]
    a = np.array(ring)
    area = abs(np.dot(a[:-1, 0], a[1:, 1]) - np.dot(a[1:, 0], a[:-1, 1])) / 2e6
    xy, ways, inside = read(pbf, ring)
    report = dict(
        source="© OpenStreetMap contributors, ODbL 1.0. BBBike Toronto extract",
        extract_sha256=hashlib.sha256(Path(pbf).read_bytes()).hexdigest(),
        city_area_km2=round(area, 1),
        note="Counts only. Barrier nodes and one-way foot tags are ignored.",
        policies={},
    )
    for name, grades in [("foot_paths_only", {1}), ("foot_paths_and_streets", {1, 2})]:
        graph = adjacency(ways, inside, grades)
        main_part, parts = largest(graph)
        joints, chains = contract(graph, main_part)
        ids_digits = sum(len(xy[p]) for p in chains)
        shapes = {str(tol): sum(len(simplify(xy[p], tol)) - 1 for p in chains) for tol in (2, 10)}
        degree = Counter(min(len(graph[v]), 9) for v in joints)
        report["policies"][name] = dict(
            raw_nodes=len(graph),
            raw_segments=sum(map(len, graph.values())) // 2,
            components=parts,
            largest_component_share=round(len(main_part) / len(graph), 4),
            junctions=len(joints),
            undirected_links=len(chains),
            max_degree=max(len(graph[v]) for v in joints),
            junction_degree=dict(sorted(degree.items())),
            geometry_points=ids_digits,
            drawn_segments_by_tolerance_m=shapes,
            tiles=[tile_stats(xy, joints, chains, s) for s in (1000, 2000, 4000)],
        )
        if len(grades) == 2:
            for label, centre in [("downtown", (0, 0)), ("scarborough", (11500, 13500))]:
                for radius in (250, 500, 1000, 1500):
                    data = tile(xy, joints, chains, np.array(centre), radius)
                    (out / f"{label}-{radius}.json").write_text(json.dumps(data))
                    print(label, radius, len(data["nodes"]), len(data["edges"]))
            np.savez(out / "combined.npz", xy=xy, links=np.array(
                [(p[0], p[-1], np.hypot(*np.diff(xy[p], axis=0).T).sum()) for p in chains]))
        else:
            np.savez(out / "foot.npz", xy=xy, links=np.array(
                [(p[0], p[-1], np.hypot(*np.diff(xy[p], axis=0).T).sum()) for p in chains]))
        print(name, round(time.time() - t0, 1), "s", len(joints), len(chains))
    target = Path(__file__).parent / "results" / "toronto-counts.json"
    target.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
