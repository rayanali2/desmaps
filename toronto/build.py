"""Build the Toronto Desmos graph state from the extracted tile.

    python3 -m toronto.build [--box -50,-390,1200,750] [--preset "CN TOWER:MARKET"]

Reads toronto/data/raw_tile.json (produced by toronto/extract.py, OSM data,
ODbL) and writes toronto/dist/graph-state.json plus an expression manifest.
Pure standard library.
"""

import math
import json
import re
import sys
from pathlib import Path

from runtime.compiler import Graph, cases, detours, num, update, vec
from reference.oracle import shortest

from . import draw as drawing
from . import kernel

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"

# cx, cy, half-width, half-height of the demo tile, metres (tile-local coords).
BOX = (-50.0, -390.0, 1200.0, 750.0)
PRESET = ("CN TOWER", "MARKET")

# Pins kept at the default zoom, in priority order; later ones show when
# zoomed in. Near-duplicates on this list are dropped by the spacing rule.
PIN_ORDER = [
    "CN TOWER", "UNION", "EATON", "MARKET", "NATHAN PHILLIPS", "ROGERS",
    "ARENA", "AGO", "AQUARIUM", "HHOF", "FLATIRON", "ST JAMES", "RTH",
    "BERCZY", "CITY HALL", "ROYAL YORK", "MERIDIAN", "OLD CITY HALL",
    "MTCC", "MASSEY", "U OF T", "RAIL MUSEUM",
]
PIN_TIER2 = {"BERCZY", "ROYAL YORK", "MERIDIAN", "OLD CITY HALL",
             "MTCC", "MASSEY", "ST JAMES"}
PIN_DROP = {"CITY HALL"}  # near-duplicate of Nathan Phillips + Old City Hall
PIN_GAP = 240  # metres between pin anchors at the default zoom

# Main street names for the map (OSM spellings inside the tile).
STREETS = [
    "Yonge Street", "Queen Street", "Dundas Street", "King Street",
    "College Street", "Bay Street", "University Avenue", "Spadina Avenue",
    "Front Street", "Jarvis Street", "Richmond Street", "Adelaide Street",
    "Simcoe Street", "Gerrard Street", "Sherbourne Street", "Wellington Street",
]


def in_box(p, box):
    cx, cy, hx, hy = box
    return abs(p[0] - cx) <= hx and abs(p[1] - cy) <= hy


def clip_line(line, box):
    """Sub-polylines of `line` inside the box, interpolated at the boundary."""
    cx, cy, hx, hy = box
    lo_x, hi_x, lo_y, hi_y = cx - hx, cx + hx, cy - hy, cy + hy
    out, cur = [], []
    import math

    for a, b in zip(line, line[1:]):
        r = [0.0, 1.0]
        dx, dy = b[0] - a[0], b[1] - a[1]
        if dx:
            for lim in (lo_x, hi_x):
                t = (lim - a[0]) / dx
                if 0 < t < 1:
                    r.append(t)
        if dy:
            for lim in (lo_y, hi_y):
                t = (lim - a[1]) / dy
                if 0 < t < 1:
                    r.append(t)
        r.sort()
        for t0, t1 in zip(r, r[1:]):
            p = (a[0] + dx * t0, a[1] + dy * t0)
            q = (a[0] + dx * t1, a[1] + dy * t1)
            mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
            if lo_x <= mx <= hi_x and lo_y <= my <= hi_y:
                if not cur or math.dist(cur[-1], p) > 1e-6:
                    cur.append(p)
                cur.append(q)
            elif cur:
                out.append(cur)
                cur = []
    if cur:
        out.append(cur)
    return [l for l in out if len(l) > 1]


def clip_ring(ring, box):
    """Sutherland–Hodgman: a closed ring clipped to the box rectangle.

    Returns a list with the single clipped ring (or empty). A ring that
    contains the whole box yields the box itself — the correct fill.
    """
    cx, cy, hx, hy = box
    poly = [tuple(p) for p in ring]
    if len(poly) > 1 and poly[0] == poly[-1]:
        poly = poly[:-1]
    for axis, lim, keep_below in ((0, cx - hx, False), (0, cx + hx, True),
                                  (1, cy - hy, False), (1, cy + hy, True)):
        def inside(p, axis=axis, lim=lim, kb=keep_below):
            return p[axis] <= lim if kb else p[axis] >= lim

        out = []
        for a, b in zip(poly, poly[1:] + poly[:1]):
            ai, bi = inside(a), inside(b)
            if ai:
                out.append(a)
            if ai != bi:
                d = b[axis] - a[axis]
                if d:
                    t = (lim - a[axis]) / d
                    out.append((a[0] + t * (b[0] - a[0]),
                                a[1] + t * (b[1] - a[1])))
        poly = out
        if not poly:
            return []
    return [[list(p) for p in poly]] if len(poly) >= 3 else []


