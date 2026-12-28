"""The city search as Desmos formulas. No route is prepared in advance.

h = 1  settle the start's cell
h = 2  settle the border network (and the cell with a closed path, link by link)
h = 3  open one cell and settle it from its borders
h = 4  walk back through that cell, eight links per tick, into the next cell
h = 6  done      h = 7  no way through

All lengths are whole decimetres, so every comparison is exact.
"""

from runtime.compiler import cases, update, vec

from .pack import chunk

# Hops per tick: inside the open cell, on the border network, walking back. The
# step action re-runs all of them every tick, and a border hop costs most.
ROUNDS, CROSS, HOPS = 16, 2, 8
FAR = 10**9


def pick(name, index, count, body):
    """Choose list number `index` out of name_1 … name_count."""
    out = body(f"{name}_{{{count}}}")
    for i in range(count - 1, 0, -1):
        out = cases(f"{index}={i}:{body(f'{name}_{{{i}}}')}", out)
    return out


def tables(ex, city):
    """Packed lists plus the tables that say where each cell starts."""
    for name, key, tag in (("N", "nodes", "n"), ("L", "links", "h"), ("G", "streams", "g")):
        lists, where = chunk(city[key])
        for i, l in enumerate(lists, 1):
            ex(f"{name}{i}", f"{name}_{{{i}}}=" + vec(l))
        for part, k in (("K", 0), ("A", 1), ("B", 2)):
            ex(part + tag, f"{part}_{{{tag}}}=" + vec(w[k] for w in where))
        ex(
            name + "f",
            f"{name}_{{f}}(c)="
            + pick(name, f"K_{{{tag}}}[c]", len(lists),
                   lambda l: f"{l}[A_{{{tag}}}[c]...B_{{{tag}}}[c]]"),
        )
    ex("Fc", "F_{c}=" + vec(city["first"]))
    ex("X0", "X_{0}=" + vec(p[0] for p in city["corners"]))
    ex("Y0", "Y_{0}=" + vec(p[1] for p in city["corners"]))
    ex("nc", "n_{c}=B_{n}-A_{n}+1")

    m = len(city["border"])
    ex("Bc", "B_{c}=" + vec(b[0] for b in city["border"]))
    ex("Bl", "B_{l}=" + vec(b[1] for b in city["border"]))
    cells = len(city["nodes"])
    start = [min(i for i, b in enumerate(city["border"], 1) if b[0] == c + 1) for c in range(cells)]
    end = [max(i for i, b in enumerate(city["border"], 1) if b[0] == c + 1) for c in range(cells)]
    ex("Ab", "A_{b}=" + vec(start))
    ex("Bb", "B_{b}=" + vec(end))
    none = (1, FAR, 1, 1, 0)
    for k in (1, 2):
        rows = [(r + [none, none])[k - 1] for r in city["cross"]]
        ex(f"X{k}", f"X_{{{k}}}=" + vec(r[0] for r in rows))
        ex(f"Z{k}", f"Z_{{{k}}}=" + vec(r[1] for r in rows))
        # first point * 1000 + segments * 2 + stored in walking order
        ex(f"Cx{k}", f"C_{{{k}}}=" + vec(r[2] * 1000 + r[3] * 2 + r[4] for r in rows))
    ex("Cg", "C_{g}=" + vec(city["cross_stream"]))
    arcs = [row or [1 + 10**4 * FAR] for row in city["arcs"]]
    lists, where = chunk(arcs)
    for i, l in enumerate(lists, 1):
        ex(f"J{i}", f"J_{{{i}}}=" + vec(l))
        ex(f"Tj{i}", rf"T_{{j{i}}}=\operatorname{{mod}}(J_{{{i}}},10^{{4}})")
        ex(f"wj{i}", rf"w_{{j{i}}}=\operatorname{{floor}}(J_{{{i}}}/10^{{4}})")
    ex("aj", "a_{j}=" + vec(w[1] for w in where))
    ex("ej", "e_{j}=" + vec(w[2] for w in where))
    spans = []
    for i in range(1, len(lists) + 1):
        rows = [n for n, w in enumerate(where, 1) if w[0] == i]
        spans.append((rows[0], rows[-1]))
    return m, spans


