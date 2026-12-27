"""Compare actual calculator observations against the independent heap oracle."""

import hashlib
import json
import math
from pathlib import Path
from statistics import median
from reference.oracle import validate_path


def verify():
    report = json.loads(Path("docs/native-results.json").read_text())
    for name, state in report["states"].items():
        file = Path("dist", "graph-state.json" if name == "network" else name + ".json")
        assert state["sha256"] == hashlib.sha256(file.read_bytes()).hexdigest()
        assert not state["errors"]
    for row in report["routes"]:
        key = row["key"]
        graph = json.loads(Path("data", key + ".json").read_text())
        s, t, block = row["s"], row["g"], row["b"]
        d = row["distance"] if row["phase"] == 3 else math.inf
        edges = row["edges"]
        validate_path(graph, s, t, block, d, edges)
        if d < math.inf:
            assert abs(row["minutes"] - d / 78) < 0.050001
        else:
            assert row["distance"] is None and row["minutes"] is None
        paths = [graph["edges"][i - 1] for i in edges]
        assert row["highlighted"] == sorted(e["physical_id"] for e in paths)
        assert row["segments"] == sum(len(e["geometry"]) - 1 for e in paths)
        if key == "directed" and s == 1:
            assert edges == {0: [2, 5, 7], 2: [3, 5, 7], 5: [4, 6, 7]}[block]
        if key == "fixture" and s == 1 and t == 5:
            assert edges == ([1, 7, 11] if block else [1, 5, 9, 11])
    print(
        len(report["routes"]), "native distances, directed paths and highlighted geometry verified"
    )
    campus = [r for r in report["routes"] if r["key"] == "network"]
    assert len({(r["s"], r["g"]) for r in campus}) >= 20
    for mode in [None, 0, 1]:
        rows = [r for r in campus if mode is None or r["m"] == mode]
        ms = [r["ms"] for r in rows]
        print(
            "Campus",
            {None: "all", 0: "Dijkstra", 1: "A*"}[mode],
            len(rows),
            "median",
            median(ms),
            "ms worst",
            max(ms),
            "ms",
        )


if __name__ == "__main__":
    verify()
