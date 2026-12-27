"""Independent heap-based shortest paths and route checks. Test code only."""

from heapq import heappop, heappush
from math import fsum, inf, isclose, isfinite


def _query(graph, s, t, block):
    nodes = {row["id"] for row in graph["nodes"]}
    if any(type(i) is not int or i not in nodes for i in (s, t)):
        raise ValueError("Endpoints must be integer node IDs")
    if type(block) is not int or (
        block and not any(edge["physical_id"] == block for edge in graph["edges"])
    ):
        raise ValueError("Block must be 0 or a physical edge ID")


def shortest(graph, s, t, block=0):
    """Return (length in metres, ordered directed edge IDs), or (inf, [])."""
    _query(graph, s, t, block)
    outgoing = {node["id"]: [] for node in graph["nodes"]}
    # Visit equal parallel edges in edge ID order even if stored out of order.
    for edge in sorted(graph["edges"], key=lambda edge: edge["id"]):
        if not isfinite(edge["weight"]) or edge["weight"] <= 0:
            raise ValueError("Expected finite positive edge lengths")
        if edge["physical_id"] != block:
            outgoing[edge["u"]].append(edge)

    best = {s: 0}
    previous = {}
    queue = [(0, s)]
    while queue:
        length, u = heappop(queue)
        if length != best[u]:
            continue
        if u == t:
            route = []
            while u != s:
                u, edge_id = previous[u]
                route.append(edge_id)
            return length, route[::-1]
        for edge in outgoing[u]:
            v = edge["v"]
            candidate = length + edge["weight"]
            if candidate < best.get(v, inf):
                best[v] = candidate
                previous[v] = u, edge["id"]
                heappush(queue, (candidate, v))
    return inf, []


def validate_path(graph, s, t, block, distance, edge_ids):
    """Check a forward route against the graph and oracle, allowing equal optima.

    For 'unreachable', pass math.inf and an empty edge sequence. Return the
    measured length (or math.inf). Raise ValueError on any discrepancy.
    """
    expected, _ = shortest(graph, s, t, block)
    if expected == inf:
        if distance != inf or len(edge_ids):
            raise ValueError("Expected no route and no stale path")
        return inf
    if not isfinite(distance) or distance < 0:
        raise ValueError(f"Expected finite distance {expected}, received {distance}")
    rows = {edge["id"]: edge for edge in graph["edges"]}
    u = s
    seen = {u}
    weights = []
    for i in edge_ids:
        # Desmos observers can return integral floating-point numbers.
        if type(i) not in (int, float) or i not in rows:
            raise ValueError(f"Unknown edge ID {i}")
        edge = rows[i]
        if edge["physical_id"] == block or edge["u"] != u:
            raise ValueError(f"Edge {i} is closed or does not leave node {u}")
        u = edge["v"]
        if u in seen:
            raise ValueError(f"Route repeats node {u}")
        seen.add(u)
        weights.append(edge["weight"])
    if u != t:
        raise ValueError(f"Route ends at {u}, expected {t}")
    measured = fsum(weights)
    for value in (distance, measured):
        if not isclose(value, expected, abs_tol=1e-6, rel_tol=1e-8):
            raise ValueError(f"Path sum {measured}, reported {distance}, oracle {expected}")
    return measured
