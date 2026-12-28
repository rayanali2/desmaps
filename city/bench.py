"""Kernel-only state for timing and checking routes (no map)."""
import json, sys
from runtime.compiler import Graph, cases
from . import kernel, pack

city = pack.compile_city(*pack.load())
g = Graph()
ex = g.expr
ex("go", "(0,0)", pointSize="40", dragMode="NONE", clickableInfo=dict(enabled=True, latex=r"h\to 0,r\to 1"))
for key in ("s", "g"):
    ex(key, f"{key}=1", slider=dict(hardMin=True, hardMax=True, min="1", max=str(city["total"]), step="1"))
ex("b", "b=0")
m, spans = kernel.tables(ex, city)
kernel.state(ex, 1, 1, m)
kernel.search(ex, m, spans, city["slots"])
st = g.state()
st["expressions"]["ticker"] = dict(handlerLatex=cases("r=1:" + cases(r"h>5:r\to 0", "A")), minStepLatex="0", playing=True)
json.dump(st, open(sys.argv[1], "w"), separators=(",", ":"))
