"""Map and controls drawn entirely in the graph paper coordinate system.

The sheet is 1000 by 860 units. Text, points and strokes scale with the paper
through w_{u}, so the framing is the same at every desktop size.
"""

import math

from .compiler import cases, num, vec

INK, SUB, LINE = "#142F49", "#4A6377", "#C9D5DB"
WHITE, TRACK, GROUND = "#FFFFFF", "#E8EEF1", "#EDF3EE"
BLUE, BLUE_TINT, PALE = "#1559F7", "#DFE9FF", "#5F8FF5"
RED, RED_TINT, GOLD = "#C8321F", "#FBE6E1", "#E8960C"
START, END = "#007A55", "#9C1F74"

# Everyday names that fit the trip bar. The Places folder keeps the full names.
NAMES = {
    "DC": "Davis Centre",
    "RCH": "Coutts Lecture Hall",
    "NH": "Needles Hall",
    "EIT": "Environment & IT",
    "QNC": "Quantum Nano Centre",
}


def click(action, description):
    return (
        dict(clickableInfo=dict(enabled=True, latex=action, description=description))
        if action
        else {}
    )


def when(*conditions):
    return "".join(cases(c) for c in conditions)


def scaled(size):
    return num(size) + "w_{u}"


def midpoint(line):
    """Halfway along a polyline, measured by length."""
    left = sum(map(math.dist, line, line[1:])) / 2
    for a, b in zip(line, line[1:]):
        d = math.dist(a, b)
        if d and left <= d:
            return tuple(p + (q - p) * left / d for p, q in zip(a, b))
        left -= d
    return tuple(line[-1])


