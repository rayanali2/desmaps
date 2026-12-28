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

ROUNDS = 8
FAR = 10**9


def pick(name, index, count, body):
    """Choose list number `index` out of name_1 … name_count."""
    out = body(f"{name}_{{{count}}}")
    for i in range(count - 1, 0, -1):
        out = cases(f"{index}={i}:{body(f'{name}_{{{i}}}')}", out)
    return out


def tables(ex, city):
    """Packed lists plus the tables that say where each cell starts."""
    for name, key, tag in (("N", "nodes", "n"), ("H", "halves", "h"), ("G", "streams", "g")):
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
        ex(f"L{k}", f"L_{{{k}}}=" + vec(r[1] for r in rows))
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


def search(ex, m, spans):
    ex("f", f"f={FAR}")
    for v in "sg":
        ex("c" + v, rf"c_{{{v}}}=\operatorname{{total}}(\left\{{F_{{c}}<{v}:1,0\right\}})")
        ex("l" + v, f"l_{{{v}}}={v}-F_{{c}}[c_{{{v}}}]")
    ex("cb", r"c_{b}=\operatorname{floor}(b/10^{6})")
    ex("pb", r"p_{b}=\operatorname{floor}(\operatorname{mod}(b,10^{6})/100)")

    # The open cell.
    ex("Nc", "N_{c}=N_{f}(c_{u})")
    ex("Hc", "H_{c}=H_{f}(c_{u})")
    ex("Gc", "G_{c}=G_{f}(c_{u})")
    ex("ac", r"a_{c}=\operatorname{floor}(N_{c}/10^{10})")
    ex("ec", r"e_{c}=\operatorname{join}(a_{c}[2...],\operatorname{length}(H_{c})+1)-1")
    ex("Tc", r"T_{c}=\operatorname{mod}(H_{c},10^{3})")
    ex("Pc", r"P_{c}=\operatorname{mod}(\operatorname{floor}(H_{c}/10^{8}),10^{4})")
    ex("Sc", r"S_{c}=\operatorname{mod}(\operatorname{floor}(H_{c}/10^{12}),100)")
    ex("Ec", r"E_{c}=\operatorname{floor}(H_{c}/10^{14})")
    ex("w0", r"w_{0}=\operatorname{mod}(\operatorname{floor}(H_{c}/10^{3}),10^{5})")
    ex("wc", "w_{c}=" + cases("c_{b}=c_{u}:" + cases("P_{c}=p_{b}:f", "w_{0}"), "w_{0}"))
    ex("Ic", r"I_{c}=[1...\operatorname{length}(N_{c})]")
    # One hop for every junction of the open cell at once.
    ex("Fa", r"F_{a}(d,v)=\left[\min(d[i],\min(v[a_{c}[i]...e_{c}[i]]))\operatorname{for}i=I_{c}\right]")
    ex("Fd", "F_{d}(d)=F_{a}(d,d[T_{c}]+w_{c})")
    ex("M1", "M_{1}=F_{d}(D)")
    for i in range(2, ROUNDS + 1):
        ex(f"M{i}", f"M_{{{i}}}=F_{{d}}(M_{{{i - 1}}})")
    M = f"M_{{{ROUNDS}}}"
    ex("ct", rf"c_{{t}}=\operatorname{{total}}(\left\{{{M}<D:1,0\right\}})")

    # A cell opens knowing the distance to its borders, and zero at the start.
    ex("Ob", "O_{b}(c)=O[A_{b}[c]...B_{b}[c]]")
    ex("Lb", "L_{b}(c)=B_{l}[A_{b}[c]...B_{b}[c]]")
    ex(
        "U",
        r"U(c,o,l)=\left[\min(\operatorname{join}(f,"
        + cases("c=c_{s}:" + cases("i=l_{s}:0", "f"), "f")
        + r",o[l=i]))\operatorname{for}i=[1...n_{c}[c]]\right]",
    )
    ex("Uo", "U_{o}(c)=U(c,O_{b}(c),L_{b}(c))")

    # Border network: shortcuts inside cells and links between them.
    parts = []
    for i, (lo, hi) in enumerate(spans, 1):
        ex(
            f"Va{i}",
            rf"V_{{a{i}}}(o,v)=\left[\min(o[i],o[X_{{1}}[i]]+L_{{1}}[i],o[X_{{2}}[i]]+L_{{2}}[i],"
            + cases("B_{c}[i]=c_{b}:f", r"\min(v[a_{j}[i]...e_{j}[i]])")
            + rf")\operatorname{{for}}i=[{lo}...{hi}]\right]",
        )
        parts.append(f"V_{{a{i}}}(o,o[T_{{j{i}}}]+w_{{j{i}}})")
    ex("V", r"V(o)=\operatorname{join}(" + ",".join(parts) + ")")
    # With a closed path, its cell is searched link by link alongside.
    ex("Db", "D_{b}=" + cases("B_{c}=c_{u}:D[B_{l}]", "f"))
    ex("O0", "O_{0}=" + cases("h=2:" + cases("b>0:" + cases("D_{b}<O:D_{b}", "O"), "O"), "O"))
    for i in range(1, ROUNDS + 1):
        ex(f"O{i}", f"O_{{{i}}}=" + cases(f"h=2:V(O_{{{i - 1}}})", "O"))
    On = f"O_{{{ROUNDS}}}"
    ex("co", rf"c_{{o}}=\operatorname{{total}}(\left\{{{On}<O:1,0\right\}})")
    ex("Du", "D_{u}=" + cases("h=2:" + cases("b>0:U_{o}(c_{u})", "D"), "D"))
    ex("Dn", "D_{n}=" + cases(f"D_{{u}}<{M}:D_{{u}}", M))
    ex("cd", r"c_{d}=" + cases(r"b>0:\operatorname{total}(\left\{D_{n}<D:1,0\right\})", "0"))

    # Walk back: the link whose far end explains this junction's distance.
    ex("vc", "v_{c}=D[T_{c}]+w_{c}")
    ex(
        "pf",
        r"p_{f}(j)=\max(\operatorname{join}(0,[a_{c}[j]...e_{c}[j]][v_{c}[a_{c}[j]...e_{c}[j]]=D[j]]))",
    )
    ex(
        "gf",
        "g_{f}(i)=" + cases(
            "i=0:[]",
            r"\operatorname{mod}(E_{c}[\max(1,i)],2)=1:G_{c}[P_{c}[\max(1,i)]...P_{c}[\max(1,i)]+S_{c}[\max(1,i)]]",
            r"G_{c}[P_{c}[\max(1,i)]+S_{c}[\max(1,i)]...P_{c}[\max(1,i)]]",
        ),
    )
    ex("j0", "j_{0}=j")
    for i in range(1, ROUNDS + 1):
        ex(f"q{i}", f"q_{{{i}}}=p_{{f}}(j_{{{i - 1}}})")
        ex(f"j{i}", f"j_{{{i}}}=" + cases(f"q_{{{i}}}>0:T_{{c}}[q_{{{i}}}]", f"j_{{{i - 1}}}"))
    hops = ",".join(f"q_{{{i}}}" for i in range(1, ROUNDS + 1))
    ex("ql", rf"q_{{l}}=[{hops}]")
    ex("qk", "q_{k}=q_{l}[q_{l}>0]")
    ex("qc", r"q_{c}=q_{k}[E_{c}[q_{k}]>1]")
    jn, qn = f"j_{{{ROUNDS}}}", f"q_{{{ROUNDS}}}"
    # Border junction where the walk leaves this cell, and the link it takes.
    ex("mb", rf"m_{{b}}=\max(1,\operatorname{{total}}(\left\{{B_{{c}}=c_{{u}}:\left\{{B_{{l}}={jn}:[1...{m}],0\right\}},0\right\}}))")
    ex("mx", "m_{x}=" + cases("O[X_{1}[m_{b}]]+L_{1}[m_{b}]=O[m_{b}]:1", "2"))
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
    ex(
        "Ta",
        "T_{a}=" + cases(
            rf"c_{{t}}>0:D\to {M}",
            r"(O\to \left\{B_{c}=c_{s}:D[B_{l}],f\right\},h\to 2,"
            + cases(r"b>0:" + cases("c_{b}=c_{s}:k\\to k+1",
                                    r"(c_{u}\to c_{b},D\to f+[1...n_{c}[\max(1,c_{b})]]\cdot 0,k\to k+1)"),
                    r"k\to k+1")
            + ")",
        ),
    )
    ex(
        "Tb",
        "T_{b}=" + cases(
            rf"c_{{o}}+c_{{d}}>0:(O\to {On},\left\{{b>0:D\to D_{{n}}\right\}},k\to k+1)",
            r"(c_{u}\to c_{g},D\to U_{o}(c_{g}),j\to l_{g},h\to 3)",
        ),
    )
    ex(
        "Tc3",
        "T_{e}=" + cases(
            rf"c_{{t}}>0:D\to {M}",
            r"D[j]\ge f:(h\to 7,r\to 0)",
            r"(h\to 4,\left\{l_{0}=0:l_{0}\to D[j]\right\})",
        ),
    )
    rows = ",".join(f"g_{{f}}(q_{{{i}}})" for i in range(1, ROUNDS + 1))
    log = r"Q\to \operatorname{join}(Q,10^{6}c_{u}+100P_{c}[q_{c}]+S_{c}[q_{c}])"
    ex(
        "Td",
        "T_{d}=" + cases(
            rf"{qn}>0:(R\to \operatorname{{join}}(R,{rows}),{log},j\to {jn},k\to k+1)",
            rf"c_{{u}}=c_{{s}}:" + cases(
                rf"{jn}=l_{{s}}:(R\to \operatorname{{join}}(R,{rows}),{log},h\to 6,r\to 0)", "X_{a}"),
            "X_{a}",
        ),
    )
    ex(
        "Xa",
        rf"X_{{a}}=(R\to \operatorname{{join}}(R,{rows},x_{{g}}),{log},"
        r"c_{u}\to B_{c}[x_{b}],j\to B_{l}[x_{b}],D\to U_{o}(B_{c}[x_{b}]),h\to 3,k\to k+1)",
    )
    ex("A", "A=" + cases("p=0:R_{a}", r"k>4000:(h\to 7,r\to 0)",
                         "h=1:T_{a}", "h=2:T_{b}", "h=3:T_{e}", "h=4:T_{d}"))
    ex("dirty", "d_{0}=(s-s_{0})^2+(g-g_{0})^2+(b-b_{0})^2")
    ex("p", "p=" + cases("d_{0}>0:0", "h"))
