"""Emit a standalone Desmos calculator state. No shortest path code runs here."""

import math
import re


def num(x):
    return str(x) if type(x) is int else format(x, ".12f").rstrip("0").rstrip(".") or "0"


def vec(xs):
    return "[" + ",".join(map(num, xs)) + "]"


def cases(*branches):
    return r"\left\{" + ",".join(branches) + r"\right\}"


def update(**assignments):
    return ",".join(key + r"\to " + str(val) for key, val in assignments.items())


class Graph:
    def __init__(self):
        self.rows = []
        self.group = None
        self.viewport = (-3, 10, -6, 5)

    def add(self, kind, key, **fields):
        if self.group:
            fields["folderId"] = self.group
        self.rows.append(dict(type=kind, id=key, **fields))

    def folder(self, key, title):
        self.group = None
        self.add("folder", key, title=title, collapsed=True)
        self.group = key

    def note(self, key, text):
        self.add("text", key, text=text)

    def expr(self, key, latex, color="#25395A", **opts):
        self.add("expression", key, latex=latex, color=color, **opts)

    def state(self):
        assert len({row["id"] for row in self.rows}) == len(self.rows), "duplicate expression ID"
        return dict(
            version=11,
            randomSeed="de50a95bca1030120de50a95bca10301",
            graph=dict(
                viewport=dict(zip(["xmin", "xmax", "ymin", "ymax"], self.viewport)),
                showGrid=False,
                showXAxis=False,
                showYAxis=False,
                # Native Lock Viewport setting. Scrolling and dragging must not move the sheet.
                userLockedViewport=True,
            ),
            expressions=dict(
                list=self.rows,
                ticker=dict(
                    handlerLatex=cases("r=1:" + cases(r"p=0:r\to 0", r"p>2:r\to 0", "A")),
                    minStepLatex="10",
                    playing=True,
                ),
            ),
        )


def detours(edges):
    """One flag per physical path. 1 means its ends stay connected when it closes."""
    paths, out = {}, {}
    for edge in edges:
        paths.setdefault(edge["physical_id"], []).append(edge)
        out.setdefault(edge["u"], []).append(edge)

    def connected(edge):
        seen, stack = {edge["u"]}, [edge["u"]]
        while stack:
            for e in out.get(stack.pop(), []):
                if e["physical_id"] != edge["physical_id"] and e["v"] not in seen:
                    seen.add(e["v"])
                    stack.append(e["v"])
        return edge["v"] in seen

    assert sorted(paths) == list(range(1, len(paths) + 1)), "physical path IDs must be contiguous"
    return [int(all(map(connected, paths[i]))) for i in sorted(paths)]