def draw(g, data, context, block):
    g.viewport = (0, 1000, 0, 860)
    ex = g.expr
    real = not data["metadata"]["synthetic"]
    paths = {}
    for edge in data["edges"]:
        paths.setdefault(edge["physical_id"], edge["geometry"])
    nodes, landmarks = data["nodes"], data["landmarks"]
    pts = [p for line in paths.values() for p in line] + [(n["x"], n["y"]) for n in nodes]
    xl, yl = map(min, zip(*pts))
    xr, yr = map(max, zip(*pts))
    scale = min(760 / max(xr - xl, 1), 496 / max(yr - yl, 1))
    dx, dy = 490 - scale * (xr + xl) / 2, 446 - scale * (yr + yl) / 2

    def project(x, y):
        return round(dx + x * scale, 4), round(dy + y * scale, 4)

    def polygon(key, points, color, action=None, description="", cond=(), outline=""):
        coords = ",".join("(" + num(x) + "," + num(y) + ")" for x, y in points)
        ex(
            key,
            r"\operatorname{polygon}(" + coords + ")" + when(*cond),
            color,
            fill=True,
            fillOpacity="1",
            lines=bool(outline),
            lineWidth=outline or "1",
            lineOpacity="1",
            **click(action, description),
        )

    def box(key, x, y, w, h, color, action=None, description="", radius=0, **opts):
        corners = []
        for sx, sy, turn in [(1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)]:
            a, b = x + sx * (w / 2 - radius), y + sy * (h / 2 - radius)
            for step in range(5 if radius else 1):
                t = math.radians(turn + 22.5 * step)
                corners.append(
                    (round(a + radius * math.cos(t), 3), round(b + radius * math.sin(t), 3))
                )
        polygon(key, corners, color, action, description, **opts)

    def label(key, x, y, text, color=INK, size=1, cond=(), action=None, side="default"):
        ex(
            key,
            f"({x},{y})" + when(*cond),
            color,
            hidden=True,
            showLabel=True,
            label=text,
            labelSize=scaled(size),
            labelOrientation=side,
            suppressTextOutline=True,
            **click(action, text),
        )

    def dot(key, point, color, size, cond=(), action=None, description="", **opts):
        ex(
            key,
            point + when(*cond),
            color,
            pointSize=scaled(size),
            pointOpacity="1",
            **click(action, description),
            **opts,
        )

    g.folder("campus", "Map   /   buildings and path segments")
    ex("unit", r"w_{u}=\min(\operatorname{width}/1000,\operatorname{height}/860)")
    box("ground", 500, 450, 3000, 620, GROUND)
    for i, line in enumerate((context or {}).get("buildings", [])):
        polygon("building" + str(i), [project(*p) for p in line], "#D5DFE2")
    segments = [
        (*project(*a), *project(*b), pid)
        for pid, line in paths.items()
        for a, b in zip(line, line[1:])
    ]
    for key, values in zip(["X_{a}", "Y_{a}", "X_{b}", "Y_{b}", "B_{s}"], zip(*segments)):
        ex("seg" + key[0] + key[3], key + "=" + vec(values))
    middles = [project(*midpoint(paths[pid])) for pid in sorted(paths)]
    for i, axis in enumerate("XY"):
        ex("pos" + axis, axis + "_{m}=" + vec(project(n["x"], n["y"])[i] for n in nodes))
        ex("mid" + axis, axis + "_{c}=" + vec(m[i] for m in middles))

    def lines(key, color, width, select="", **opts):
        def point(s):
            return "(" + ",".join(k + "_{" + s + "}" + select for k in "XY") + ")"

        ex(
            key,
            point("a") + "(1-t)+" + point("b") + "t",
            color,
            lineWidth=scaled(width),
            lineOpacity="1",
            parametricDomain={"min": "0", "max": "1"},
            **opts,
        )

    lines("roads", "#9FB2BC", 3)
    g.folder("overlays", "Map   /   visited nodes and live route")
    ex("previous", "B_{o}=" + cases("o=1:o_{h}[B_{s}]", "0B_{s}"))
    lines("openroute", "#7B9BE0", 4, "[B_{o}=1]")
    dot("visited", "(X_{m}[C=1],Y_{m}[C=1])", PALE, 7, ["0<p<5"])
    ex("active", "B_{r}=" + cases("p=2:H[B_{s}]", "p=3:H[B_{s}]", "0B_{s}"))
    lines("halo", WHITE, 12, "[B_{r}=1]")
    lines("route", BLUE, 7.5, "[B_{r}=1]")
    lines("closure", RED, 8, "[B_{s}=b]")
    dot("current", "(X_{m}[u],Y_{m}[u])", GOLD, 17, ["p=1"])
    if real:
        box("scale", 40 + 50 * scale, 170, 100 * scale, 2.5, SUB)
        label("scaleunits", 40 + 50 * scale, 184, "100 m", SUB, 0.75)
        polygon("northarrow", [(918, 728), (909, 701), (918, 707), (927, 701)], INK)
        label("north", 918, 688, "N", INK, 0.85)

    g.folder("landmarks", "Places   /   click to choose endpoints")
    ex("select", r"F_{p}(i)=(Z,a\to 1-a," + cases(r"a=0:s\to i", r"g\to i") + ")")
    ex("pinnodes", "L_{n}=" + vec(lm["node"] for lm in landmarks))
    dot("pinrings", "(X_{m}[L_{n}],Y_{m}[L_{n}])", INK, 15)
    for lm in landmarks:
        i = lm["node"]
        x, y = f"X_{{m}}[{i}]", f"Y_{{m}}[{i}]"
        action = f"F_{{p}}({i})"
        dot("pin" + str(i), f"({x},{y})", WHITE, 9, (), action, lm["name"])
        lift = cases(f"s={i}:26", f"g={i}:26", "18")
        ex(
            "name" + str(i),
            f"({x},{y}+{lift})",
            INK,
            hidden=True,
            showLabel=True,
            label=lm["short"],
            labelSize=scaled(1),
            **click(action, lm["name"]),
        )

    # The closure is chosen, shown and undone on the map as well as in the footer.
    offer = ["n_{x}=1", "b=0"]
    for key, at, cond, ring, fill, mark, text in [
        ("offer", "q", offer, RED, WHITE, RED, "Block here"),
        ("closed", "b", ["b>0"], WHITE, RED, WHITE, "Closed"),
    ]:
        point = f"(X_{{c}}[{at}],Y_{{c}}[{at}])"
        description = "Block this path" if key == "offer" else "Reopen this path"
        dot(key + "ring", point, ring, 24, cond, "M", description)
        dot(key + "dot", point, fill, 19, cond, "M", description)
        x, y = f"X_{{c}}[{at}]", f"Y_{{c}}[{at}]"
        label(key + "mark", x, y, "✕", mark, 0.8, cond, "M")
        ex(
            key + "text",
            f"({x},{y}-23)" + when(*cond),
            RED,
            hidden=True,
            showLabel=True,
            label=text,
            labelSize=scaled(0.9),
            **click("M", description),
        )
    for key, letter, color in [("s", "A", START), ("g", "B", END)]:
        x, y = f"X_{{m}}[{key}]", f"Y_{{m}}[{key}]"
        action = "F_{p}(" + key + ")"
        dot("ring" + key, f"({x},{y})", WHITE, 32, (), action, "Select " + letter)
        dot("pin" + key, f"({x},{y})", color, 26, (), action, "Select " + letter)
        label("letter" + key, x, y, letter, WHITE, 0.95, ["(s-g)^2>0"], action)
    # Both endpoints occupy one node. Draw one caption over the upper pin.
    label("samepin", "X_{m}[s]", "Y_{m}[s]", "A/B", WHITE, 0.68, ["s=g"], "F_{p}(s)")

    g.folder("trip", "Trip   /   choose A and B")
    box("header", 500, 1152, 3000, 800, WHITE)
    box("headerline", 500, 752, 3000, 1.2, LINE)
    ex(
        "icon",
        "[(43,797),(53,814),(65,799),(75,816)]",
        BLUE,
        lines=True,
        points=False,
        lineWidth=scaled(4),
        lineOpacity="1",
    )
    dot("iconstart", "(43,797)", START, 10)
    dot("iconend", "(75,816)", END, 10)
    label("wordmark", 84, 815, "DesMaps", INK, 1.5, side="right")
    label(
        "subhead",
        84,
        790,
        "Waterloo campus walks" if real else "Synthetic test graph",
        SUB,
        0.8,
        side="right",
    )
    box("track", 609, 806, 654, 64, TRACK, radius=14)
    for key, value, x, letter, caption, color in [
        ("s", 0, 431, "A", "Start", START),
        ("g", 1, 787, "B", "End", END),
    ]:
        action = r"a\to " + str(value)
        on = f"a={value}"
        off = f"a={1 - value}"
        description = "Choose the " + caption.lower() + " next"
        box("tab" + key, x, 806, 290, 54, TRACK, action, description, 10)
        box(
            "tabon" + key,
            x,
            806,
            290,
            54,
            WHITE,
            action,
            description,
            10,
            cond=[on],
        )
        # A separate stroke keeps the active fill white.
        box("tabbar" + key, x, 782, 262, 3.5, color, action, description, 1.7, cond=[on])
        dot("badge" + key, f"({x - 119},808)", color, 28, (), action, description)
        label("badgeletter" + key, x - 119, 808, letter, WHITE, 1, (), action)
        label(
            "caption" + key, x - 100, 820, caption + "  ·  click a pin", color, 0.78, [on], action,
            "right",
        )
        label("captionoff" + key, x - 100, 820, caption, SUB, 0.78, [off], action, "right")
        for lm in landmarks:
            text = f"{lm['short']}  ·  {NAMES.get(lm['short'], lm['name'])}" if real else lm["name"]
            cond = [f"{key}={lm['node']}"]
            label(f"trip{key}{lm['node']}", x - 100, 799, text, INK, 0.98, cond, action, "right")
        other = [rf"\operatorname{{total}}(\left\{{L_{{n}}={key}:1,0\right\}})=0"]
        label("tripother" + key, x - 100, 799, "Path node ${" + key + "}", INK, 0.98, other, action,
              "right")
    swap = r"(Z,s\to g,g\to s,a\to 0)"
    dot("swapBtn", "(609,806)", WHITE, 40, (), swap, "Swap A and B")
    label("swap", 609, 806, "⇄", INK, 1.25, (), swap)

    g.folder("controls", "Controls   /   buttons and live readouts")
    box("footer", 500, -252, 3000, 800, WHITE)
    box("footerline", 500, 148, 3000, 1.2, LINE)

    def button(key, x, y, w, h, fills, texts, action, size=1.0, radius=12):
        name = texts[0][0]
        for i, (color, cond) in enumerate(fills):
            suffix = "on" * i
            box(key + suffix, x, y, w, h, color, action, name, radius, cond=cond)
        for i, (text, color, cond) in enumerate(texts):
            label(key + "lbl" + str(i), x, y, text, color, size, cond, action)

    button(
        "goBtn",
        681,
        102,
        150,
        56,
        [(BLUE_TINT, []), (BLUE, ["p<3"])],
        [
            ("Run", WHITE, ["p=0", "b=0", "r=0"]),
            ("Reroute", WHITE, ["p=0", "b>0", "r=0"]),
            ("Pause", WHITE, ["p<3", "r=1"]),
            ("Resume", WHITE, ["0<p<3", "r=0"]),
            ("Run again", BLUE, ["p>2"]),
        ],
        "G",
        1.15,
    )
    button(
        "blockBtn",
        851,
        102,
        170,
        56,
        [(TRACK, []), (RED_TINT, ["b>0"]), (RED, ["n_{x}=1"])],
        [
            ("Block path", SUB, ["b=0", "n_{x}=0"]),
            ("Block path", WHITE, ["b=0", "n_{x}=1"]),
            ("Reopen path", RED, ["b>0", "n_{x}=0"]),
            ("Reopen path", WHITE, ["b>0", "n_{x}=1"]),
        ],
        "M",
        1.15,
    )
    box("modetrack", 125, 36, 170, 36, TRACK, radius=10)
    for key, x, w, text, value in [("astar", 73, 60, "A*", 1), ("dijkstra", 156, 102, "Dijkstra", 0)]:
        button(
            key + "Btn",
            x,
            36,
            w,
            30,
            [(TRACK, []), (WHITE, [f"m={value}"])],
            [(text, SUB, [f"m={1 - value}"]), (text, INK, [f"m={value}"])],
            rf"(Z,m\to {value})",
            0.9,
            8,
        )
    button("stepBtn", 252, 36, 68, 36, [(TRACK, [])], [("Step", SUB, [])], "S", 0.9, 10)
    button("resetBtn", 330, 36, 72, 36, [(TRACK, [])], [("Reset", SUB, [])], r"(Z,a\to 0)", 0.9, 10)

    for i, (cond, title, color, detail) in enumerate(
        [
            (["p=0", "a=1"], "Choose the end", INK, "Click a pin on the map to place B"),
            (["p=0", "a=0", "b=0"], "Ready", INK, "Press Run, or click a pin to move A"),
            (["p=0", "a=0", "b>0"], "Path closed", RED, "Press Reroute to find a way around it"),
            (["p=1", "r=1"], "Searching", INK, "$" + "{c} junctions explored"),
            (["p=1", "r=0"], "Paused", INK, "$" + "{c} junctions explored, $" + "{k} steps"),
            (["p=2"], "Tracing the route", INK, "Following the shortest path back to A"),
            (["p=4", "b=0"], "No route", RED, "These two places are not connected"),
            (["p=4", "b>0"], "No route", RED, "The closure cuts off every way through"),
            (["p=5"], "Check inputs", RED, "Use whole numbers inside each slider range"),
        ]
    ):
        label("status" + str(i), 36, 114, title, color, 1.5, cond, side="right")
        label("detail" + str(i), 36, 84, detail, SUB, 0.92, cond, side="right")
    label("dist", 36, 114, "$" + "{l_d} m  ·  $" + "{l_m} min", BLUE, 1.6, ["p=3"], side="right")
    for i, (cond, detail) in enumerate(
        [
            (["b=0", "s=g"], "A and B are the same place"),
            (["b=0", "n_{x}=1"], "Shortest walk. Now block a path on it."),
            (["b>0", "o=1"], "$" + "{o_d} m longer than the open route"),
            (["b>0", "o=0"], "Shortest walk with one path closed"),
        ]
    ):
        label("result" + str(i), 36, 84, detail, SUB, 0.92, ["p=3", *cond], side="right")
    label(
        "credit",
        940,
        36,
        "© OpenStreetMap contributors  ·  openstreetmap.org/copyright"
        if real
        else "Synthetic demonstration network",
        SUB,
        0.75,
        side="left",
    )