def simplify_py(points, tol):
    """Douglas-Peucker, pure python."""
    points = [tuple(p) for p in points]
    if len(points) <= 2:
        return points
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    import math

    while stack:
        i, j = stack.pop()
        (ax, ay), (bx, by) = points[i], points[j]
        dx, dy = bx - ax, by - ay
        span = dx * dx + dy * dy
        worst, worst_i = 0.0, None
        for k in range(i + 1, j):
            px, py = points[k][0] - ax, points[k][1] - ay
            t = min(1.0, max(0.0, (px * dx + py * dy) / span)) if span else 0.0
            d = (px - t * dx) ** 2 + (py - t * dy) ** 2
            if d > worst:
                worst, worst_i = d, k
        if worst**0.5 > tol:
            keep.add(worst_i)
            stack += [(i, worst_i), (worst_i, j)]
    return [points[i] for i in sorted(keep)]


def ring_area(ring):
    a = 0.0
    for p, q in zip(ring, ring[1:]):
        a += p[0] * q[1] - q[0] * p[1]
    return abs(a) / 2


def crop(data, box):
    """Rectangle tile: paths inside the box, largest component, local coords."""
    cx, cy, hx, hy = box
    near = {n["id"] for n in data["nodes"]
            if abs(n["x"] - cx) <= hx and abs(n["y"] - cy) <= hy}
    keep_edges = [e for e in data["edges"] if e["u"] in near and e["v"] in near]
    adj = {i: set() for i in near}
    for e in keep_edges:
        adj[e["u"]].add(e["v"])
        adj[e["v"]].add(e["u"])
    best = set()
    left = set(near)
    while left:
        root = min(left)
        seen, stack = {root}, [root]
        while stack:
            for v in adj[stack.pop()]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        left -= seen
        best = max(best, seen, key=len)
    ids = {v: i for i, v in enumerate(sorted(best), 1)}
    pids = {}
    nodes = [dict(n, id=ids[n["id"]], x=round(n["x"] - cx, 1), y=round(n["y"] - cy, 1))
             for n in data["nodes"] if n["id"] in ids]
    edges = []
    for e in keep_edges:
        if e["u"] in ids and e["v"] in ids:
            if e["physical_id"] not in pids:
                pids[e["physical_id"]] = len(pids) + 1
            edges.append(dict(e, u=ids[e["u"]], v=ids[e["v"]],
                              physical_id=pids[e["physical_id"]],
                              id=len(edges) + 1,
                              geometry=[[round(x - cx, 1), round(y - cy, 1)]
                                        for x, y in e["geometry"]]))
    paths = [dict(p, id=pids[p["id"]]) for p in data["paths"] if p["id"] in pids]
    paths.sort(key=lambda p: p["id"])
    local = lambda p: (p[0] - cx, p[1] - cy)

    def shifted(lines):
        return [[[round(x, 1), round(y, 1)] for x, y in map(local, l)] for l in lines]

    geo = {}
    for e in edges:
        geo.setdefault(e["physical_id"], e["geometry"])
    frame = (0.0, 0.0, hx, hy)

    def clipper(lines):
        out = []
        for l in shifted(lines):
            out += clip_line(l, frame)
        return out

    def clipped_footprint(ring):
        """Footprint clipped to the tile frame; closed again for line drawing."""
        out = []
        for piece in clip_ring([list(local(p)) for p in ring],
                               (0.0, 0.0, hx, hy)):
            if len(piece) > 2:
                out.append(piece + [piece[0]])
        return out

    def clip_fp(lm):
        if not lm.get("footprint"):
            return []
        pieces = clipped_footprint(lm["footprint"])
        return pieces[0] if pieces else []

    pins = [dict(lm, x=lm["x"] - cx, y=lm["y"] - cy, footprint=clip_fp(lm))
            for lm in data["landmarks"] if in_box((lm["x"], lm["y"]),
                                                 (cx, cy, hx + 60, hy + 60))]
    buildings, parks = [], []
    for ring in data.get("buildings", []):
        for piece in clip_ring([list(p) for p in map(lambda q: (q[0], q[1]), ring)],
                               (cx, cy, hx, hy)):
            piece = simplify_py([list(p) for p in map(local, piece)], 3.0)
            if len(piece) >= 4 and ring_area(piece) > 350:
                buildings.append(piece)
    for ring in data.get("parks", []):
        for piece in clip_ring(ring, (cx, cy, hx, hy)):
            piece = simplify_py([list(p) for p in map(local, piece)], 3.0)
            if len(piece) >= 4 and ring_area(piece) > 1200:
                parks.append(piece)
    water = []
    for ring in data["water"]:
        for piece in clip_ring(ring, (cx, cy, hx, hy)):
            piece = simplify_py([list(p) for p in map(local, piece)], 3.0)
            if len(piece) >= 4:
                water.append(piece)
    # Fill budget: one polygon() expression per ring — keep the biggest.
    buildings.sort(key=ring_area, reverse=True)
    buildings = buildings[:360]
    parks.sort(key=ring_area, reverse=True)
    parks = parks[:90]
    return dict(
        data, nodes=nodes, edges=edges, paths=paths, landmarks=pins,
        water=water, parks=parks, buildings=buildings,
        rails=rail_chains(clipper(data.get("rails", []))),
        display=[(l, hw) for line, hw in data.get("display", [])
                 for l in clipper([line])],
        places=[dict(p, x=p["x"] - cx, y=p["y"] - cy)
                for p in data.get("places", []) if in_box((p["x"], p["y"]), box)],
        geo=geo, box=box,
    )


