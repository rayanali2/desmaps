"""How far apart are walking distances from two OSM policies and the City of Toronto network?

python compare_sources.py PEDNET.csv FOOT.npz COMBINED.npz
Neither source is ground truth. This measures disagreement, not accuracy.
"""

import csv
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

LAT, LON, R = 43.6532, -79.3832, 6371008.8
KX, KY = math.radians(1) * R * math.cos(math.radians(LAT)), math.radians(1) * R


def graph(points, a, b, w):
    order = np.lexsort((w, b, a))  # keep the shortest of parallel links
    a, b, w = a[order], b[order], w[order]
    first = np.r_[True, (a[1:] != a[:-1]) | (b[1:] != b[:-1])]
    a, b, w = a[first], b[first], w[first]
    n = len(points)
    m = coo_matrix((w, (a, b)), (n, n)).tocsr()
    _, label = connected_components(m, directed=False)
    main = np.flatnonzero(label == np.bincount(label).argmax())
    return m, main, cKDTree(points[main]), points


def osm(path):
    d = np.load(path)
    a, b = d["links"][:, 0].astype(int), d["links"][:, 1].astype(int)
    used, inv = np.unique(np.r_[a, b], return_inverse=True)
    a, b = inv[: len(a)], inv[len(a) :]
    a, b = np.minimum(a, b), np.maximum(a, b)
    return graph(d["xy"][used], a, b, d["links"][:, 2])


def pednet(path):
    csv.field_size_limit(10**9)
    ids, a, b, w = {}, [], [], []
    for row in csv.DictReader(open(path)):
        for line in json.loads(row["geometry"])["coordinates"]:
            pts = [((x - LON) * KX, (y - LAT) * KY) for x, y, *_ in line]
            length = sum(map(math.dist, pts, pts[1:]))
            i, j = (ids.setdefault((round(x, 1), round(y, 1)), len(ids)) for x, y in (pts[0], pts[-1]))
            if i != j and length:
                a.append(min(i, j)), b.append(max(i, j)), w.append(length)
    return graph(np.array(list(ids)), np.array(a), np.array(b), np.array(w))


def main():
    nets = dict(city_pednet=pednet(sys.argv[1]), osm_foot_only=osm(sys.argv[2]), osm_with_streets=osm(sys.argv[3]))
    city, rng = nets["city_pednet"], np.random.default_rng(20261228)
    starts = rng.choice(city[1], 60, replace=False)
    pairs = []
    for s in starts:
        gap = np.hypot(*(city[3][city[1]] - city[3][s]).T)
        for t in rng.choice(city[1][(gap > 500) & (gap < 2500)], 10, replace=False):
            pairs.append((s, t))
    where = [city[3][list(p)] for p in pairs]
    dist, snaps = {}, {}
    for name, (m, main_part, tree, _) in nets.items():
        gap, near = tree.query(np.array(where).reshape(-1, 2))
        near = main_part[near].reshape(-1, 2)
        roots, inv = np.unique(near[:, 0], return_inverse=True)
        dist[name] = dijkstra(m, directed=False, indices=roots, limit=12000)[inv, near[:, 1]]
        snaps[name] = gap.reshape(-1, 2).max(1)
    q = lambda v: {k: round(float(np.quantile(v, p)), 3) for k, p in [("median", 0.5), ("p90", 0.9), ("p99", 0.99)]}
    report = dict(note="Disagreement between sources. Not ground truth.", trips=len(pairs),
                  straight_line_m=[500, 2500], networks={}, comparisons={})
    for name, (m, main_part, _, pts) in nets.items():
        report["networks"][name] = dict(nodes=len(pts), links=m.nnz, largest_component_share=round(len(main_part) / len(pts), 4),
                                        snap_m=q(snaps[name]), snapped_within_25m=round(float((snaps[name] <= 25).mean()), 3))
    for a, b in [("osm_foot_only", "city_pednet"), ("osm_with_streets", "city_pednet"), ("osm_foot_only", "osm_with_streets")]:
        ok = (snaps[a] <= 25) & (snaps[b] <= 25) & np.isfinite(dist[a]) & np.isfinite(dist[b]) & (dist[b] > 0)
        diff = dist[a][ok] / dist[b][ok] - 1
        report["comparisons"][f"{a} vs {b}"] = dict(trips=int(ok.sum()), median_difference=round(float(np.median(diff)), 3),
                                                    absolute_difference=q(abs(diff)), share_over_10_percent=round(float((abs(diff) > 0.1).mean()), 3))
    (Path(__file__).parent / "results" / "source-comparison.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