def compile_graph(data, mode=0, block=5, context=None):
    nodes, edges = data["nodes"], data["edges"]
    n, e = len(nodes), len(edges)
    assert [v["id"] for v in nodes] == list(range(1, n + 1))
    assert [v["id"] for v in edges] == list(range(1, e + 1))
    adj = [[] for _ in nodes]
    alpha = 1.0
    for edge in edges:
        u, v, w = edge["u"], edge["v"], edge["weight"]
        assert 1 <= u <= n and 1 <= v <= n and 0 < w < 1e9 and edge["physical_id"] > 0
        a, b = nodes[u - 1], nodes[v - 1]
        d = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
        if d:
            alpha = min(alpha, w / d)
        adj[u - 1].append(edge["id"])
    assert sum(edge["weight"] for edge in edges) < 1e11
    width = max(map(len, adj))
    for row in adj:
        row.sort(key=lambda i: (edges[i - 1]["weight"], i))
        row.extend([e + 1] * (width - len(row)))
    start, goal = (
        (1, n)
        if data["metadata"]["synthetic"]
        else tuple(lm["node"] for lm in data["landmarks"][:2])
    )
    g = Graph()
    ex = g.expr
    g.note(
        "title",
        "DesMaps   /   "
        + ("Test network" if data["metadata"]["synthetic"] else "Waterloo  •  Campus walks"),
    )
    g.note(
        "help",
        "1   Click a pin for A, then a pin for B.\n"
        "2   Press Run.\n"
        "3   Press Block path, then Reroute.",
    )
    g.note("legend", "The same controls as actions: run or pause, step, reset.")
    ex("play", "G", "#1559F7")
    ex("single", "S", "#446079")
    ex("clear", r"Z,a\to 0", "#446079")
    if not data["metadata"]["synthetic"]:
        g.note(
            "creditnote", "© OpenStreetMap contributors\nhttps://www.openstreetmap.org/copyright"
        )
    g.folder("guide", "Places   /   pin names and node numbers")
    for lm in data["landmarks"]:
        g.note("place" + str(lm["node"]), f"{lm['short']}   ·   {lm['name']}   ({lm['node']})")
    g.folder("actions", "Actions   /   run · step · reset")
    ex("manual", "S=" + cases(r"r=1:r\to 0", "A"))
    ex(
        "run",
        "G="
        + cases(
            "r=1:r\\to 0",
            "p=1:r\\to 1",
            "p=2:r\\to 1",
            r"(R,r\to " + cases("v=0:0", "s=g:0", "1") + ")",
        ),
    )
    ex("step", "A=" + cases("p=0:R", r"k>2n+3:(h\to 5,r\to 0)", "p=1:T", "p=2:L"))
    ex("reset", "Z=" + update(h=0, r=0, k=0, Q="[0]", C="0I", D="fI_{o}", P="0I", H="0I_{b}", j=1))
    g.folder("inputs", "Inputs   /   s origin · g goal · b closure · m A*")
    limit = max(i["physical_id"] for i in edges)
    for key, val, lo, hi in [
        ("s", start, 1, n),
        ("g", goal, 1, n),
        ("b", 0, 0, limit),
        ("m", mode, 0, 1),
    ]:
        ex(
            key,
            key + "=" + str(val),
            slider=dict(hardMin=True, hardMax=True, min=str(lo), max=str(hi), step="1"),
        )
    g.folder("machine", "Memory   /   distance · parent edge · closed · route")
    for key, val in dict(
        h=0,
        r=0,
        k=0,
        j=1,
        a=0,
        s_0=start,
        g_0=goal,
        b_0=0,
        m_0=mode,
        D=vec([10**12] * n),
        P=vec([0] * n),
        C=vec([0] * n),
        Q="[0]",
        H=vec([0] * limit),
        o_p=0,
        o_l=0,
        o_h=vec([0] * limit),
    ).items():
        ex(key, re.sub("_(.)", r"_{\1}", key) + "=" + str(val))
    g.folder("search", "Search   /   choose minimum · relax outgoing paths")
    ex("n", "n=" + str(n))
    ex("f", "f=10^{12}")
    ex("I", "I=[1...n]")
    ex("ones", "I_{o}=0I+1")
    ex("Iblock", "I_{b}=[1..." + str(limit) + "]")
    ex(
        "valid",
        "v="
        + cases(
            "m<0:0",
            "m>1:0",
            "s<1:0",
            "s>n:0",
            "g<1:0",
            "g>n:0",
            "b<0:0",
            f"b>{limit}:0",
            r"s=\operatorname{floor}(s):"
            + cases(
                r"g=\operatorname{floor}(g):"
                + cases(r"b=\operatorname{floor}(b):" + cases("m=0:1", "m=1:1", "0"), "0"),
                "0",
            ),
            "0",
        ),
    )
    ex("dirty", r"d=(s-s_{0})^2+(g-g_{0})^2+(b-b_{0})^2+(m-m_{0})^2")
    ex("p", "p=" + cases("v=0:5", "d>0:0", "h"))
    ex(
        "R",
        "R="
        + update(
            h=cases("v=0:5", "s=g:3", "1"),
            k=0,
            j="g",
            Q="[0]",
            P="0I",
            C="0I",
            D=cases("I=s:0", "f"),
            H="0I_{b}",
        )
        + r",s_{0}\to s,g_{0}\to g,b_{0}\to b,m_{0}\to m",
    )
    ex(
        "heuristic",
        r"Y_{h}=" + num(math.floor(alpha * 10**8) / 10**8) + r"m\sqrt{(X-X[g])^2+(Y-Y[g])^2}",
    )
    ex("F", "F=" + cases("C=1:2f", "D+Y_{h}"))
    ex("u", r"u=\min(I[F=\min(F)])")
    ex("slots", f"J=O[{width}(u-1)+[1...{width}]]")
    ex("enabled", "J_{a}=" + cases(f"B[J]=b:{e + 1}", "J"))
    ex(
        "edge",
        "E=" + cases(*(f"I=V[J_{{a}}[{i}]]:J_{{a}}[{i}]" for i in range(1, width + 1)), str(e + 1)),
    )
    ex("candidate", "K=" + cases("C=1:f", "D[u]+W[E]"))
    ex(
        "relax",
        "T="
        + cases(
            r"D[u]\ge f:(h\to 4,r\to 0,k\to k+1)",
            r"u=g:(h\to 2,k\to k+1)",
            "("
            + update(D=cases("K<D:K", "D"), P=cases("K<D:E", "P"), C=cases("I=u:1", "C"), k="k+1")
            + ")",
        ),
    )
    g.folder("trace", "Trace   /   follow parents toward the start")
    ex("back", "w=P[j]")
    ex(
        "traceaction",
        "L="
        + cases(
            r"w=0:(h\to 5,r\to 0)",
            r"\operatorname{length}(Q)>n:(h\to 5,r\to 0)",
            "("
            + update(
                j="U[w]",
                Q=r"\operatorname{join}([w],Q)",
                H=cases("I_{b}=B[w]:1", "H"),
                h=cases("U[w]=s:3", "2"),
                r=cases("U[w]=s:0", "r"),
                k="k+1",
            )
            + ")",
        ),
    )
    ex("distance", "l=" + cases("p=3:D[g]", "-1"))
    ex("minutes", r"l_{m}=\operatorname{round}(l/78,1)")
    ex("rounded", r"l_{d}=\operatorname{round}(l)")
    ex("expanded", r"c=\operatorname{total}(C)")
    g.folder("closure_choice", "Closure   /   which path Block closes · open route to compare")
    ex("onroute", "c_{p}=B[Q[Q>0]]")
    ex("detourable", "N=" + vec(detours(edges)))
    ex("closable", "c_{q}=c_{p}[N[c_{p}]=1]")

    def middle(name):
        length = r"\operatorname{length}(" + name + ")"
        return length + ">0:" + name + r"[\operatorname{ceil}(" + length + "/2)]"

    ex(
        "target",
        "q="
        + cases(
            "p=3:" + cases(f"H[{block}]=1:{block}", middle("c_{q}"), middle("c_{p}"), str(block)),
            str(block),
        ),
    )
    # 1 when the closure button is the useful next step. Otherwise it only reopens.
    ex(
        "nextstep",
        "n_{x}="
        + cases("p=3:" + cases("b>0:0", "s=g:0", "1"), "p=4:" + cases("b>0:1", "0"), "0"),
    )
    ex(
        "toggleclosure",
        r"M=\left\{n_{x}+b>0:(Z,"
        + update(
            b=cases("b=0:q", "0"),
            **{
                "o_{p}": cases("p=3:" + cases("b=0:1000s+g", "o_{p}"), "o_{p}"),
                "o_{l}": cases("p=3:" + cases("b=0:l", "o_{l}"), "o_{l}"),
                "o_{h}": cases("p=3:" + cases("b=0:H", "o_{h}"), "o_{h}"),
            },
        )
        + r")\right\}",
    )
    ex("compare", "o=" + cases("b>0:" + cases("o_{p}=1000s+g:1", "0"), "0"))
    ex("extra", r"o_{d}=\operatorname{round}(l)-\operatorname{round}(o_{l})")
    g.folder("network", "Network   /   coordinates · directed edges · adjacency")
    for key, field in [("X", "x"), ("Y", "y")]:
        ex(key, key + "=" + vec(i[field] for i in nodes))
    for key, field, end in [
        ("U", "u", 0),
        ("V", "v", 0),
        ("B", "physical_id", -1),
        ("W", "weight", 10**12),
    ]:
        ex(key, key + "=" + vec([i[field] for i in edges] + [end]))
    ex("O", "O=" + vec(i for row in adj for i in row))
    from .map import draw

    draw(g, data, context, block)
    return g.state()
