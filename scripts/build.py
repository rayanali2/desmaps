"""Rebuild the cached Waterloo network and emit portable graph states."""

import hashlib
import json
from pathlib import Path

from reference.fixtures import fixture
from runtime.compiler import compile_graph
from scripts import network

OUT = Path("dist")


def manifest(graph):
    lines = [
        "DesMaps • Waterloo",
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


def build(key):
    campus = key == "network"
    data = json.loads(Path("data", key + ".json").read_text())
    if not campus:
        assert data == json.loads(json.dumps(fixture(key)))
    context = json.loads(Path("data/context.json").read_text()) if campus else None
    graph = compile_graph(data, mode=int(campus), block=51 if campus else 5, context=context)
    target = OUT / ("graph-state.json" if campus else key + ".json")
    target.write_text(json.dumps(graph, indent=2, ensure_ascii=False) + "\n")
    if campus:
        (OUT / "expressions.txt").write_text(manifest(graph))
    print(target, len(graph["expressions"]["list"]), "rows")
    return target


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    network.build()
    paths = [build(key) for key in ["fixture", "isolated", "directed", "network"]]
    paths += [OUT / "expressions.txt", Path("data/network.json"), Path("data/context.json")]
    (OUT / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p}\n" for p in paths)
    )