def rail_chains(rails, keep=1):
    """Merge rail fragments into chains; keep the longest `keep`.

    OSM draws every track bed, which reads as a grey bundle — one median
    chain reads as the single muted line the sheet needs.
    """
    segs = [[list(map(float, p)) for p in l] for l in rails]
    key = lambda p: (round(p[0]), round(p[1]))
    at = {}
    for s in segs:
        at.setdefault(key(s[0]), []).append(s)
        at.setdefault(key(s[-1]), []).append(s)
    used = set()
    chains = []
    for s in sorted(segs, key=lambda r: -sum(
            math.dist(a, b) for a, b in zip(r, r[1:]))):
        if id(s) in used:
            continue
        chain = list(s)
        used.add(id(s))
        for end in (-1, 0):  # grow the tail first, then the head
            while True:
                nxt = next((o for o in at.get(key(chain[end]), [])
                            if id(o) not in used), None)
                if nxt is None:
                    break
                used.add(id(nxt))
                piece = nxt if key(nxt[0]) == key(chain[end]) else nxt[::-1]
                if end == -1:
                    chain += piece[1:]
                else:
                    chain = piece[:-1] + chain
        chains.append(chain)
    return chains[:keep]


def snap(landmarks, nodes):
    """Pin nearest routable junction to each landmark (unique per node)."""
    for lm in landmarks:
        x, y = lm["x"], lm["y"]
        best = min(nodes, key=lambda n: (n["x"] - x) ** 2 + (n["y"] - y) ** 2)
        lm["node"] = best["id"]
        lm["nx"], lm["ny"] = best["x"], best["y"]
        lm["snap_m"] = round(((best["x"] - x) ** 2 + (best["y"] - y) ** 2) ** 0.5, 1)
    seen = {}
    for lm in list(landmarks):
        if lm["node"] in seen:
            other = seen[lm["node"]]
            other["name"] += " / " + lm["name"]
            other["snap_m"] = max(other["snap_m"], lm["snap_m"])
            landmarks.remove(lm)
        else:
            seen[lm["node"]] = lm


