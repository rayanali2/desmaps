"""Frontier search kernel for the Toronto tile, emitted as Desmos expressions.

Unlike the Waterloo graph, which settles one junction per tick, this relaxes
every junction at once, `ROUNDS` hops per tick — the "frontier" kernel measured
in docs/expansion.md. Route reconstruction walks back through the converged
distance field, so no parent list is stored.

Per-junction incoming slots: U_i (predecessor), W_i (length), PE_i (packed
physical path id, directed edge id and detour flag). Every emitted list stays
under the 10,000 element limit.
"""

from runtime.compiler import cases, detours, update, vec

ROUNDS = 8


def emit(g, data, seg_ranges, path_arrays):
    """Search, trace and closure expressions on graph builder `g`.

    seg_ranges: per-chunk index expression ids I_{s1}, I_{s2}, ... for the
    route flag lists S_1, S_2, ... the trace marks while walking back.
    path_arrays: (a_latex, c_latex) giving the segment start and count of
    path p_{r}; the drawing module chunks them over the 10,000 limit.
    """
    nodes, edges = data["nodes"], data["edges"]
    n = len(nodes)
    ex = g.expr

    slots = [[] for _ in range(n)]
    for e in edges:
        slots[e["v"] - 1].append((e["u"], e["weight"], e["physical_id"], e["id"]))
    width = max(map(len, slots))
    flags = detours(edges)  # parallel to sorted physical ids
    for row in slots:
        row.extend([(1, 10**12, 0, 0)] * (width - len(row)))

    ex("n", f"n={n}")
    ex("f", "f=10^{12}")
    ex("I", "I=[1...n]")
    for i in range(width):
        j = i + 1
        ex(f"U{j}", f"U_{{{j}}}=" + vec(row[i][0] for row in slots))
        ex(f"W{j}", f"W_{{{j}}}=" + vec(row[i][1] for row in slots))
        # path * 10^6 + edge * 2 + detourable
        ex(
            f"PE{j}",
            f"P_{{{j}}}=" + vec(
                row[i][2] * 10**6 + row[i][3] * 2 + flags[row[i][2] - 1]
                if row[i][2] else 0
                for row in slots
            ),
        )
        ex(f"B{j}", f"B_{{{j}}}=\\operatorname{{floor}}(P_{{{j}}}/10^{{6}})")
        ex(
            f"w{j}",
            f"w_{{{j}}}=" + cases(f"b=0:W_{{{j}}}", f"B_{{{j}}}=b:f", f"W_{{{j}}}"),
        )

    terms = ",".join(f"d[U_{{{i}}}[i]]+w_{{{i}}}[i]" for i in range(1, width + 1))
    ex("F", rf"F(d)=\left[\min(d[i],{terms})\operatorname{{for}}i=I\right]")
    ex("M1", "M_{1}=F(D)")
    for i in range(2, ROUNDS + 1):
        ex(f"M{i}", f"M_{{{i}}}=F(M_{{{i - 1}}})")
    new = f"M_{{{ROUNDS}}}"
    # Junctions still improving that sit nearer than the goal. The frontier
    # has settled once none remain.
    ex(
        "live",
        r"c_{t}=\operatorname{total}("
        + cases(f"{new}<D:" + cases(f"{new}<{new}[g]:1", "0"), "0")
        + ")",
    )
    reset_flags = ",".join(
        f"S_{{{i + 1}}}\\to 0I_{{s{i + 1}}}" for i in range(len(seg_ranges))
    )
    ex(
        "R",
        "R="
        + update(
            h=cases("v=0:5", "s=g:3", "1"),
            k=0,
            j="g",
            Q="[0]",
            P="[0]",
            V="[0]",
            C="0I",
            D=cases("I=s:0", "f"),
        )
        + ","
        + reset_flags
        + r",s_{0}\to s,g_{0}\to g,b_{0}\to b",
    )
    ex(
        "T",
        "T="
        + cases(
            r"c_{t}>0:("
            + update(D=new, C=cases(f"{new}<D:1", "C"), k="k+1")
            + ")",
            r"D[g]\ge f:(h\to 4,r\to 0)",
            r"h\to 2",
        ),
    )
    # Trace: pick the incoming slot that produced the settled distance at j.
    near = ",".join(f"U_{{{i}}}[j]" for i in range(1, width + 1))
    cost = ",".join(f"D[U_{{{i}}}[j]]+w_{{{i}}}[j]" for i in range(1, width + 1))
    packed = ",".join(f"P_{{{i}}}[j]" for i in range(1, width + 1))
    ex("Nj", f"N_{{j}}=[{near}]")
    ex("Kj", f"K_{{j}}=[{cost}]")
    ex("Pk", f"P_{{k}}=[{packed}]")
    best = r"K_{j}=\min(K_{j})"
    ex("uprev", f"u_{{r}}=N_{{j}}[{best}][1]")
    ex("peprev", f"p_{{e}}=P_{{k}}[{best}][1]")
    ex("pprev", r"p_{r}=\operatorname{floor}(p_{e}/10^{6})")
    ex("eprev", r"e_{r}=\operatorname{floor}((p_{e}-p_{r}10^{6})/2)")
    ex("rprev", r"d_{r}=p_{e}-p_{r}10^{6}-2e_{r}")
    a_latex, c_latex = path_arrays
    ex("aseg", f"a_{{r}}={a_latex}")
    ex("cseg", f"c_{{r}}={c_latex}")
    marks = []
    for i in range(len(seg_ranges)):
        idx = f"I_{{s{i + 1}}}"
        off = "" if i == 0 else f"-{i}0000"
        marks.append(
            f"S_{{{i + 1}}}\\to "
            + cases(
                f"{idx}<a_{{r}}{off}:S_{{{i + 1}}}",
                f"{idx}<a_{{r}}+c_{{r}}{off}:1",
                f"S_{{{i + 1}}}",
            )
        )
    ex(
        "L",
        "L="
        + cases(
            r"\operatorname{length}(Q)>n:(h\to 5,r\to 0)",
            r"j=s:(h\to 3,r\to 0)",
            "("
            + update(
                j="u_{r}",
                Q=r"\operatorname{join}([e_{r}],Q)",
                P=r"\operatorname{join}([p_{r}],P)",
                V=r"\operatorname{join}([d_{r}],V)",
                k="k+1",
            )
            + ","
            + ",".join(marks)
            + ")",
        ),
    )
    return width
