"""Split the network into cells and build the exact cross-border network.

    ../osm/venv/bin/python -m city.partition [cells]

A junction is on a border when one of its links leaves the cell. Between the
borders of one cell a shortcut stores the shortest distance inside that cell;
shortcuts that only repeat two others are dropped. A shortest walk across the
city is then a chain of shortcuts and crossing links, so searching the border
network gives the exact distance. All lengths are whole decimetres.

Writes city/data/cells.json.gz.
"""

import gzip
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pymetis
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

DATA = Path(__file__).resolve().parent / "data"


def bridges(n, links):
    """Links whose closure would cut the network in two."""
    adj = [[] for _ in range(n)]
    for i, (a, b, *_) in enumerate(links):
        adj[a].append((b, i))
        adj[b].append((a, i))
    order, low, out, clock = [0] * n, [0] * n, set(), 0
    for root in range(n):
        if order[root]:
            continue
        clock += 1
        order[root] = low[root] = clock
        stack = [(root, -1, iter(adj[root]))]
        while stack:
            v, via, it = stack[-1]
            for w, i in it:
                if i == via:
                    continue
                if order[w]:
                    low[v] = min(low[v], order[w])
                else:
                    clock += 1
                    order[w] = low[w] = clock
                    stack.append((w, i, iter(adj[w])))
                    break
            else:
                stack.pop()
                if stack:
                    u = stack[-1][0]
                    low[u] = min(low[u], low[v])
                    if low[v] > order[u]:
                        out.add(via)
    return out


def split(count, data, seed=1):
    nodes, links = data["nodes"], data["links"]
    n = len(nodes)
    adj = [[] for _ in range(n)]
    for a, b, *_ in links:
        adj[a].append(b)
        adj[b].append(a)
    start = np.cumsum([0] + [len(r) for r in adj])
    _, part = pymetis.part_graph(
        count, xadj=start, adjncy=np.concatenate(adj),
        options=pymetis.Options(contig=1, seed=seed, ufactor=120, ncuts=4, niter=20),
    )
    return part


def overlay(data, part):
    links = data["links"]
    n = len(data["nodes"])
    weight = [max(1, round(10 * sum(map(math.dist, l[2], l[2][1:])))) for l in links]
    members = defaultdict(list)
    for v, c in enumerate(part):
        members[c].append(v)
    cut = [i for i, l in enumerate(links) if part[l[0]] != part[l[1]]]
    border = sorted({v for i in cut for v in links[i][:2]})
    inside = defaultdict(list)
    for i, l in enumerate(links):
        if part[l[0]] == part[l[1]]:
            inside[part[l[0]]].append(i)
    at = [0] * n
    short = []
    for c, vs in members.items():
        for k, v in enumerate(vs):
            at[v] = k
        rows = inside[c]
        m = coo_matrix(([weight[i] for i in rows],
                        ([at[links[i][0]] for i in rows], [at[links[i][1]] for i in rows])),
                       shape=(len(vs), len(vs))).tocsr()
        b = [v for v in vs if v in set_border] if (set_border := set(border)) else []
        full = dijkstra(m, directed=False, indices=[at[v] for v in b])
        d = full[:, [at[v] for v in b]]
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                if not math.isfinite(d[i, j]):
                    continue
                via = d[i] + d[:, j]
                via[[i, j]] = math.inf
                if via.min() > d[i, j]:
                    short.append((b[i], b[j], int(d[i, j])))
    return weight, members, cut, border, short


def main():
    with gzip.open(DATA / "network.json.gz", "rt") as f:
        data = json.load(f)
    counts = [int(a) for a in sys.argv[1:]] or [64]
    for count in counts:
        part = split(count, data)
        weight, members, cut, border, short = overlay(data, part)
        deg = Counter()
        for a, b, _ in short:
            deg[a] += 1
            deg[b] += 1
        cuts = Counter(v for i in cut for v in data["links"][i][:2])
        sizes = [len(m) for m in members.values()]
        ds = [deg[v] for v in border]
        print(count, "cells", len(members), "size", min(sizes), max(sizes), "cut", len(cut),
              "border", len(border), "shortcuts", len(short),
              "deg max/mean/95%", max(ds), round(np.mean(ds), 1), np.percentile(ds, 95),
              "cut deg max", max(cuts.values()))
    closed = bridges(len(data["nodes"]), data["links"])
    with gzip.open(DATA / "cells.json.gz", "wt") as f:
        json.dump(dict(part=[int(p) for p in part], weight=weight, border=border, cut=cut,
                       short=short, bridges=sorted(closed)), f, separators=(",", ":"))
    print("bridges", len(closed), (DATA / "cells.json.gz").stat().st_size)


if __name__ == "__main__":
    main()
