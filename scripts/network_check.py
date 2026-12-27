"""Offline regression check for graph reduction. Run python3 -m scripts.network_check."""

import gzip
from itertools import permutations
import json
import math

from reference.oracle import shortest
from scripts.network import CACHE, DATA, project, validate, walk_graph


def check():
    source = json.loads(gzip.decompress(CACHE.read_bytes()))["elements"]
    nodes, ways = [
        {row["id"]: row for row in source if row["type"] == kind} for kind in ("node", "way")
    ]
    xy = {key: project(row) for key, row in nodes.items()}
    adj = walk_graph(nodes, ways, xy)
    segments = [(a, b) for a, ns in adj.items() for b in sorted(ns)]
    raw = dict(
        nodes=[dict(id=v) for v in adj],
        edges=[
            dict(id=i, physical_id=i, u=u, v=v, weight=math.dist(xy[u], xy[v]))
            for i, (u, v) in enumerate(segments, 1)
        ],
    )
    compact = json.loads((DATA / "network.json").read_text(encoding="utf8"))
    validate(compact)
    deltas = []
    for a, b in permutations(compact["landmarks"], 2):
        original, _ = shortest(raw, a["osm_entrance"], b["osm_entrance"])
        result, _ = shortest(compact, a["node"], b["node"])
        assert math.isfinite(original)
        assert abs(original - result) < 1e-6, (a["short"], b["short"], original, result)
        deltas.append(abs(original - result))
    print(
        f"{len(deltas)} ordered landmark pairs verified against unpruned paths. "
        f"Maximum absolute difference {max(deltas):.3g} m."
    )


if __name__ == "__main__":
    check()