def state(ex, start, goal, m):
    for key, val in dict(
        h=0, r=0, k=0, j=1, a=0, s_0=start, g_0=goal, b_0=0, c_u=1, l_0=0,
        D=f"[{FAR}]", O=rf"[1...{m}]\cdot 0+{FAR}", R="[]", Q="[]", W="[]", o_p=0, o_l=0,
    ).items():
        ex(key, key.replace("_", "_{") + ("}" if "_" in key else "") + "=" + str(val))


def search(ex, m, spans, slots):
    ex("f", f"f={FAR}")
    for v in "sg":
        ex("c" + v, rf"c_{{{v}}}=\operatorname{{total}}(\left\{{F_{{c}}<{v}:1,0\right\}})")
        ex("l" + v, f"l_{{{v}}}={v}-F_{{c}}[c_{{{v}}}]")
    ex("cb", r"c_{b}=\operatorname{floor}(b/10^{6})")
    ex("pb", r"p_{b}=\operatorname{floor}(\operatorname{mod}(b,10^{6})/100)")

    # The open cell.
    ex("Nc", "N_{c}=N_{f}(c_{u})")
    ex("Lc", "L_{c}=L_{f}(c_{u})")
    ex("Gc", "G_{c}=G_{f}(c_{u})")
    ex("mc", r"m_{c}=\operatorname{length}(L_{c})")
    ex("ta", r"t_{a}=\operatorname{mod}(L_{c},10^{3})")
    ex("tb", r"t_{b}=\operatorname{mod}(\operatorname{floor}(L_{c}/10^{3}),10^{3})")
    ex("Pc", r"P_{c}=\operatorname{mod}(\operatorname{floor}(L_{c}/10^{6}),10^{4})")
    ex("Sc", r"S_{c}=\operatorname{mod}(\operatorname{floor}(L_{c}/10^{10}),100)")
    ex("Ec", r"E_{c}=\operatorname{floor}(L_{c}/10^{12})")
    # Shape points in city metres, and each segment's length in decimetres.
    ex("xk", r"x_{k}=\operatorname{floor}(G_{c}/10^{4})+X_{0}[c_{u}]")
    ex("yk", r"y_{k}=\operatorname{mod}(G_{c},10^{4})+Y_{0}[c_{u}]")
    ex("zk", r"z_{k}=\operatorname{length}(G_{c})")
    ex("dk", r"d_{k}=\operatorname{floor}(10\sqrt{(x_{k}[2...z_{k}]-x_{k}[1...z_{k}-1])^{2}"
                r"+(y_{k}[2...z_{k}]-y_{k}[1...z_{k}-1])^{2}}+0.5)")
    ex("w0", r"w_{0}=\left[\max(1,\operatorname{total}(d_{k}[P_{c}[i]...P_{c}[i]+S_{c}[i]-1]))"
                r"\operatorname{for}i=[1...m_{c}]\right]")
    ex("w1", "w_{1}=" + cases("c_{b}=c_{u}:" + cases("P_{c}=p_{b}:f", "w_{0}"), "w_{0}"))
    # Both directions of every link, sorted by the junction they leave.
    ex("ta2", r"t_{s}=\operatorname{join}(t_{a},t_{b})")
    ex("ho", r"h_{o}=\operatorname{sort}([1...2m_{c}],t_{s})")
    ex("hs", r"h_{s}=t_{s}[h_{o}]")
    ex("Tc", r"T_{c}=\operatorname{join}(t_{b},t_{a})[h_{o}]")
    ex("hl", r"h_{l}=\operatorname{mod}(h_{o}-1,m_{c})+1")
    ex("wc", "w_{c}=w_{1}[h_{l}]")
    ex("ac", r"a_{c}=[1...2m_{c}][h_{s}>\operatorname{join}(0,h_{s}[1...2m_{c}-1])]")
    ex("ec", r"e_{c}=\operatorname{join}(a_{c}[2...\operatorname{length}(a_{c})],2m_{c}+1)-1")
    ex("Ic", r"I_{c}=[1...\operatorname{length}(N_{c})]")
    # One hop for every junction of the open cell at once.
    # Slot k holds each junction's k-th link, or a far-away blank. Indexing
    # slots is much faster in the calculator than slicing a list per junction.
    ex("Tx", r"T_{x}=\operatorname{join}(T_{c},1)")
    ex("Wx", r"W_{x}=\operatorname{join}(w_{c},f)")
    for k in range(1, slots + 1):
        ex(f"sk{k}", f"s_{{k{k}}}=" + cases(f"a_{{c}}+{k - 1}>e_{{c}}:2m_{{c}}+1", f"a_{{c}}+{k - 1}"))
        ex(f"Tk{k}", f"T_{{k{k}}}=T_{{x}}[s_{{k{k}}}]")
        ex(f"Wk{k}", f"W_{{k{k}}}=W_{{x}}[s_{{k{k}}}]")
    near = ",".join(f"d[T_{{k{k}}}[i]]+W_{{k{k}}}[i]" for k in range(1, slots + 1))
    ex("Fd", rf"F_{{d}}(d)=\left[\min(d[i],{near})\operatorname{{for}}i=I_{{c}}\right]")
    # Each part rests while the others work: u_{m} marks a cell being settled.
    ex("um", "u_{m}=" + cases("h=1:1", "h=3:1", "h=2:" + cases("b>0:1", "0"), "0"))
    for i in range(1, ROUNDS + 1):
        old = f"M_{{{i - 1}}}" if i > 1 else "D"
        ex(f"M{i}", f"M_{{{i}}}=" + cases(f"u_{{m}}=1:F_{{d}}({old})", "D"))
    M = f"M_{{{ROUNDS}}}"
    ex("ct", rf"c_{{t}}=\operatorname{{total}}(\left\{{{M}<D:1,0\right\}})")

    # A cell opens knowing the distance to its borders, and zero at the start.
    # Border junctions come first in every cell, so this is one join.
    ex(
        "Ub",
        r"U_{b}(c)=\operatorname{join}(O[A_{b}[c]...B_{b}[c]],f+[A_{b}[c]...A_{b}[c]+n_{c}[c]-B_{b}[c]+A_{b}[c]-2]\cdot 0)",
    )
    ex(
        "Uo",
        "U_{o}(c)=" + cases("c=c_{s}:" + cases("[1...n_{c}[c]]=l_{s}:0", "U_{b}(c)"), "U_{b}(c)"),
    )

    # Border network: shortcuts inside cells and links between them.
    parts = []
    for i, (lo, hi) in enumerate(spans, 1):
        ex(
            f"Va{i}",
            rf"V_{{a{i}}}(o,v)=\left[\min(o[i],o[X_{{1}}[i]]+Z_{{1}}[i],o[X_{{2}}[i]]+Z_{{2}}[i],"
            + cases("B_{c}[i]=c_{b}:f", r"\min(v[a_{j}[i]...e_{j}[i]])")
            + rf")\operatorname{{for}}i=[{lo}...{hi}]\right]",
        )
        parts.append(f"V_{{a{i}}}(o,o[T_{{j{i}}}]+w_{{j{i}}})")
    ex("V", r"V(o)=\operatorname{join}(" + ",".join(parts) + ")")
    # With a closed path, its cell is searched link by link alongside.
    ex("Db", "D_{b}=" + cases("h=2:" + cases("B_{c}=c_{u}:D[B_{l}]", "f"), "O"))
    ex("O0", "O_{0}=" + cases("h=2:" + cases("b>0:" + cases("D_{b}<O:D_{b}", "O"), "O"), "O"))
    for i in range(1, CROSS + 1):
        ex(f"O{i}", f"O_{{{i}}}=" + cases(f"h=2:V(O_{{{i - 1}}})", "O"))
    On = f"O_{{{CROSS}}}"
    ex("co", rf"c_{{o}}=\operatorname{{total}}(\left\{{{On}<O:1,0\right\}})")
    ex("Du", "D_{u}=" + cases("h=2:" + cases("b>0:U_{o}(c_{u})", "D"), "D"))
    ex("Dn", "D_{n}=" + cases(f"D_{{u}}<{M}:D_{{u}}", M))
    ex("cd", r"c_{d}=" + cases(r"b>0:\operatorname{total}(\left\{D_{n}<D:1,0\right\})", "0"))

    # Walk back: the link whose far end explains this junction's distance.
    ex("vc", "v_{c}=" + cases("h=4:D[T_{c}]+w_{c}", "[0]"))
    ex(
        "pf",
        r"p_{f}(j)=\max(\operatorname{join}(0,[a_{c}[j]...e_{c}[j]][v_{c}[a_{c}[j]...e_{c}[j]]=D[j]]))",
    )
    ex(
        "gf",
        "g_{f}(i)=" + cases(
            "i=0:[]",
            r"h_{o}[\max(1,i)]>m_{c}:g_{b}(h_{l}[\max(1,i)])",
            r"g_{a}(h_{l}[\max(1,i)])",
        ),
    )
    # Route points are x * 10^5 + y in city metres.
    ex("Gk", r"G_{k}=10^{5}x_{k}+y_{k}")
    ex("ga", "g_{a}(i)=G_{k}[P_{c}[i]...P_{c}[i]+S_{c}[i]]")
    ex("gb", "g_{b}(i)=G_{k}[P_{c}[i]+S_{c}[i]...P_{c}[i]]")
    ex("j0", "j_{0}=j")
    for i in range(1, HOPS + 1):
        ex(f"q{i}", f"q_{{{i}}}=" + cases(f"h=4:p_{{f}}(j_{{{i - 1}}})", "0"))
        ex(f"j{i}", f"j_{{{i}}}=" + cases(f"q_{{{i}}}>0:T_{{c}}[q_{{{i}}}]", f"j_{{{i - 1}}}"))
    hops = ",".join(f"q_{{{i}}}" for i in range(1, HOPS + 1))
    ex("ql", rf"q_{{l}}=[{hops}]")
    ex("qk", "q_{k}=h_{l}[q_{l}[q_{l}>0]]")
    ex("qc", r"q_{c}=q_{k}[E_{c}[q_{k}]>0]")
    jn, qn = f"j_{{{HOPS}}}", f"q_{{{HOPS}}}"
    # Border junction where the walk leaves this cell, and the link it takes.
    ex("mb", rf"m_{{b}}=\max(1,\operatorname{{total}}(\left\{{B_{{c}}=c_{{u}}:\left\{{B_{{l}}={jn}:[1...{m}],0\right\}},0\right\}}))")
    ex("mx", "m_{x}=" + cases("O[X_{1}[m_{b}]]+Z_{1}[m_{b}]=O[m_{b}]:1", "2"))
    ex("xb", "x_{b}=" + cases("m_{x}=1:X_{1}[m_{b}]", "X_{2}[m_{b}]"))
    ex("xc", "x_{c}=" + cases("m_{x}=1:C_{1}[m_{b}]", "C_{2}[m_{b}]"))
    ex("xp", r"x_{p}=\operatorname{floor}(x_{c}/1000)")
    ex("xs", r"x_{s}=\operatorname{floor}(\operatorname{mod}(x_{c},1000)/2)")
    ex("xg", "x_{g}=" + cases(r"\operatorname{mod}(x_{c},2)=1:C_{g}[x_{p}...x_{p}+x_{s}]",
                              "C_{g}[x_{p}+x_{s}...x_{p}]"))

    ex(
        "Ra",
        "R_{a}=" + update(
            h=cases("s=g:6", "1"), k=0, j=1, l_0=0, O=r"f+O\cdot 0", R="[]", Q="[]",
        ).replace("l_0", "l_{0}")
        + r",c_{u}\to c_{s},D\to \left[\left\{i=l_{s}:0,f\right\}\operatorname{for}i=[1...n_{c}[c_{s}]]\right]"
        + r",s_{0}\to s,g_{0}\to g,b_{0}\to b",
    )
    # One number says what this tick does. The calculator recompiles whatever
    # mentions a changed value, so every formula appears once and a list is
    # only assigned on the ticks that change it.
    ex(
        "ev",
        "e_{v}=" + cases(
            "h=1:" + cases("c_{t}>0:10", "11"),
            "h=2:" + cases("c_{o}+c_{d}>0:20", "21"),
            "h=3:" + cases("c_{t}>0:30", r"D[j]\ge f:31", "32"),
            "h=4:" + cases(f"{qn}>0:40", "c_{u}=c_{s}:" + cases(f"{jn}=l_{{s}}:41", "42"), "42"),
            "0",
        ),
    )
    # The cell to open next, or 0.
    ex(
        "cn",
        "c_{n}=" + cases(
            "e_{v}=42:B_{c}[x_{b}]", "e_{v}=21:c_{g}",
            "e_{v}=11:" + cases("b=0:0", "c_{b}=c_{s}:0", "c_{b}"), "0",
        ),
    )
    ex(
        "Dx",
        "D_{x}=" + cases(
            r"c_{n}=0:" + cases(f"h=2:D_{{n}}", M),
            r"e_{v}=11:f+[1...n_{c}[\max(1,c_{n})]]\cdot 0",
            r"U_{o}(\max(1,c_{n}))",
        ),
    )
    ex("Ox", "O_{x}=" + cases(r"h=1:\left\{B_{c}=c_{s}:D[B_{l}],f\right\}", On))
    rows = ",".join(f"g_{{f}}(q_{{{i}}})" for i in range(1, HOPS + 1))
    ex("Rx", "R_{x}=" + cases(rf"h=4:\operatorname{{join}}(R,{rows},\left\{{e_{{v}}=42:x_{{g}},[]\right\}})", "[]"))
    ex("Qx", "Q_{x}=" + cases(r"h=4:\operatorname{join}(Q,10^{6}c_{u}+100P_{c}[q_{c}]+S_{c}[q_{c}])", "[]"))
    ex("hn", "h_{n}=" + cases("e_{v}=11:2", "e_{v}=21:3", "e_{v}=31:7", "e_{v}=32:4",
                              "e_{v}=41:6", "e_{v}=42:3", "h"))
    ex(
        "Ta",
        r"T_{a}=(h\to h_{n},k\to k+1,"
        r"\left\{h_{n}>5:r\to 0\right\},"
        r"\left\{c_{n}>0:c_{u}\to c_{n}\right\},"
        r"\left\{c_{n}+\left\{e_{v}=10:1,e_{v}=30:1,e_{v}=20:\left\{b>0:1,0\right\},0\right\}>0:D\to D_{x}\right\},"
        r"\left\{\left\{e_{v}=11:1,e_{v}=20:1,0\right\}=1:O\to O_{x}\right\},"
        r"\left\{h=4:(R\to R_{x},Q\to Q_{x})\right\},"
        r"\left\{\left\{e_{v}=21:1,h=4:1,0\right\}=1:j\to j_{n}\right\},"
        r"\left\{e_{v}=32:\left\{l_{0}=0:l_{0}\to D[j]\right\}\right\})",
    )
    ex("jn", "j_{n}=" + cases("e_{v}=21:l_{g}", "e_{v}=42:B_{l}[x_{b}]", jn))
    ex("A", "A=" + cases("p=0:R_{a}", r"k>9000:(h\to 7,r\to 0)", "T_{a}"))
    ex("dirty", "d_{0}=(s-s_{0})^2+(g-g_{0})^2+(b-b_{0})^2")
    ex("p", "p=" + cases("d_{0}>0:0", "h"))
