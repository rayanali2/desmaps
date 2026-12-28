"""Build routing-only benchmark states from local tiles. Run from the repository root.

python -m experiments.scale.make_states TILE_DIR OUT_DIR
Nothing here is shipped. The states embed OSM data (ODbL), so OUT_DIR stays outside the repository.
"""

import gzip
import json
import math
from pathlib import Path
import random
import sys

from reference.oracle import shortest
from runtime import compiler
from runtime.compiler import Graph, cases, update, vec


def crop(data, radius):
    """Smaller square from a tile, keeping its largest connected part."""
    near = {n["id"] for n in data["nodes"] if max(abs(n["x"]), abs(n["y"])) <= radius}
    out = {i: [] for i in near}
    for e in data["edges"]:
        if e["u"] in near and e["v"] in near:
            out[e["u"]].append(e["v"])
    best = set()
    while near:
        root = min(near)
        seen, stack = {root}, [root]
        while stack:
            for v in out[stack.pop()]:
                if v not in seen:
                    seen.add(v)
                    stack.append(v)
        near -= seen
        best = max(best, seen, key=len)
    ids = {v: i for i, v in enumerate(sorted(best), 1)}
    edges = [dict(e, u=ids[e["u"]], v=ids[e["v"]]) for e in data["edges"] if e["u"] in ids and e["v"] in ids]
    for i, e in enumerate(edges, 1):
        e.update(id=i, physical_id=(i + 1) // 2)
    nodes = [dict(n, id=ids[n["id"]]) for n in data["nodes"] if n["id"] in ids]
    return dict(nodes=nodes, edges=edges, landmarks=[], metadata=dict(synthetic=True))


def shipped(data, s, g):
    """The shipped search formulas with the map and the slow closure-choice helper left out."""
    from runtime import map as drawing

    keep_detours, draw = compiler.detours, drawing.draw
    compiler.detours, drawing.draw = lambda edges: [1], lambda *a: None
    try:
        state = compiler.compile_graph(data, mode=1)
    finally:
        compiler.detours, drawing.draw = keep_detours, draw
    for row in state["expressions"]["list"]:
        if row["id"] in ("s", "g"):
            row["latex"] = f"{row['id']}={s if row['id'] == 's' else g}"
    drop = {"closure_choice", "onroute", "detourable", "closable", "target", "nextstep", "toggleclosure", "compare", "extra"}
    state["expressions"]["list"] = [r for r in state["expressions"]["list"] if r["id"] not in drop]
    return state


def frontier(data, s, g, rounds, block=0):
    """Relax every junction together. One tick advances the whole frontier by `rounds` hops."""
    n = len(data["nodes"])
    slots = [[] for _ in range(n)]
    for e in data["edges"]:
        slots[e["v"] - 1].append((e["u"], e["weight"], e["physical_id"]))
    width = max(map(len, slots))
    for row in slots:
        row.extend([(1, 10**12, 0)] * (width - len(row)))
    graph = Graph()
    ex = graph.expr
    ex("play", "G")
    for key, value in dict(s=s, g=g, b=block, h=0, r=0, k=0, j=1).items():
        ex(key, f"{key}={value}")
    ex("n", f"n={n}")
    ex("f", "f=10^{12}")
    ex("I", "I=[1...n]")
    ex("Q", "Q=[0]")
    ex("D", "D=fI^0")
    ex("p", "p=h")
    for i in range(width):
        ex(f"U{i}", f"U_{{{i + 1}}}=" + vec(row[i][0] for row in slots))
        ex(f"W{i}", f"W_{{{i + 1}}}=" + vec(row[i][1] for row in slots))
        ex(f"B{i}", f"B_{{{i + 1}}}=" + vec(row[i][2] for row in slots))
        ex(f"w{i}", f"w_{{{i + 1}}}=" + cases(f"b=0:W_{{{i + 1}}}", f"B_{{{i + 1}}}=b:f", f"W_{{{i + 1}}}"))
    terms = ",".join(f"d[U_{{{i}}}[i]]+w_{{{i}}}[i]" for i in range(1, width + 1))
    ex("F", rf"F(d)=\left[\min(d[i],{terms})\operatorname{{for}}i=I\right]")
    ex("M1", "M_{1}=F(D)")
    for i in range(2, rounds + 1):
        ex(f"M{i}", f"M_{{{i}}}=F(M_{{{i - 1}}})")
    new = f"M_{{{rounds}}}"
    # Safe to stop once nothing nearer than the goal is still improving.
    ex("live", r"c=\operatorname{total}(" + cases(f"{new}<D:" + cases(f"{new}<{new}[g]:1", "0"), "0") + ")")
    ex("R", "R=" + update(h=1, k=0, j="g", Q="[g]", D=cases("I=s:0", "f")))
    ex("T", "T=" + cases("c>0:(" + update(D=new, k="k+1") + ")", r"D[g]\ge f:(h\to 4,r\to 0)", r"h\to 2"))
    near = ",".join(f"U_{{{i}}}[j]" for i in range(1, width + 1))
    cost = ",".join(f"D[U_{{{i}}}[j]]+w_{{{i}}}[j]" for i in range(1, width + 1))
    ex("N", f"N=[{near}]")
    ex("K", f"K=[{cost}]")
    ex("w", r"w=N[K=\min(K)][1]")
    ex("L", "L=" + cases("j=s:(" + update(h=3, r=0) + ")", "(" + update(j="w", Q=r"\operatorname{join}([w],Q)", k="k+1") + ")"))
    ex("A", "A=" + cases("p=0:R", "p=1:T", "p=2:L"))
    ex("G", r"G=(R,r\to 1)")
    return graph.state()


def query(data, metres, seed):
    """A repeatable trip whose straight-line length is close to `metres`."""
    rng, best = random.Random(seed), None
    for _ in range(4000):
        a, b = rng.sample(data["nodes"], 2)
        gap = abs(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) - metres)
        if best is None or gap < best[0]:
            best = gap, a["id"], b["id"]
    return best[1:]


