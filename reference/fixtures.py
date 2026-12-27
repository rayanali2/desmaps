"""Regenerate the small synthetic networks with python3 -m reference.fixtures."""

import json
import math
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"


def fixture(kind):
    if kind not in ("fixture", "isolated", "directed"):
        raise ValueError(kind)
    directed = kind == "directed"
    if directed:
        points = [(0, 0), (1, 1), (1, -1), (2, 0), (3, 0)]
        # A heavy parallel edge first, then two equal-cost edges and a diamond.
        roads = [(1, 2, 3), (1, 2, 2), (1, 2, 2), (1, 3, 2), (2, 4, 2), (3, 4, 2), (4, 5, 1)]
    else:
        points = [(x, 0) for x in (0, 2, 3, 4, 7)]
        roads = [(1, 2, 2), (1, 3, 5), (2, 3, 1), (2, 4, 4), (3, 4, 1), (4, 5, 3), (3, 5, 8)]
        if kind == "isolated":
            roads = roads[:5]

    edges = []
    for pid, (u, v, weight) in enumerate(roads, start=1):
        a, b = points[u - 1], points[v - 1]
        # Place a bend on the perpendicular bisector so polyline length = cost.
        chord = math.dist(a, b)
        side = -1 if (directed and pid in (3, 4, 6)) or (not directed and u != 2) else 1
        offset = side * math.sqrt(max(0, weight**2 - chord**2)) / (2 * chord)
        bend = (
            (a[0] + b[0]) / 2 - offset * (b[1] - a[1]),
            (a[1] + b[1]) / 2 + offset * (b[0] - a[0]),
        )
        geometry = [a, bend, b] if weight > chord or v == 5 else [a, b]
        for _ in range(1 if directed else 2):
            edges.append(
                dict(id=len(edges) + 1, u=u, v=v, weight=weight, physical_id=pid, geometry=geometry)
            )
            u, v, geometry = v, u, geometry[::-1]

    return {
        "metadata": {
            "source": "DesMaps " + kind,
            "attribution": "Synthetic demonstration network",
            "units": "m",
            "synthetic": True,
        },
        "nodes": [dict(id=i, x=x, y=y) for i, (x, y) in enumerate(points, 1)],
        "edges": edges,
        "landmarks": [dict(name=f"Node {i}", short=str(i), node=i) for i in range(1, 6)],
    }


if __name__ == "__main__":
    for name in ("fixture", "isolated", "directed"):
        (DATA / f"{name}.json").write_text(json.dumps(fixture(name), indent=2) + "\n")