def pick_pins(landmarks, fw, fh):
    """Order by PIN_ORDER, keep the best-spaced ~12 at the default zoom.

    Then place each visible pin's name above or below the dot, whichever
    misses the already-placed names and the floating bars. A pin whose name
    cannot be placed cleanly is kept but demoted to zoomed-in detail.
    """
    rank = {s: i for i, s in enumerate(PIN_ORDER)}
    ordered = sorted(landmarks, key=lambda l: rank.get(l["short"], 99))
    kept = []
    for lm in ordered:
        if lm["short"] in PIN_DROP:
            continue
        if lm["short"] in PIN_TIER2:
            # Tier-2 pins only appear zoomed in; keep them unless they sit
            # right on top of a pin that is already shown.
            near = [k for k in kept
                    if math.dist((k["x"], k["y"]), (lm["x"], lm["y"])) < 140]
            if near:
                continue
            lm["tier"] = 2
        else:
            near = [k for k in kept if k["tier"] == 1
                    and abs(k["x"] - lm["x"]) < PIN_GAP
                    and abs(k["y"] - lm["y"]) < PIN_GAP]
            if near and sum(k["tier"] == 1 for k in kept) >= 12:
                continue
            lm["tier"] = 1
        kept.append(lm)
    th = fh - 100  # tile edge; solid bands fill th..fh and -fh..-th
    obstacles = [
        (-fw, fw, th - 5, fh + 10),                     # header band
        (-fw, fw, -fh - 10, -th + 5),                   # footer band
        (fw - 175, fw - 45, -390, -70),                 # zoom rail
        (-fw + 30, -fw + 360, -th + 10, -th + 70),      # scale bar
        (-fw + 30, -fw + 860, -th + 52, -th + 105),     # credit line
    ]
    placed = list(obstacles)
    for lm in [k for k in kept if k["tier"] == 1]:
        lm["label_dy"] = None
        for dy in ((-90, 80) if lm["y"] > th - 200 else (80, -90)):
            b = _label_box(lm["x"], lm["y"] + dy, lm["short"], 0.95)
            if not any(_overlap(b, o) for o in placed):
                lm["label_dy"] = dy
                placed.append(b)
                break
        if lm["label_dy"] is None:
            lm["tier"] = 2
            lm["label_dy"] = 80
    for lm in kept:
        if lm["tier"] == 2:
            lm["label_dy"] = 80
    return kept


def _label_box(x, y, text, size):
    w, h = 21 * size * len(text), 46 * size
    return (x - w / 2, x + w / 2, y - h / 2, y + h / 2)


