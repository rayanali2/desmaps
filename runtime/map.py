"""Map and controls drawn entirely in the graph paper coordinate system."""

from .compiler import cases, num, vec

INK, SUB, BLUE = "#142F49", "#446079", "#1559F7"
MINT, RED, CYAN = "#00855D", "#E04335", "#007F9B"


def click(action, description):
    return (
        dict(clickableInfo=dict(enabled=True, latex=action, description=description))
        if action
        else {}
    )


def draw(g, data, context, block):
    g.viewport = (0, 1000, 0, 860)
    ex = g.expr
    real = not data["metadata"]["synthetic"]
    paths = {}
    for edge in data["edges"]:
        paths.setdefault(edge["physical_id"], edge["geometry"])
    nodes = data["nodes"]
    pts = [p for line in paths.values() for p in line] + [(n["x"], n["y"]) for n in nodes]
    xl, yl = map(min, zip(*pts))
    xr, yr = map(max, zip(*pts))
    scale = min(760 / max(xr - xl, 1), 488 / max(yr - yl, 1))
    dx, dy = 500 - scale * (xr + xl) / 2, 431 - scale * (yr + yl) / 2

    def project(x, y):
        return round(dx + x * scale, 4), round(dy + y * scale, 4)

    def polygon(key, points, color, action=None, description="", outline=0):
        coords = ",".join("(" + num(x) + "," + num(y) + ")" for x, y in points)
        ex(
            key,
            r"\operatorname{polygon}(" + coords + ")",
            color,
            fill=True,
            fillOpacity="1",
            lines=bool(outline),
            lineWidth=str(outline or 1),
            lineOpacity="1",
            **click(action, description),
        )

    def box(key, x, y, w, h, color, action=None, description="", radius=0):
        corners = []
        for sx, sy in [(-1, 1), (1, 1), (1, -1), (-1, -1)]:
            a, b = x + sx * w / 2, y + sy * h / 2
            r = radius
            points = [(a - sx * r, b), (a - sx * 0.3 * r, b - sy * 0.3 * r), (a, b - sy * r)]
            corners.extend(points if sx * sy > 0 else points[::-1])
        polygon(key, corners, color, action, description)

    def label(key, x, y, text, color=INK, size=1, cond="", action=None):
        ex(
            key,
            f"({x},{y})" + (cases(cond) if cond else ""),
            color,
            hidden=True,
            showLabel=True,
            label=text,
            labelSize=str(size),
            suppressTextOutline=True,
            **click(action, text),
        )

    g.folder("campus", "Map   /   buildings and path segments")
    box("ground", 500, 430, 920, 612, "#ECF4EF", radius=20)
    for i, line in enumerate((context or {}).get("buildings", [])):
        polygon("building" + str(i), [project(*p) for p in line], "#D3DFE4", outline=1)
    segments = [
        (*project(*a), *project(*b), pid)
        for pid, line in paths.items()
        for a, b in zip(line, line[1:])
    ]
    for key, values in zip(["X_{a}", "Y_{a}", "X_{b}", "Y_{b}", "B_{s}"], zip(*segments)):
        ex("seg" + key[0] + key[3], key + "=" + vec(values))
    for key, axis in [("X", 0), ("Y", 1)]:
        ex("pos" + key, key + "_{m}=" + vec(project(i["x"], i["y"])[axis] for i in nodes))

    def lines(key, color, width, select=""):
        def point(s):
            return "(" + ",".join(k + "_{" + s + "}" + select for k in "XY") + ")"

        ex(
            key,
            point("a") + "(1-t)+" + point("b") + "t",
            color,
            lineWidth=str(width),
            lineOpacity="1",
            parametricDomain={"min": "0", "max": "1"},
        )

    lines("border", "#8CA4B4", 5.2)
    lines("roads", "#FFFFFF", 2.8)
    g.folder("overlays", "Map   /   visited nodes and live route")
    ex(
        "visited",
        "(X_{m}[C=1],Y_{m}[C=1])" + cases("0<p<5"),
        CYAN,
        pointSize="6.3",
        pointOpacity="0.84",
    )
    ex("current", "(X_{m}[u],Y_{m}[u])" + cases("p=1"), "#E18A0B", pointSize="15", pointOpacity="1")
    ex("active", "B_{r}=" + cases("p=2:H[B_{s}]", "p=3:H[B_{s}]", "0B_{s}"))
    lines("closure", RED, 7, "[B_{s}=b]")
    lines("halo", "#FFFFFF", 10, "[B_{r}=1]")
    lines("route", BLUE, 6.4, "[B_{r}=1]")
    if real:
        box("scale", 133, 162, 100 * scale, 2.5, SUB)
        label("scaleunits", 133, 179, "100 m", SUB, 0.74)
        polygon("northarrow", [(918, 703), (909, 676), (918, 682), (927, 676)], INK)
        label("north", 918, 663, "N", INK, 0.85)
    g.folder("landmarks", "Places   /   click to choose endpoints")
    ex("select", r"F_{p}(i)=(Z,a\to 1-a," + cases(r"a=0:s\to i", r"g\to i") + ")")
    for lm in data["landmarks"]:
        i = lm["node"]
        name = lm["short"]
        point = f"(X_{{m}}[{i}],Y_{{m}}[{i}])"
        action = "F_{p}(" + str(i) + ")"
        ex(
            "pin" + str(i),
            point,
            INK,
            pointSize="11",
            pointOpacity="1",
            showLabel=True,
            label=name,
            labelSize="1",
            labelOrientation="above",
            **click(action, lm["name"]),
        )
    for key, color, size in [("s", MINT, 21), ("g", RED, 17)]:
        point = f"(X_{{m}}[{key}],Y_{{m}}[{key}])"
        action = "F_{p}(" + key + ")"
        ex(
            "ring" + key,
            point,
            "#FFFFFF",
            pointSize=str(size + 6),
            pointOpacity="1",
            **click(action, "Select " + key),
        )
        ex(
            "pin" + key,
            point,
            color,
            pointSize=str(size),
            pointOpacity="1",
            **click(action, "Select " + key),
        )

    g.folder("controls", "Controls   /   buttons and live readouts")
    label("wordmark", 164, 803, "DesMaps", INK, 1.85)
    label(
        "subhead",
        164,
        768,
        "WATERLOO   /   CAMPUS WALKS" if real else "SYNTHETIC   /   TEST GRAPH",
        SUB,
        0.79,
    )
    ex(
        "icon",
        "[(55,791),(66,810),(79,794),(90,813)]",
        BLUE,
        lines=True,
        points=False,
        lineWidth="4",
        lineOpacity="1",
    )
    ex("iconstart", "(55,791)", MINT, pointSize="10", pointOpacity="1")
    ex("iconend", "(90,813)", RED, pointSize="10", pointOpacity="1")

    def button(key, x, w, text, action, fill="#E9EFF6", ink=INK):
        box(key, x, 788, w, 48, fill, action, text if type(text) == str else text[0][0], 11)
        for i, (title, cond) in enumerate([(text, "")] if type(text) == str else text):
            label(key + "lbl" + str(i), x, 788, title, ink, 1, cond, action)

    button("goBtn", 360, 110, [("Run", "r=0"), ("Pause", "r=1")], "G", "#D4E5FF", BLUE)
    button("stepBtn", 469, 88, "Step", "S")
    button("resetBtn", 566, 88, "Reset", r"(Z,a\to 0)")
    button("modeBtn", 688, 132, [("Dijkstra", "m=0"), ("A*", "m=1")], r"(Z,m\to 1-m)")
    button(
        "blockBtn",
        851,
        172,
        [("Block path", "b=0"), ("Reopen path", "b>0")],
        r"(Z,b\to " + cases("b=0:" + str(block), "0") + ")",
        "#FBE8E2",
        "#AE3926",
    )
    for i, (text, color) in enumerate(
        [
            ("Ready", INK),
            ("Searching", CYAN),
            ("Tracing route", BLUE),
            ("Route found", BLUE),
            ("No route", RED),
            ("Check inputs", RED),
        ]
    ):
        label("status" + str(i), 135, 86, text, color, 1.28, "p=" + str(i))
    label("dist", 390, 86, "$" + "{l_d} m    ·    $" + "{l_m} min", INK, 1.26, "p=3")
    label("count", 390, 86, "$" + "{c} explored    ·    $" + "{k} steps", SUB, 1.03, "0<p<3")
    label("tip", 390, 86, "Select two pins or run preset", SUB, 0.95, "p=0")
    box("pickback", 678, 85, 204, 42, "#F0F5F8", r"a\to 1-a", "Toggle origin or destination", 11)
    box(
        "swapback",
        867,
        85,
        142,
        42,
        "#E9EFF6",
        r"(Z,s\to g,g\to s,a\to 0)",
        "Swap start and destination",
        11,
    )
    label("pickOrigin", 678, 85, "●  Pick origin", MINT, 1, "a=0", r"a\to 1")
    label("pickGoal", 678, 85, "●  Pick destination", RED, 1, "a=1", r"a\to 0")
    label("swap", 867, 85, "⇄  Swap", BLUE, 1, "", r"(Z,s\to g,g\to s,a\to 0)")
    label(
        "maplegend",
        233,
        40,
        "Blue route    /    Teal explored    /    Walk speed 1.3 m/s",
        SUB,
        0.75,
    )
    label(
        "credit",
        740,
        40,
        "© OpenStreetMap contributors   ·   openstreetmap.org/copyright"
        if real
        else "Synthetic demonstration network",
        SUB,
        0.75,
    )
