"""Independent shortest path over the built tile, for route verification."""
import heapq
import json
import random


def load(path="toronto/dist/tile.json"):
    d = json.load(open(path))
    adj = {}
    for e in d["edges"]:
        adj.setdefault(e["u"], []).append((e["v"], e["weight"]))
    return d, adj


def dist(adj, s, g):
    h = [(0.0, s)]
    seen = {}
    while h:
        d, u = heapq.heappop(h)
        if u == g:
            return d
        if u in seen:
            continue
        seen[u] = d
        for v, w in adj.get(u, ()):
            if v not in seen:
                heapq.heappush(h, (d + w, v))
    return None


def pairs(data, k=20, seed=7):
    """k reproducible random landmark pairs."""
    nodes = [lm["node"] for lm in data["landmarks"]]
    rng = random.Random(seed)
    return [rng.sample(nodes, 2) for _ in range(k)]


if __name__ == "__main__":
    data, adj = load()
    out = {}
    for s, g in pairs(data, 28):
        out[f"{s}:{g}"] = dist(adj, s, g)
    print(json.dumps(out, indent=0))
