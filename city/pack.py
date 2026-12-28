"""Turn the extracted city into numbered cells and packed whole numbers.

Every list a calculator graph holds is limited to 10,000 numbers, so cells are
kept whole inside chunks below that size and small tables say where each starts.

node      x * 10^5 + y                          metres from the city's south-west corner
link      a + 10^3 (b + 10^3 (first point + 10^4 (segments + 10^2 open)))
          a and b are junctions of the cell, in the order the shape is stored;
          open is 1 when closing the link still leaves a way around
shape     x * 10^4 + y from the cell's corner, or 0 between separate lines
arc       border index + 10^4 length            shortcuts, both ways

Lengths are not stored. A segment is its length in decimetres, rounded, and a
link is the sum of its segments, so the calculator and this file always agree.
"""

import gzip
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
LIMIT = 9990
SHAPE_TOLERANCE = 4.0  # metres


def simplify(points, tol):
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = points[i], points[j]
        dx, dy = bx - ax, by - ay
        span, worst, at = dx * dx + dy * dy, tol * tol, None
        for k in range(i + 1, j):
            px, py = points[k][0] - ax, points[k][1] - ay
            t = min(1.0, max(0.0, (px * dx + py * dy) / span)) if span else 0.0
            d = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if d > worst:
                worst, at = d, k
        if at is not None:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [points[i] for i in sorted(keep)]


def trails(rows):
    """Join links that share a junction into long strokes, straight on first.

    rows: {link: (a, b, points)}. Yields lists of (link, forward).
    """
    at = defaultdict(set)
    for i, (a, b, _) in rows.items():
        at[a].add(i)
        at[b].add(i)
    left = set(rows)

    def heading(i, start):
        a, _, p = rows[i]
        p = p if a == start else p[::-1]
        return math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])

    def grow(v, back):
        out = []
        while at[v]:
            i = min(at[v], key=lambda i: (abs(math.remainder(heading(i, v) - back, math.tau)), i))
            a, b, p = rows[i]
            at[a].discard(i)
            at[b].discard(i)
            left.discard(i)
            forward = a == v
            out.append((i, forward))
            q = p if forward else p[::-1]
            back = math.atan2(q[-1][1] - q[-2][1], q[-1][0] - q[-2][0])
            v = b if forward else a
        return out

    for v in sorted(at, key=lambda v: (len(at[v]) % 2 == 0, v)):
        while at[v]:
            yield grow(v, 0.0)


def corner(net):
    return tuple(math.floor(min(p[k] for p in net["city"])) - 100 for k in (0, 1))


def shapes(net):
    """Every link as whole-metre points, and its length in whole decimetres."""
    x0, y0 = corner(net)
    lines, lengths = [], []
    for l in net["links"]:
        line = [(round(x - x0), round(y - y0)) for x, y in simplify(l[2], SHAPE_TOLERANCE)]
        # Junctions keep the same rounded place in every link.
        for end, v in ((0, l[0]), (-1, l[1])):
            p = net["nodes"][v]
            line[end] = (round(p[0] - x0), round(p[1] - y0))
        line = [line[0]] + [q for p, q in zip(line, line[1:]) if p != q]
        line = line if len(line) > 1 else line * 2
        lines.append(line)
        lengths.append(max(1, sum(map(segment, line, line[1:]))))
    return lines, lengths


def segment(p, q):
    return math.floor(10 * math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2) + 0.5)


def load():
    with gzip.open(DATA / "network.json.gz", "rt") as f:
        net = json.load(f)
    with gzip.open(DATA / "cells.json.gz", "rt") as f:
        cells = json.load(f)
    return net, cells


def code4(p, lo):
    return (p[0] - lo[0]) * 10**4 + p[1] - lo[1]


def group(c):
    return 0 if c == 1 else 1 if c < 4 else 2