def _overlap(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


def street_labels(paths, geo, landmarks):
    """Curated street names -> one label each on a clear stretch.

    Chains are tried longest-first; the first whose estimated text box
    misses every pin name and pin dot wins, so names land on open street.
    """
    pin_boxes = []
    for lm in landmarks:
        if lm.get("tier", 1) == 1:
            pin_boxes.append(_label_box(lm["x"], lm["y"] + 80, lm["short"], 0.95))
            pin_boxes.append((lm["x"] - 14, lm["x"] + 14,
                              lm["y"] - 14, lm["y"] + 14))
    base = {}
    for p in paths:
        if not p["name"] or p["id"] not in geo:
            continue
        name = re.sub(r"\s+(East|West|North|South)$", "", p["name"])
        base.setdefault(name, []).append(p)
    placed = list(pin_boxes)
    out = []
    for want in STREETS:
        cand = sorted(base.get(want) or base.get(want + " West") or [],
                      key=lambda p: -p["length"])
        name = re.sub(r" (Street|Avenue|Road|Boulevard)$", "", want)
        pick = None
        for best in cand:
            mid = drawing.midpoint(geo[best["id"]])
            b = _label_box(mid[0], mid[1] + 14, name, 0.85)
            if not any(_overlap(b, o) for o in placed):
                pick = (mid, best)
                placed.append(b)
                break
        if pick is None and cand:
            best = cand[0]
            pick = (drawing.midpoint(geo[best["id"]]), best)
        if pick:
            mid, best = pick
            out.append(dict(name=name, x=round(mid[0], 1), y=round(mid[1], 1),
                            tier=2, path=best["id"]))
    return out


def compile_tile(data, box, preset=PRESET):
    nodes, edges, paths = data["nodes"], data["edges"], data["paths"]
    cx, cy, hx, hy = box
    n, e, np_ = len(nodes), len(edges), len(paths)
    assert n <= 10000, "junction limit"
    assert e <= 10**5, "edge id packing limit"
    assert np_ <= 99999, "path packing limit"
    assert [v["id"] for v in nodes] == list(range(1, n + 1))
    assert sorted(p["id"] for p in paths) == list(range(1, np_ + 1))

    snap(data["landmarks"], nodes)
    data["landmarks"] = pick_pins(data["landmarks"], hx + 100, hy + 100)
    by_short = {lm["short"]: lm for lm in data["landmarks"]}
    if preset[0] not in by_short or preset[1] not in by_short:
        import math

        lms = data["landmarks"]
        start, goal = max(
            ((a["node"], b["node"]) for a in lms for b in lms if a is not b),
            key=lambda pair: math.dist(
                (nodes[pair[0] - 1]["x"], nodes[pair[0] - 1]["y"]),
                (nodes[pair[1] - 1]["x"], nodes[pair[1] - 1]["y"]),
            ),
        )
    else:
        start, goal = by_short[preset[0]]["node"], by_short[preset[1]]["node"]
    best, route = shortest(data, start, goal)
    flags = detours(edges)
    route_paths = [edges[i - 1]["physical_id"] for i in route]
    detourable = [p for p in route_paths if flags[p - 1]]
    preset_block = detourable[len(detourable) // 2] if detourable else route_paths[len(route_paths) // 2]

    g = Graph()
    ex = g.expr
    layout = drawing.sheet(hx, hy)
    hw = layout["half_w"]
    g.viewport = (-hw, hw, -hw / drawing.ASPECT, hw / drawing.ASPECT)

    g.note("title", "DesMaps   /   Toronto  •  Downtown walks")
    g.note("help", "1   Click a pin for A, then a pin for B.\n"
                   "2   Press Run.\n"
                   "3   Press Block path, then Reroute.\n"
                   "Pan and zoom the map freely; − / ＋ change detail.")
    g.note("legend", "The same controls as actions: run or pause, step, reset.")
    ex("play", "G", "#1559F7")
    ex("single", "S", "#446079")
    ex("clear", r"Z,a\to 0", "#446079")
    g.note("creditnote", "© OpenStreetMap contributors\nhttps://www.openstreetmap.org/copyright\n"
                         "Demonstration — not walking guidance.")
    g.folder("guide", "Places   /   pin names and node numbers")
    for lm in data["landmarks"]:
        g.note("place" + str(lm["node"]),
               f"{lm['short']}   ·   {lm['name']}   (node {lm['node']}, pin {lm['snap_m']} m away)")

    g.folder("actions", "Actions   /   run · step · reset")
    ex("manual", "S=" + cases(r"r=1:r\to 0", "A"))
    ex(
        "run",
        "G="
        + cases(
            "r=1:r\\to 0",
            "p=1:r\\to 1",
            "p=2:r\\to 1",
            r"(R,r\to " + cases("v=0:0", "s=g:0", "1") + ")",
        ),
    )
    ex("step", "A=" + cases("p=0:R", r"k>2n+3:(h\to 5,r\to 0)", "p=1:T", "p=2:L"))
    seg_lists, seg_chunks = _segments(data)
    layout["seg_chunks"] = len(seg_chunks)
    layout["paths"] = len(data["paths"])
    layout["preset_block"] = preset_block
    ex(
        "reset",
        "Z=" + update(h=0, r=0, k=0, Q="[0]", P="[0]", V="[0]", C="0I",
                      D="fI_{o}", j=1)
        + ","
        + ",".join(f"S_{{{i + 1}}}\\to 0I_{{s{i + 1}}}" for i in range(len(seg_chunks))),
    )

    g.folder("inputs", "Inputs   /   s origin · g goal · b closure · z zoom")
    for key, val, lo, hi in [
        ("s", start, 1, n),
        ("g", goal, 1, n),
        ("b", 0, 0, np_),
        ("z", 1, "0.32", 8),
    ]:
        ex(
            key,
            key + "=" + str(val),
            slider=dict(hardMin=True, hardMax=True, min=str(lo), max=str(hi),
                        step="1" if key != "z" else "0.04"),
        )

    g.folder("machine", "Memory   /   distance · flags · route")
    for key, val in dict(h=0, r=0, k=0, j=1, a=0, s_0=start, g_0=goal, b_0=0,
                         D="fI^0", C="0I", Q="[0]", P="[0]", V="[0]",
                         o_p=0, o_l=0).items():
        ex(key, re.sub("_(.)", r"_{\1}", key) + "=" + str(val))
    for i in range(len(seg_chunks)):
        ex(f"S{i + 1}", f"S_{{{i + 1}}}=0I_{{s{i + 1}}}")
        ex(f"O{i + 1}", f"O_{{{i + 1}}}=0I_{{s{i + 1}}}")

    g.folder("search", "Search   /   whole frontier, eight hops per tick")
    ex("ones", "I_{o}=0I+1")
    ex(
        "valid",
        "v="
        + cases(
            "s<1:0", "s>n:0", "g<1:0", "g>n:0", "b<0:0", f"b>{np_}:0",
            r"s=\operatorname{floor}(s):"
            + cases(
                r"g=\operatorname{floor}(g):"
                + cases(r"b=\operatorname{floor}(b):1", "0"),
                "0",
            ),
            "0",
        ),
    )
    ex("dirty", r"d=(s-s_{0})^2+(g-g_{0})^2+(b-b_{0})^2")
    ex("p", "p=" + cases("v=0:5", "d>0:0", "h"))
    for i, ch in enumerate(seg_chunks):
        ex(f"Is{i + 1}", f"I_{{s{i + 1}}}=[1...{ch}]")

    path_arrays = _path_arrays(g, data)
    kernel.emit(g, data, seg_chunks, path_arrays)

    g.folder("trace", "Trace   /   follow the distance field back")
    ex("distance", "l=" + cases("p=3:D[g]", "-1"))
    ex("minutes", r"l_{m}=\operatorname{round}(l/78,1)")
    ex("rounded", r"l_{d}=\operatorname{round}(l)")
    ex("expanded", r"c=\operatorname{total}(C)")

    g.folder("closure_choice", "Closure   /   which path Block closes · open route to compare")
    ex("onroute", "c_{p}=P[P>0]")
    ex("closable", "c_{q}=c_{p}[V[P>0]=1]")

    def middle(name):
        length = r"\operatorname{length}(" + name + ")"
        return length + ">0:" + name + r"[\operatorname{ceil}(" + length + "/2)]"

    on_preset = rf"\operatorname{{total}}(\left\{{P={preset_block}:1,0\right\}})>0:{preset_block}"
    ex(
        "target",
        "q="
        + cases(
            "p=3:" + cases(on_preset, middle("c_{q}"), middle("c_{p}"), str(preset_block)),
            str(preset_block),
        ),
    )
    ex(
        "nextstep",
        "n_{x}="
        + cases("p=3:" + cases("b>0:0", "s=g:0", "1"), "p=4:" + cases("b>0:1", "0"), "0"),
    )
    save_old = ",".join(
        f"O_{{{i + 1}}}\\to "
        + cases(f"p=3:" + cases(f"b=0:S_{{{i + 1}}}", f"O_{{{i + 1}}}"), f"O_{{{i + 1}}}")
        for i in range(len(seg_chunks))
    )
    ex(
        "toggleclosure",
        r"M=\left\{n_{x}+b>0:(Z,"
        + update(
            b=cases("b=0:q", "0"),
            **{
                "o_{p}": cases("p=3:" + cases("b=0:1000s+g", "o_{p}"), "o_{p}"),
                "o_{l}": cases("p=3:" + cases("b=0:l", "o_{l}"), "o_{l}"),
            },
        )
        + ","
        + save_old
        + r")\right\}",
    )
    ex("compare", "o=" + cases("b>0:" + cases("o_{p}=1000s+g:1", "0"), "0"))
    ex("extra", r"o_{d}=\operatorname{round}(l)-\operatorname{round}(o_{l})")

    g.folder("network", "Network   /   coordinates · segments · path spans")
    for key, field in [("X_{m}", "x"), ("Y_{m}", "y")]:
        ex("pos" + key[0], key + "=" + vec(i[field] for i in nodes))
    for i in range(len(seg_chunks)):
        for key, col in [("X_{a", 0), ("Y_{a", 1), ("X_{b", 2), ("Y_{b", 3), ("B_{s", 4)]:
            ex(f"seg{key[0]}{key[3]}{i + 1}",
               key + str(i + 1) + "}=" + vec(row[col] for row in seg_lists[i]))
    data["street_labels"] = street_labels(paths, data["geo"], data["landmarks"])
    drawing.draw(g, data, layout)
    state = g.state()
    state["graph"]["userLockedViewport"] = False
    state["graph"]["squareAxes"] = True
    return state, layout


def _segments(data):
    """Per-segment overlay lists from clipped geometry, chunked under 10k."""
    rows = []
    for p in sorted(data["paths"], key=lambda p: p["id"]):
        for piece in p["pieces"]:
            for a, b in zip(piece, piece[1:]):
                rows.append((a[0], a[1], b[0], b[1], p["id"]))
    chunks = [rows[i : i + 10000] for i in range(0, len(rows), 10000)] or [[]]
    return chunks, [len(c) for c in chunks]


def _path_arrays(g, data):
    """A_p/C_p (segment span per path) and X_c/Y_c (midpoint), chunked."""
    ex = g.expr
    paths = sorted(data["paths"], key=lambda p: p["id"])
    starts, counts, mx, my = {}, {}, {}, {}
    pos = 0
    for p in paths:
        n = sum(len(piece) - 1 for piece in p["pieces"])
        starts[p["id"]] = pos + 1
        counts[p["id"]] = n
        pos += n
        line = max(p["pieces"], key=len)
        m = drawing.midpoint(line)
        mx[p["id"]], my[p["id"]] = m
    for i, ch in enumerate(drawing.chunks(paths, 10000)):
        k = i + 1
        ex(f"Ap{k}", f"A_{{p{k}}}=" + vec(starts[p["id"]] for p in ch))
        ex(f"Cp{k}", f"C_{{p{k}}}=" + vec(counts[p["id"]] for p in ch))
        ex(f"Xc{k}", f"X_{{c{k}}}=" + vec(mx[p["id"]] for p in ch))
        ex(f"Yc{k}", f"Y_{{c{k}}}=" + vec(my[p["id"]] for p in ch))
    a = drawing.chunked_lookup("A_{p", len(paths), "p_{r}")
    c = drawing.chunked_lookup("C_{p", len(paths), "p_{r}")
    return a, c


def manifest(graph):
    lines = [
        "DesMaps • Downtown Toronto (demonstration)",
        "All expressions in calculator order. Use JSON for styles and click actions.",
        "Ticker: " + json.dumps(graph["expressions"]["ticker"]),
    ]
    for row in graph["expressions"]["list"]:
        if row["type"] == "folder":
            lines.append("\n## " + row["title"])
        elif row["type"] == "text":
            lines.append("# " + row["text"])
        else:
            lines.append(f"[{row['id']}] {row['latex']}")
            if "clickableInfo" in row:
                lines.append("  click: " + row["clickableInfo"]["latex"])
            if "label" in row:
                lines.append("  label: " + row["label"])
    return "\n".join(lines) + "\n"


def main():
    box = BOX
    preset = PRESET
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--box":
            box = tuple(float(x) for x in args[i + 1].split(","))
        if a == "--preset" and ":" in args[i + 1]:
            preset = tuple(args[i + 1].split(":"))
    raw = json.loads((ROOT / "data" / "raw_tile.json").read_text())
    data = crop(raw, box)
    # Clipped display geometry per path.
    frame = (0.0, 0.0, box[2], box[3])
    for p in data["paths"]:
        line = data["geo"][p["id"]]
        p["pieces"] = clip_line(line, frame) or [line[:2]]
    state, layout = compile_tile(data, box, preset)
    DIST.mkdir(exist_ok=True)
    (DIST / "graph-state.json").write_text(
        json.dumps(state, separators=(",", ":"), ensure_ascii=False) + "\n")
    (DIST / "expressions.txt").write_text(manifest(state))
    tile = dict(box=box, nodes=len(data["nodes"]), directed_edges=len(data["edges"]),
                paths=len(data["paths"]), pins=len(data["landmarks"]),
                seg_chunks=layout["seg_chunks"], preset=preset,
                preset_block=layout["preset_block"],
                state_bytes=(DIST / "graph-state.json").stat().st_size,
                expressions=len(state["expressions"]["list"]))
    (DIST / "tile.json").write_text(json.dumps(data))
    (DIST / "tile-info.json").write_text(json.dumps(tile, indent=1) + "\n")
    print(json.dumps(tile))


if __name__ == "__main__":
    main()