def main():
    tiles, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    index = []
    for label, source, radius, metres in [
        ("downtown-500m", "downtown-500", 250, 400),
        ("downtown-900m", "downtown-500", 450, 800),
        ("suburb-3km", "scarborough-1500", 1500, 2500),
        ("downtown-2km", "downtown-1000", 1000, 1800),
        ("downtown-2.8km", "downtown-1500", 1400, 2500),
    ]:
        data = crop(json.loads((tiles / f"{source}.json").read_text()), radius)
        n, e = len(data["nodes"]), len(data["edges"])
        width = max(sum(1 for x in data["edges"] if x["u"] == v) for v in
                    {x["u"] for x in data["edges"][:]}) if n < 2000 else None
        cases_ = [("", 7, r, 0) for r in (1, 8)] + [(f"-trip{i}", i, 8, 0) for i in range(1, 5)] + [("-closed", 7, 8, 1)]
        jobs = [("frontier", *c) for c in cases_]
        if n < 2000:
            jobs = [("shipped", tag, seed, 1, 0) for tag, seed, r, close in cases_[1:-1]] + jobs
        for kernel, tag, seed, rounds, close in jobs:
            s, g = query(data, metres, seed)
            best, route = shortest(data, s, g)
            block = 0
            if close:
                block = data["edges"][route[len(route) // 2] - 1]["physical_id"]
                best, route = shortest(data, s, g, block)
            state = shipped(data, s, g) if kernel == "shipped" else frontier(data, s, g, rounds, block)
            text = json.dumps(state, separators=(",", ":"))
            name = f"{label}-{kernel}-{rounds}{tag}.json"
            (out / name).write_text(text)
            index.append(dict(
                file=name, tile=label, kernel=kernel, rounds=rounds, junctions=n, directed_edges=e, closed_path=block,
                longest_list=max(n * width, e + 1) if kernel == "shipped" else n,
                oracle_m=round(best, 6), oracle_hops=len(route),
                state_bytes=len(text.encode()), gzip_bytes=len(gzip.compress(text.encode())),
            ))
    (out / "index.json").write_text(json.dumps(index, indent=1))


if __name__ == "__main__":
    main()
