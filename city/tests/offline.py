"""Packed-data checks that do not open the calculator."""

from __future__ import annotations

import heapq
import json
import random
from collections import Counter, defaultdict

from city.pack import LIMIT, chunk, segment
from city.tests.solver import FAR, City
from city.tests.stamp import stamp


def _decode_link(raw):
    a = raw % 1000
    b = (raw // 1000) % 1000
    first = (raw // 10**6) % 10**4
    segs = (raw // 10**10) % 100
    opened = raw // 10**12
    return a, b, first, segs, opened


def check_lists(city, state=None):
    failures = []
    checked = 0
    groups = {
        "nodes": city["nodes"],
        "links": city["links"],
        "streams": city["streams"],
        "arcs": city["arcs"],
        "cross_stream": [city["cross_stream"]],
        "border": [city["border"]],
        "first": [city["first"]],
        "corners": [city["corners"]],
    }
    for name, rows in groups.items():
        lists, _ = chunk(rows) if name != "cross_stream" else ([city["cross_stream"]], None)
        if name in ("border", "first", "corners"):
            lists = [list(rows)] if name != "border" else [[x for pair in city["border"] for x in pair]]
        for i, lst in enumerate(lists, 1):
            checked += 1
            if len(lst) >= 10000:
                failures.append(f"{name} list {i} has {len(lst)} numbers")
            if name in ("nodes", "links", "streams", "arcs") and len(lst) > LIMIT:
                failures.append(f"{name} list {i} exceeds pack.LIMIT {LIMIT}: {len(lst)}")
    if state is not None:
        for row in state["expressions"]["list"]:
            latex = row.get("latex") or ""
            if "=[" not in latex:
                continue
            body = latex.split("=[", 1)[1]
            if not body.endswith("]"):
                continue
            inner = body[:-1]
            n = 0 if inner == "" else inner.count(",") + 1
            checked += 1
            if n >= 10000:
                failures.append(f"state list {row.get('id')} has {n} numbers")
    return {"checked": checked, "failures": failures}


def check_links(city_obj: City):
    city = city_obj.packed
    net = city_obj.net
    failures = []
    members = [[] for _ in city["nodes"]]
    for v, c in enumerate(city_obj.cell):
        members[c].append(v)
    for vs in members:
        vs.sort(key=lambda v: city_obj.local[v])
    bridges = set(city_obj.cells["bridges"])
    inside = defaultdict(list)
    for i, (x, y, *_) in enumerate(net["links"]):
        if city_obj.cell[x] == city_obj.cell[y]:
            inside[city_obj.cell[x]].append(i)
    by_ends = defaultdict(list)
    for i, (x, y, *_) in enumerate(net["links"]):
        by_ends[frozenset((x, y))].append(i)
    seen = []
    decoded = 0
    for c, rows in enumerate(city["links"]):
        stream = city["streams"][c]
        lo = city["corners"][c]
        for raw in rows:
            decoded += 1
            a, b, first, segs, opened = _decode_link(raw)
            if not (1 <= a <= len(members[c]) and 1 <= b <= len(members[c])):
                failures.append(f"cell {c+1} link locals {a},{b} out of range")
                continue
            if segs < 1 or first < 1 or first + segs > len(stream):
                failures.append(f"cell {c+1} link first={first} segs={segs} outside stream {len(stream)}")
                continue
            va, vb = members[c][a - 1], members[c][b - 1]
            pts = []
            for k in range(first, first + segs + 1):
                code = stream[k - 1]
                pts.append((code // 10**4 + lo[0], code % 10**4 + lo[1]))
            match = None
            for i in by_ends[frozenset((va, vb))]:
                line = city_obj.lines[i]
                if pts == line or pts == line[::-1]:
                    match = i
                    break
            if match is None:
                failures.append(f"cell {c+1} packed link {raw} did not decode to a real link")
                continue
            seen.append(match)
            want_open = 0 if match in bridges else 1
            if opened != want_open:
                failures.append(f"link {match} open flag {opened} expected {want_open}")
            if city_obj.lengths[match] != max(1, sum(segment(p, q) for p, q in zip(city_obj.lines[match], city_obj.lines[match][1:]))):
                failures.append(f"link {match} length mismatch")
    # Crossing links live in the cross lists, stored once each in the stream.
    cross_seen = []
    stream = city["cross_stream"]
    pieces = []
    cur = []
    for code in stream:
        if code == 0:
            if cur:
                pieces.append(cur)
                cur = []
        else:
            cur.append(code)
    if cur:
        pieces.append(cur)
    piece_set = {tuple(p) for p in pieces} | {tuple(p[::-1]) for p in pieces}
    border = city_obj.cells["border"]
    rank = {v: i for i, v in enumerate(sorted(border, key=lambda v: city_obj.new[v]), 1)}
    for i, (a, b, *_) in enumerate(net["links"]):
        if city_obj.cell[a] == city_obj.cell[b]:
            continue
        line = city_obj.lines[i]
        codes = tuple(x * 10**5 + y for x, y in line)
        if codes not in piece_set:
            failures.append(f"crossing link {i} missing from cross stream")
        else:
            cross_seen.append(i)
        if a not in rank or b not in rank:
            failures.append(f"crossing link {i} ends are not both border junctions")
    counts = Counter(seen)
    missing = [i for i, (a, b, *_) in enumerate(net["links"]) if city_obj.cell[a] == city_obj.cell[b] and counts[i] == 0]
    extra = [i for i, n in counts.items() if n != 1]
    if missing:
        failures.append(f"{len(missing)} inside links missing, e.g. {missing[:5]}")
    if extra:
        failures.append(f"{len(extra)} inside links packed more than once, e.g. {extra[:5]}")
    if len(cross_seen) != sum(1 for a, b, *_ in net["links"] if city_obj.cell[a] != city_obj.cell[b]):
        failures.append("crossing link count mismatch")
    return {
        "decoded_inside": decoded,
        "unique_inside": len(counts),
        "crossing": len(cross_seen),
        "failures": failures,
    }


def check_shortcuts(city_obj: City):
    """Each stored shortcut equals Dijkstra inside its cell; chains recover all border pairs."""
    cells = city_obj.cells
    part = cells["part"]
    members = defaultdict(list)
    for v, c in enumerate(part):
        members[c].append(v)
    inside = defaultdict(list)
    for i, (a, b, *_) in enumerate(city_obj.net["links"]):
        if part[a] == part[b]:
            inside[part[a]].append(i)
    border = set(cells["border"])
    stored = {(min(a, b), max(a, b)): d for a, b, d in cells["short"]}
    failures = []
    checked_pairs = 0
    for c, vs in members.items():
        local_adj = {v: [] for v in vs}
        for i in inside[c]:
            a, b, *_ = city_obj.net["links"][i]
            w = city_obj.lengths[i]
            local_adj[a].append((b, w))
            local_adj[b].append((a, w))
        borders = [v for v in vs if v in border]
        dist_from = {}
        for s in borders:
            dist = {s: 0}
            heap = [(0, s)]
            while heap:
                d, u = heapq.heappop(heap)
                if d != dist[u]:
                    continue
                for v, w in local_adj[u]:
                    nd = d + w
                    if nd < dist.get(v, FAR):
                        dist[v] = nd
                        heapq.heappush(heap, (nd, v))
            dist_from[s] = dist
        for i, a in enumerate(borders):
            for b in borders[i + 1 :]:
                checked_pairs += 1
                d = dist_from[a].get(b, FAR)
                key = (min(a, b), max(a, b))
                if key in stored and stored[key] != d:
                    failures.append(f"shortcut {key} stored {stored[key]} dijkstra {d}")
        # Shortcut graph inside the cell must recover every finite border pair.
        short_adj = {v: [] for v in borders}
        for a, b, d in cells["short"]:
            if a in short_adj and b in short_adj:
                short_adj[a].append((b, d))
                short_adj[b].append((a, d))
        for s in borders:
            dist = {s: 0}
            heap = [(0, s)]
            while heap:
                d, u = heapq.heappop(heap)
                if d != dist[u]:
                    continue
                for v, w in short_adj[u]:
                    nd = d + w
                    if nd < dist.get(v, FAR):
                        dist[v] = nd
                        heapq.heappush(heap, (nd, v))
            for g in borders:
                full = dist_from[s].get(g, FAR)
                got = dist.get(g, FAR)
                if full < FAR and got != full:
                    failures.append(f"cell {c} border {s}->{g} shortcuts {got} dijkstra {full}")
                    break
                if full >= FAR and got < FAR:
                    failures.append(f"cell {c} border {s}->{g} shortcuts connected but dijkstra is not")
                    break
    unused = [key for key in stored if key[0] not in border or key[1] not in border]
    if unused:
        failures.append(f"{len(unused)} shortcuts are not between border junctions")
    return {"border_pairs_checked": checked_pairs, "shortcuts": len(stored), "failures": failures}


def _overlay_graph(city_obj: City):
    cells = city_obj.cells
    adj = defaultdict(list)
    for a, b, d in cells["short"]:
        adj[a].append((b, d))
        adj[b].append((a, d))
    for i, (a, b, *_) in enumerate(city_obj.net["links"]):
        if city_obj.cell[a] != city_obj.cell[b]:
            w = city_obj.lengths[i]
            adj[a].append((b, w))
            adj[b].append((a, w))
    return adj


def _dijkstra_map(adj, start, allowed=None):
    dist = {start: 0}
    heap = [(0, start)]
    while heap:
        d, u = heapq.heappop(heap)
        if d != dist[u]:
            continue
        for v, w in adj[u]:
            if allowed is not None and v not in allowed and v != start:
                continue
            nd = d + w
            if nd < dist.get(v, FAR):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    return dist


def overlay_distance(city_obj: City, overlay_adj, s_orig, g_orig, cell_borders, intra_cache):
    if s_orig == g_orig:
        return 0
    best = FAR
    cs, cg = city_obj.cell[s_orig], city_obj.cell[g_orig]
    if cs == cg:
        intra = city_obj.intra_distance(city_obj.glob(s_orig), city_obj.glob(g_orig))
        if intra is not None:
            best = intra
    # Distances from each endpoint to the borders of its cell, walking inside the cell.
    def to_borders(v, c):
        key = (v, c)
        if key not in intra_cache:
            allowed = set(cell_borders[c]["members"])
            adj = cell_borders[c]["adj"]
            intra_cache[key] = _dijkstra_map(adj, v, allowed)
        return intra_cache[key]

    ds = to_borders(s_orig, cs)
    dg = to_borders(g_orig, cg)
    # Seed overlay search from start-cell borders.
    dist = {}
    heap = []
    for b in cell_borders[cs]["borders"]:
        if b in ds:
            dist[b] = ds[b]
            heapq.heappush(heap, (ds[b], b))
    if s_orig in overlay_adj and s_orig not in dist:
        dist[s_orig] = 0
        heapq.heappush(heap, (0, s_orig))
    while heap:
        d, u = heapq.heappop(heap)
        if d != dist.get(u, FAR):
            continue
        for v, w in overlay_adj[u]:
            nd = d + w
            if nd < dist.get(v, FAR):
                dist[v] = nd
                heapq.heappush(heap, (nd, v))
    for b in cell_borders[cg]["borders"]:
        if b in dist and b in dg:
            best = min(best, dist[b] + dg[b])
    if g_orig in dist:
        best = min(best, dist[g_orig])
    return None if best >= FAR else best


def check_overlay(city_obj: City, n=300, seed=20261228):
    overlay_adj = _overlay_graph(city_obj)
    members = defaultdict(list)
    for v, c in enumerate(city_obj.cell):
        members[c].append(v)
    border = set(city_obj.cells["border"])
    cell_borders = {}
    for c, vs in members.items():
        adj = {v: [] for v in vs}
        for v in vs:
            for w, wt, i in city_obj.adj[v]:
                if city_obj.cell[w] == c:
                    adj[v].append((w, wt))
        cell_borders[c] = {
            "members": vs,
            "borders": [v for v in vs if v in border],
            "adj": adj,
        }
    rng = random.Random(seed)
    intra_cache = {}
    failures = []
    pairs = []
    for _ in range(n):
        s, g = rng.sample(range(city_obj.n), 2)
        pairs.append((s, g))
    for s, g in pairs:
        full = city_obj.distance(city_obj.glob(s), city_obj.glob(g))
        over = overlay_distance(city_obj, overlay_adj, s, g, cell_borders, intra_cache)
        if full != over:
            failures.append(
                {
                    "s": city_obj.glob(s),
                    "g": city_obj.glob(g),
                    "full": full,
                    "overlay": over,
                }
            )
    return {"pairs": n, "failures": failures}


def run(state_path=None):
    city_obj = City()
    packed = city_obj.packed
    state = json.load(open(state_path)) if state_path else None
    report = {
        "stamp": stamp(),
        "lists": check_lists(packed, state),
        "links": check_links(city_obj),
        "shortcuts": check_shortcuts(city_obj),
        "overlay": check_overlay(city_obj),
    }
    report["ok"] = not any(
        report[k]["failures"] for k in ("lists", "links", "shortcuts", "overlay")
    )
    return report


if __name__ == "__main__":
    import sys
    from pathlib import Path

    out = Path(__file__).resolve().parent / "out" / "offline.json"
    state = sys.argv[1] if len(sys.argv) > 1 else None
    report = run(state)
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: (v if k == "ok" or k == "stamp" else {"failures": len(v["failures"]), **{x: v[x] for x in v if x != "failures"}}) for k, v in report.items()}, indent=2))
    raise SystemExit(0 if report["ok"] else 1)