def compile_city(net, cells):
    raw, links, part = net["nodes"], net["links"], cells["part"]
    x0, y0 = corner(net)
    P = lambda p: (round(p[0] - x0), round(p[1] - y0))
    code = lambda p: p[0] * 10**5 + p[1]

    count = max(part) + 1
    middle = [[0, 0, 0] for _ in range(count)]
    for v, c in enumerate(part):
        for i, q in enumerate((raw[v][0], raw[v][1], 1)):
            middle[c][i] += q
    # Neighbouring cells get neighbouring numbers: west to east in rows.
    order = sorted(range(count), key=lambda c: (-round(middle[c][1] / middle[c][2] / 5000), middle[c][0] / middle[c][2]))
    rank = {c: i for i, c in enumerate(order)}
    members = [[] for _ in range(count)]
    for v, c in enumerate(part):
        members[rank[c]].append(v)
    # Border junctions first, so opening a cell needs no lookup.
    edge = set(cells["border"])
    for vs in members:
        vs.sort(key=lambda v: v not in edge)
    local, new, first = {}, {}, []
    total = 0
    for c, vs in enumerate(members):
        first.append(total)
        for k, v in enumerate(vs, 1):
            local[v], new[v] = k, total + k
        total += len(vs)
    cell = [rank[part[v]] for v in range(len(raw))]
    bridge = set(cells["bridges"])
    shape, weight = shapes(net)

    inside = [dict() for _ in range(count)]
    crossing = []
    for i, (a, b, *_) in enumerate(links):
        if cell[a] == cell[b]:
            inside[cell[a]][i] = (a, b, shape[i])
        else:
            crossing.append(i)

    streams, marks, rows_, corners, boxes = [], [], [], [], []
    for c, vs in enumerate(members):
        pts = [p for r in inside[c].values() for p in r[2]]
        lo = [min(p[k] for p in pts) - 1 for k in (0, 1)]
        hi = [max(p[k] for p in pts) for k in (0, 1)]
        assert max(hi[0] - lo[0], hi[1] - lo[1]) < 10**4
        corners.append(lo)
        boxes.append((*lo, *hi))
        stream, mark, out = [], [], []
        for g in range(3):
            mark.append(len(stream) + 1)
            rows = {i: r for i, r in inside[c].items() if group(links[i][3]) == g}
            for trail in trails(rows):
                for n, (i, forward) in enumerate(trail):
                    a, b, p = rows[i]
                    if not forward:
                        a, b, p = b, a, p[::-1]
                    if not n:
                        stream += [0, code4(p[0], lo)]
                    first_point, seg = len(stream), len(p) - 1
                    stream += [code4(q, lo) for q in p[1:]]
                    assert seg < 100 and first_point < 10**4
                    out.append(local[a] + 10**3 * (local[b] + 10**3 * (
                        first_point + 10**4 * (seg + 100 * (i not in bridge)))))
        assert len(vs) < 1000 and 2 * len(out) < LIMIT
        streams.append(stream)
        marks.append(mark + [len(stream) + 1])
        rows_.append(out)
    nodes = [[code(P(raw[v])) for v in vs] for vs in members]

    slots = 0
    for rows in rows_:
        seen = Counter(v for r in rows for v in (r % 1000, r // 1000 % 1000))
        slots = max(slots, *seen.values())

    # Border network, numbered in cell order.
    border = sorted(cells["border"], key=lambda v: new[v])
    rank_b = {v: i for i, v in enumerate(border, 1)}
    arcs = [[] for _ in border]
    for a, b, d in cells["short"]:
        arcs[rank_b[a] - 1].append(rank_b[b] + 10**4 * d)
        arcs[rank_b[b] - 1].append(rank_b[a] + 10**4 * d)
    cross_stream, cross = [], [[] for _ in border]
    for i in crossing:
        a, b, *_ = links[i]
        pos = len(cross_stream) + 1
        cross_stream += [*map(code, shape[i]), 0]
        seg = len(shape[i]) - 1
        cross[rank_b[a] - 1].append((rank_b[b], weight[i], pos, seg, 1))
        cross[rank_b[b] - 1].append((rank_b[a], weight[i], pos, seg, 0))
    return dict(
        origin=(x0, y0), nodes=nodes, links=rows_, streams=streams, marks=marks, first=first,
        slots=slots, corners=corners, boxes=boxes, shape=shape,
        border=[(cell[v] + 1, local[v]) for v in border], arcs=arcs, cross=cross,
        cross_stream=cross_stream, new=new, cell=cell, local=local, P=P,
        total=total, weight=weight,
    )


def chunk(rows):
    """Pack whole rows into lists below the limit. Returns lists and (list, start, end) per row."""
    out, where = [[]], []
    for row in rows:
        if len(out[-1]) + len(row) > LIMIT:
            out.append([])
        where.append((len(out), len(out[-1]) + 1, len(out[-1]) + len(row)))
        out[-1] += row
    return out, where


if __name__ == "__main__":
    city = compile_city(*load())
    for key in ("nodes", "links", "streams", "arcs"):
        lists, _ = chunk(city[key])
        print(key, "rows", len(city[key]), "longest", max(map(len, city[key])), "lists", len(lists),
              "numbers", sum(map(len, lists)), "bytes", sum(len(str(v)) + 1 for l in lists for v in l))
    print("cross", len(city["cross_stream"]), "total", city["total"])
