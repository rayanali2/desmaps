"""Build the Waterloo core network from one cached Overpass response. No dependencies."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parents[1] / "data"
CACHE = DATA / "waterloo.osm.json.gz"
ENDPOINT = "https://overpass-api.de/api/interpreter"
BBOX = (43.4655, -80.5543, 43.4791, -80.5355)
QUERY = (
    "[out:json][timeout:30][bbox:"
    + ",".join(map(str, BBOX))
    + "];(way[highway];way[building];relation[building];);(._;>>;);out body;"
)
LAT, LON = 43.4723, -80.5449
WEST, SOUTH, EAST, NORTH = -160, -345, 415, 108
RADIUS = 6371008.8
# Walkable entrance nodes on building outlines in the supplied extract.
# Davis Centre is described by an OSM multipolygon rather than a building way.
DOORS = [
    ("SLC", 43250627, 1932758446),
    ("LIB", 43250626, 2878722568),
    ("DC", 8765264, 1924311148),
    ("MC", 43250630, 3725159555),
    ("RCH", 43250607, 1983443927),
    ("NH", 43250620, 1932758443),
    ("EIT", 188703119, 1767875321),
    ("QNC", 182091547, 2878722572),
    ("STC", 370204260, 7613140841),
    ("HS", 43250611, 1503534652),
    ("SCH", 43250637, 1435948814),
    ("M3", 1342934521, 1933039840),
]
TAGS = set(
    (
        "highway access foot barrier indoor area oneway oneway:foot foot:forward "
        "foot:backward foot:conditional access:conditional building entrance level "
        "layer ref type"
    ).split()
)


def save(name, value):
    (DATA / name).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )


def cache(raw, retrieved_at):
    obj = json.loads(raw)
    if "remark" in obj or not obj.get("elements"):
        raise ValueError(obj.get("remark", "Empty response"))
    # Cache original coordinates, geometry and join IDs, excluding unrelated tags
    # such as contact details, editor notes, and commercial metadata.
    for item in obj["elements"]:
        tags = item.get("tags", {})
        keep = TAGS | ({"name"} if "building" in tags else set())
        filtered = {key: value for key, value in tags.items() if key in keep}
        if filtered:
            item["tags"] = filtered
        else:
            item.pop("tags", None)
    payload = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    CACHE.write_bytes(gzip.compress(payload, mtime=0))
    save(
        "provenance.json",
        dict(
            source="OpenStreetMap",
            attribution="© OpenStreetMap contributors",
            copyright="https://www.openstreetmap.org/copyright",
            license="https://opendatacommons.org/licenses/odbl/1-0/",
            retrieved_at=retrieved_at,
            timestamp_osm_base=obj["osm3s"]["timestamp_osm_base"],
            bbox_south_west_north_east=BBOX,
            endpoint=ENDPOINT,
            overpass_ql=QUERY,
            response_sha256=hashlib.sha256(raw).hexdigest(),
            cached_uncompressed_sha256=hashlib.sha256(payload).hexdigest(),
            cache_notes="Original Overpass geometry and IDs, filtered tags. See docs/data.md.",
        ),
    )


def project(row):
    x = RADIUS * math.cos(math.radians(LAT)) * math.radians(row["lon"] - LON)
    y = RADIUS * math.radians(row["lat"] - LAT)
    return round(x, 6), round(y, 6)


def permitted(tags):
    if tags.keys() & {"access:conditional", "foot:conditional"}:
        return False
    if tags.get("barrier") not in {None, "bollard", "cycle_barrier", "kerb", "entrance"}:
        return False
    return tags.get("foot", tags.get("access")) in {None, "yes", "designated", "permissive"}


def walk_graph(nodes, ways, xy):
    graph = defaultdict(set)
    for row in ways.values():
        tags = row.get("tags", {})
        kind = tags.get("highway")
        shared = kind == "cycleway" and tags.get("foot") in {"yes", "designated"}
        if not shared and kind not in {"footway", "steps", "pedestrian", "path"}:
            continue
        if tags.get("indoor") == "yes" or tags.get("area") == "yes" or not permitted(tags):
            continue
        if tags.keys() & {"oneway:foot", "foot:forward", "foot:backward"}:
            raise ValueError("Pedestrian direction restriction requires a new data audit")
        for a, b in zip(row["nodes"], row["nodes"][1:]):
            if not all(
                WEST <= xy[v][0] <= EAST
                and SOUTH <= xy[v][1] <= NORTH
                and permitted(nodes[v].get("tags", {}))
                for v in (a, b)
            ):
                continue
            if xy[a] != xy[b]:
                graph[a].add(b)
                graph[b].add(a)
    return graph


def reachable(graph, start):
    queue = [start]
    seen = {start}
    for v in queue:
        for neighbor in graph[v] - seen:
            queue.append(neighbor)
            seen.add(neighbor)
    return seen


def size(graph):
    return dict(nodes=len(graph), physical_edges=sum(map(len, graph.values())) // 2)


def cut(graph, doors):
    # Discard disconnected pieces and dead ends that cannot lie on a
    # positive-cost simple path between any two selected entrances.
    remaining = set(graph)
    components = []
    while remaining:
        component = reachable(graph, min(remaining))
        remaining -= component
        components.append(component)
    main = max(components, key=len)
    if not doors <= main:
        raise ValueError(f"Entrance(s) detached, review the extract: {doors - main}")
    core = {v: graph[v].copy() for v in main}
    before = size(core)
    leaves = [v for v in core if len(core[v]) == 1 and v not in doors]
    for v in leaves:
        (neighbor,) = core.pop(v)
        core[neighbor].remove(v)
        if len(core[neighbor]) == 1 and neighbor not in doors:
            leaves.append(neighbor)
    return core, dict(
        clipped=size(graph), components=len(components), largest=before, pruned=size(core)
    )


def chains(graph, doors):
    joints = doors | {v for v, ns in graph.items() if len(ns) != 2}
    used, pairs = set(), set()
    for start in sorted(joints):
        for second in sorted(graph[start], key=lambda v: (v not in joints, v)):
            if (start, second) in used:
                continue
            path = [start, second]
            while path[-1] not in joints:
                (onward,) = graph[path[-1]] - {path[-2]}
                path.append(onward)
            end = path[-1]
            used.add((end, path[-2]))
            if start == end:
                continue  # a positive-cost loop through no other terminal
            if (start, end) in pairs:
                # Retain a bend to keep parallel alternatives independently addressable.
                k = len(path) // 2
                if len(path) < 3:
                    raise ValueError("Direct arc after a parallel chain; review topology")
                yield path[: k + 1]
                yield path[k:]
            else:
                pairs.add((start, end))
                yield path


def landmarks(nodes, ways, relations, ids):
    result = []
    for short, feature, entrance in DOORS:
        kind = "relation" if short == "DC" else "way"
        building = (relations if kind == "relation" else ways)[feature]
        outline = (
            building
            if kind == "way"
            else ways[next(m["ref"] for m in building["members"] if m["role"] == "outer")]
        )
        node = nodes[entrance]
        if entrance not in outline["nodes"] or node["tags"]["entrance"] not in {"yes", "main"}:
            raise ValueError(f"Review door for {short}")
        # The feature's entrance is itself a graph vertex, hence exact nearest snap.
        result.append(
            dict(
                name=building["tags"]["name"],
                short=short,
                node=ids[entrance],
                osm_feature=f"{kind}/{feature}",
                osm_entrance=entrance,
                lat=node["lat"],
                lon=node["lon"],
                snap_m=0.0,
            )
        )
    return result


def validate(network):
    nodes, edges = network["nodes"], network["edges"]
    points = {n["id"]: (n["x"], n["y"]) for n in nodes}
    assert list(points) == list(range(1, len(nodes) + 1))
    assert all(math.isfinite(c) for point in points.values() for c in point)
    graph = defaultdict(set)
    for i, edge in enumerate(edges, 1):
        a, b, path = edge["u"], edge["v"], edge["geometry"]
        assert edge["id"] == i and edge["physical_id"] == (i + 1) // 2
        assert b not in graph[a] and a != b
        graph[a].add(b)
        assert tuple(path[0]) == points[a] and tuple(path[-1]) == points[b]
        assert 0 < edge["weight"] < math.inf
        assert abs(edge["weight"] - math.fsum(map(math.dist, path, path[1:]))) < 1e-8
        assert edge["weight"] + 1e-8 >= math.dist(points[a], points[b])
        if i % 2 == 0:
            reverse = edges[i - 2]
            assert reverse["geometry"] == path[::-1] and reverse["weight"] == edge["weight"]
    assert reachable(graph, 1) == set(points)
    assert len({l["node"] for l in network["landmarks"]}) == len(DOORS)


def simplify(line, tolerance=2.0):
    """Douglas–Peucker for visual context only. Routing geometry stays intact."""
    if len(line) < 3:
        return line
    (x, y), (u, v) = line[0], line[-1]
    dx, dy = u - x, v - y
    denom = dx * dx + dy * dy

    def deviation(point):
        a, b = point
        f = ((a - x) * dx + (b - y) * dy) / denom if denom else 0
        f = min(1, max(0, f))
        return math.dist(point, (x + dx * f, y + dy * f))

    dist, index = max((deviation(p), i) for i, p in enumerate(line))
    if dist <= tolerance:
        return [line[0], line[-1]]
    return simplify(line[: index + 1], tolerance)[:-1] + simplify(line[index:], tolerance)


def buildings(ways, xy):
    outlines = []
    for key, row in sorted(ways.items()):
        if key != 43250595 and row.get("tags", {}).get("building") not in {"university", "house"}:
            continue
        line = [xy[v] for v in row["nodes"]]
        if line[0] != line[-1] or not all(
            WEST <= x <= EAST + 15 and SOUTH - 30 <= y <= NORTH + 25 for x, y in line
        ):
            continue
        outline = [[round(x, 1), round(y, 1)] for x, y in simplify(line)[:-1]]
        if len(outline) >= 3:
            outlines.append(outline)
    return outlines


def build():
    provenance = json.loads((DATA / "provenance.json").read_text(encoding="utf8"))
    raw = gzip.decompress(CACHE.read_bytes())
    if hashlib.sha256(raw).hexdigest() != provenance["cached_uncompressed_sha256"]:
        raise ValueError("Cache does not match provenance")
    elements = json.loads(raw)["elements"]
    nodes, ways, relations = [
        {e["id"]: e for e in elements if e["type"] == kind} for kind in ("node", "way", "relation")
    ]
    xy = {key: project(row) for key, row in nodes.items()}
    doors = {v for _, _, v in DOORS}
    core, counts = cut(walk_graph(nodes, ways, xy), doors)
    paths = sorted(chains(core, doors))
    ids = {v: i for i, v in enumerate(sorted({v for p in paths for v in (p[0], p[-1])}), 1)}
    edges = []
    for pid, path in enumerate(paths, 1):
        line = [xy[v] for v in path]
        length = round(math.fsum(map(math.dist, line, line[1:])), 9)
        for a, b, geometry in [(path[0], path[-1], line), (path[-1], path[0], line[::-1])]:
            edges.append(
                dict(
                    id=len(edges) + 1,
                    physical_id=pid,
                    u=ids[a],
                    v=ids[b],
                    weight=length,
                    geometry=geometry,
                )
            )
    counts["simplified"] = dict(
        nodes=len(ids), directed_edges=len(edges), physical_edges=len(paths)
    )
    metadata = {k: provenance[k] for k in ("source", "attribution", "license", "retrieved_at")}
    metadata.update(
        units="m",
        synthetic=False,
        area="University of Waterloo campus core",
        projection="local equirectangular",
        origin_lat_lon=[LAT, LON],
        radius_m=RADIUS,
        clip_xy=[WEST, SOUTH, EAST, NORTH],
        counts=counts,
    )
    network = dict(
        metadata=metadata,
        nodes=[dict(id=i, x=xy[v][0], y=xy[v][1], osm_id=v) for v, i in ids.items()],
        edges=edges,
        landmarks=landmarks(nodes, ways, relations, ids),
    )
    validate(network)
    save("network.json", network)
    save(
        "context.json",
        dict(
            attribution=metadata["attribution"],
            license=metadata["license"],
            buildings=buildings(ways, xy),
        ),
    )
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="fetch if cache is missing")
    args = parser.parse_args()
    if args.fetch and not CACHE.exists():
        request = Request(
            ENDPOINT + "?" + urlencode({"data": QUERY}),
            headers={"User-Agent": "DesMaps/1.0 (Waterloo campus calculator demonstration)"},
        )
        with urlopen(request, timeout=60) as response:
            cache(response.read(), datetime.now(timezone.utc).isoformat(timespec="seconds"))
    build()
