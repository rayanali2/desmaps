"""Trip catalog covering the cases the city search has to survive."""

from __future__ import annotations

import random
from collections import defaultdict

from city.tests.solver import City

SEED = 20261228


def _members(city: City):
    members = defaultdict(list)
    for v, c in enumerate(city.cell):
        members[c].append(v)
    return members


def _neighbours(city: City):
    nb = defaultdict(set)
    for a, b, *_ in city.net["links"]:
        if city.cell[a] != city.cell[b]:
            nb[city.cell[a]].add(city.cell[b])
            nb[city.cell[b]].add(city.cell[a])
    return nb


def _trip(kind, s, g, b=0, **extra):
    row = {"kind": kind, "s": s, "g": g, "b": b}
    row.update(extra)
    return row


def _closable_on_path(city: City, s, g):
    links = city.path_links(s, g)
    if not links:
        return []
    bridges = set(city.cells["bridges"])
    out = []
    for i in links:
        a, b, *_ = city.net["links"][i]
        if city.cell[a] != city.cell[b]:
            continue
        if i in bridges:
            continue
        try:
            code = city.code_for_link(i)
        except KeyError:
            continue
        out.append((i, code, city.cell[a]))
    return out


def build(city: City | None = None):
    city = city or City()
    rng = random.Random(SEED)
    members = _members(city)
    neigh = _neighbours(city)
    border_orig = set(city.cells["border"])
    trips = []

    # 15 short trips in the same or a neighbouring cell.
    short = []
    cells = list(members)
    guard = 0
    while len(short) < 15 and guard < 5000:
        guard += 1
        c = rng.choice(cells)
        pool = list(members[c])
        if rng.random() < 0.5 and neigh[c]:
            pool += members[rng.choice(list(neigh[c]))]
        a, b = rng.sample(pool, 2)
        s, g = city.glob(a), city.glob(b)
        d = city.distance(s, g)
        if d is None or d > 25000:
            continue
        short.append(_trip("short", s, g, expect=d))
    trips.extend(short)

    # 15 cross-city trips: different cells, not neighbours, long walks.
    cross = []
    guard = 0
    while len(cross) < 15 and guard < 8000:
        guard += 1
        c1, c2 = rng.sample(cells, 2)
        if c2 in neigh[c1] or c1 in neigh[c2]:
            continue
        a, b = rng.choice(members[c1]), rng.choice(members[c2])
        s, g = city.glob(a), city.glob(b)
        d = city.distance(s, g)
        if d is None or d < 80000:
            continue
        cross.append(_trip("cross", s, g, expect=d))
    trips.extend(cross)

    # Border junctions: start on a border, end on a border, both, and a crossing pair.
    border_list = [v for v in range(city.n) if v in border_orig]
    b0 = rng.choice(border_list)
    interior = rng.choice([v for v in members[city.cell[b0]] if v not in border_orig])
    trips.append(_trip("border_start", city.glob(b0), city.glob(interior), expect=city.distance(city.glob(b0), city.glob(interior))))
    b1 = rng.choice(border_list)
    interior = rng.choice([v for v in members[city.cell[b1]] if v not in border_orig])
    trips.append(_trip("border_end", city.glob(interior), city.glob(b1), expect=city.distance(city.glob(interior), city.glob(b1))))
    b2, b3 = rng.sample(border_list, 2)
    trips.append(_trip("border_both", city.glob(b2), city.glob(b3), expect=city.distance(city.glob(b2), city.glob(b3))))
    crossing = [(a, b) for a, b, *_ in city.net["links"] if city.cell[a] != city.cell[b]]
    ca, cb = rng.choice(crossing)
    trips.append(_trip("border_crossing", city.glob(ca), city.glob(cb), expect=city.distance(city.glob(ca), city.glob(cb))))

    # Same cell, but the best walk leaves the cell and returns.
    leave = []
    for c in cells:
        vs = members[c]
        for _ in range(20):
            a, b = rng.sample(vs, 2)
            s, g = city.glob(a), city.glob(b)
            full = city.distance(s, g)
            intra = city.intra_distance(s, g)
            if full is not None and intra is not None and full < intra:
                leave.append(_trip("leave_return", s, g, expect=full, intra=intra, cell=c + 1))
                break
        if len(leave) >= 3:
            break
    trips.extend(leave)

    # Same junction.
    s = city.glob(rng.randrange(city.n))
    trips.append(_trip("same", s, s, expect=0))

    # Dead-end streets: walk onto a degree-1 junction.
    dead = [v for v in range(city.n) if city.degree[v] == 1]
    for v in rng.sample(dead, 3):
        nbr = city.adj[v][0][0]
        s, g = city.glob(nbr), city.glob(v)
        trips.append(_trip("dead_end", s, g, expect=city.distance(s, g)))

    # Closed paths. First a long route that visits several cells.
    base = max(cross, key=lambda t: t["expect"])
    s, g = base["s"], base["g"]
    nodes = city.path_nodes(s, g)
    links = city.path_links(s, g)
    closable = _closable_on_path(city, s, g)
    start_cell, end_cell = city.cell[city.orig(s)], city.cell[city.orig(g)]
    cells_on = []
    for v in nodes:
        c = city.cell[v]
        if not cells_on or cells_on[-1] != c:
            cells_on.append(c)
    via_cells = [c for c in cells_on if c not in (start_cell, end_cell)]

    def pick_closed(pred, kind):
        for i, code, c in closable:
            if pred(c, i):
                banned = city.distance(s, g, banned=i)
                trips.append(_trip(kind, s, g, b=code, expect=banned, closed_link=i, open_expect=base["expect"]))
                return True
        return False

    pick_closed(lambda c, i: c == start_cell, "close_start_cell")
    pick_closed(lambda c, i: c == end_cell, "close_end_cell")
    pick_closed(lambda c, i: c in via_cells, "close_via_cell")

    # A cell the route barely touches: fewest junctions of a via cell.
    counts = defaultdict(int)
    for v in nodes:
        counts[city.cell[v]] += 1
    barely = None
    for c in via_cells:
        if barely is None or counts[c] < counts[barely]:
            barely = c
    if barely is not None:
        pick_closed(lambda c, i: c == barely, "close_barely_touched")

    # Close a link, then a trip that no longer needs it.
    if closable:
        i, code, _ = closable[len(closable) // 2]
        other = None
        for t in short + cross:
            links2 = city.path_links(t["s"], t["g"]) or []
            if i not in links2 and (t["s"], t["g"]) != (s, g):
                other = t
                break
        if other:
            trips.append(_trip("close_then_unrelated", other["s"], other["g"], b=code, expect=city.distance(other["s"], other["g"], banned=i), closed_link=i))
        # Reopening is a two-step scenario recorded separately.
        trips.append(_trip("reopen_closed", s, g, b=code, expect=city.distance(s, g, banned=i), closed_link=i, then_b=0, then_expect=base["expect"]))

    # Close a dead-end link so the dead end cannot be reached.
    v = dead[0]
    link = city.adj[v][0][2]
    nbr = city.adj[v][0][0]
    code = city.code_for_link(link)
    trips.append(_trip("close_dead_end", city.glob(nbr), city.glob(v), b=code, expect=None, closed_link=link))

    scenarios = [
        {
            "kind": "change_mid_run",
            "first": {"s": cross[0]["s"], "g": cross[0]["g"], "b": 0},
            "second": {"s": short[0]["s"], "g": short[0]["g"], "b": 0, "expect": short[0]["expect"]},
        },
        {
            "kind": "two_in_a_row",
            "first": {"s": short[1]["s"], "g": short[1]["g"], "b": 0, "expect": short[1]["expect"]},
            "second": {"s": short[2]["s"], "g": short[2]["g"], "b": 0, "expect": short[2]["expect"]},
        },
        {
            "kind": "reopen",
            "first": next(t for t in trips if t["kind"] == "reopen_closed"),
        },
    ]
    return {"trips": trips, "scenarios": scenarios, "seed": SEED}


if __name__ == "__main__":
    import json
    from pathlib import Path

    cat = build()
    path = Path(__file__).resolve().parent / "out" / "catalog.json"
    path.write_text(json.dumps(cat, indent=2))
    kinds = {}
    for t in cat["trips"]:
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    print("trips", len(cat["trips"]), kinds)
    print("leave", [t for t in cat["trips"] if t["kind"] == "leave_return"])
    print("closed", [t for t in cat["trips"] if t["kind"].startswith("close") or t["kind"].startswith("reopen")])
