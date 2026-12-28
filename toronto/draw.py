"""Map and controls for the Toronto tile.

The map is drawn in real metres centred on the tile and the viewport is
unlocked with square axes, so visitors pan and zoom without squashing. The
sheet is sized so the whole tile plus the header and footer bands stay
visible at the widest usual paper aspect (list closed ~1.7); at narrower
aspects the tile is framed by blank paper instead of being cut.

The sheet mirrors the Waterloo layout: a white header band with the trip
bar, the map in the middle, a white footer band with status and buttons,
and the scale bar on the map itself.

In-graph zoom: z scales the drawn map around the tile centre, and the detail
tier d_{tl} thins streets and labels as z drops — the study found no way for
formulas to read the calculator's own zoom, so the -/+ buttons both rescale
the map and change the level of detail. Native pinch and wheel zoom still
work on top; they only magnify.
"""

import math

from runtime.compiler import cases, num, vec
from runtime.map import (BLUE, BLUE_TINT, END, GOLD, INK, LINE, PALE, RED,
                         RED_TINT, START, SUB, TRACK, WHITE, click, when)

WATER, PARK, BLOCK, GROUND = "#C3DCEC", "#D8E7D0", "#D5DFE2", "#F4F6F4"
MAJORC, STREETC, PATHC, RAILC = "#9AA9B4", "#C3CFD6", "#DCE6DC", "#B9C2C8"

ASPECT = 1.7  # widest paper aspect the default view is laid out for

def sheet(hx, hy):
    """Layout numbers for a tile `hx` by `hy` metres, centred on 0."""
    m = 100  # margin between the tile edge and the ground frame; the solid
    # header and footer bands fill that margin, so no map content is hidden
    fw, fh = hx + m, hy + m
    half_w = math.ceil(ASPECT * (fh + 20) / 10) * 10  # sheet half-width
    return dict(
        half_w=half_w, frame_w=fw, frame_h=fh, tile_w=hx, tile_h=hy,
        head_y=(fh + hy) / 2, foot_y=-(fh + hy) / 2,
        seg_chunks=0, paths=0, preset_block=0,
    )


def scaled(size):
    return num(size) + "w_{u}"


def zm(x):
    """z-scaled literal coordinate (literal·var is unambiguous in LaTeX)."""
    return num(x) + "z"


def midpoint(line):
    left = sum(map(math.dist, line, line[1:])) / 2
    for a, b in zip(line, line[1:]):
        d = math.dist(a, b)
        if d and left <= d:
            return tuple(p + (q - p) * left / d for p, q in zip(a, b))
        left -= d
    return tuple(line[-1])


def chunks(seq, n=10000):
    seq = list(seq)
    return [seq[i : i + n] for i in range(0, len(seq), n)] or [[]]


def chunked_lookup(name, size, idx):
    """Scalar latex reading name[idx] with data split into 10k chunks."""
    parts = [f"{name}{k + 1}}}[{idx}{'-' + str(k * 10000) if k else ''}]"
             for k in range((size - 1) // 10000 + 1)]
    out = parts[-1]
    for k in range(len(parts) - 2, -1, -1):
        out = cases(f"{idx}<{(k + 1)}0001:{parts[k]}", out)
    return out


def draw(g, data, layout):
    ex = g.expr
    FW, FH = layout["frame_w"], layout["frame_h"]
    HY, FY = layout["head_y"], layout["foot_y"]
    TH = layout["tile_h"]  # tile edge; bands sit between TH and FH

    def polygon(key, points, color, action=None, description="", cond=(),
                outline="", fill_opacity="1"):
        coords = ",".join("(" + num(x) + "," + num(y) + ")" for x, y in points)
        ex(
            key,
            r"\operatorname{polygon}(" + coords + ")" + when(*cond),
            color,
            fill=True,
            fillOpacity=fill_opacity,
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
            dragMode="NONE",
            **click(action, text),
        )

    def dot(key, point, color, size, cond=(), action=None, description="", **opts):
        ex(
            key,
            point + when(*cond),
            color,
            pointSize=scaled(size),
            pointOpacity="1",
            dragMode="NONE",
            **click(action, description),
            **opts,
        )

    # ---- map content --------------------------------------------------------
    g.folder("campus", "Map   /   water · parks · buildings · streets")
    ex("unit", r"w_{u}=\min(\operatorname{width}/1000,\operatorname{height}/860)")
    ex("dtier", r"d_{tl}=" + cases("z<0.75:1", "z<1.9:2", "3"))
    # The ground frame rounds the tile edge; outside it stays blank paper.
    box("ground", 0, 0, 2 * FW, 2 * FH, GROUND, radius=40, outline="2")

    # Filled land: one polygon() per ring — point-list fills do not render.
    # Literal z-scaled coords inline, so each ring costs a single expression.
    def filled_rings(prefix, rings, color):
        for i, ring in enumerate(rings):
            coords = ",".join(
                f"(z\\cdot {num(p[0])},z\\cdot {num(p[1])})" for p in ring)
            ex(
                f"{prefix}{i}",
                r"\operatorname{polygon}(" + coords + ")",
                color, fill=True, fillOpacity="1", lines=False,
            )

    filled_rings("water", data.get("water", []), WATER)
    filled_rings("park", data.get("parks", []), PARK)
    filled_rings("bldg", data.get("buildings", []), BLOCK)

    def connected(prefix, lines_, color, width, cond=()):
        """One stroke per 10k chunk; a 1e7 sentinel breaks each line."""
        pts = []
        for l in lines_:
            pts += l + [[1e7, 0]]
        for i, ch in enumerate(chunks(pts, 9990)):
            ex(f"{prefix}x{i}", f"X_{{{prefix}{i}}}=" + vec(p[0] for p in ch))
            ex(f"{prefix}y{i}", f"Y_{{{prefix}{i}}}=" + vec(p[1] for p in ch))
            ex(
                f"{prefix}{i}",
                f"(zX_{{{prefix}{i}}}\\left\\{{X_{{{prefix}{i}}}<10^{{6}}\\right\\}},"
                f"zY_{{{prefix}{i}}})" + when(*cond),
                color,
                lines=True,
                points=False,
                lineWidth=scaled(width),
                lineOpacity="1",
            )

    connected("rail", data.get("rails", []), RAILC, 1.2)
    connected("disp", [l for l, _ in data.get("display", [])], MAJORC, 3)
    geo = {}
    for e in data["edges"]:
        geo.setdefault(e["physical_id"], e["geometry"])
    for name, kinds, color, width, tier in [
        ("roads", {"major"}, MAJORC, 3, 0),
        ("streets", {"street"}, STREETC, 1.6, 0),
        ("paths", {"path"}, PATHC, 1.2, 3),
    ]:
        lines_ = [geo[p["id"]] for p in data["paths"] if p["kind"] in kinds]
        connected(name, lines_, color, width, [f"d_{{tl}}>{tier - 1}"] if tier else ())

    foot = [f["footprint"] for f in data["landmarks"] if f.get("footprint")]
    if foot:
        connected("bld", foot, "#C9D3D8", 1.6)

    for i, p in enumerate(data.get("places", [])):
        label(f"spot{i}", zm(p["x"]), zm(p["y"]), p["name"], SUB, 0.78, ["d_{tl}>2"])
    for i, lb in enumerate(data.get("street_labels", [])):
        label(f"st{i}", zm(lb["x"]), zm(lb["y"]), lb["name"], SUB, 0.85,
              [f"d_{{tl}}>{lb['tier'] - 1}"])

    # ---- header band: wordmark + trip bar ------------------------------------
    g.folder("trip", "Trip   /   choose A and B")
    box("headerband", 0, HY, 2 * (FW - 4), FH - TH, WHITE, radius=36)
    box("headerline", 0, TH + 3, 2 * (FW - 4), 1.4, LINE)
    icon = "[(" + "),(".join(
        f"{num(x)},{num(y)}" for x, y in
        [(-1260, HY - 12), (-1230, HY + 26), (-1195, HY - 4), (-1164, HY + 32)]) + ")]"
    ex("icon", icon, BLUE, lines=True, points=False, lineWidth=scaled(4), lineOpacity="1")
    dot("iconstart", f"({num(-1260)},{num(HY - 12)})", START, 10)
    dot("iconend", f"({num(-1164)},{num(HY + 32)})", END, 10)
    label("wordmark", -1120, HY + 22, "DesMaps", INK, 1.5, side="right")
    label("subhead", -1120, HY - 18, "Downtown Toronto", SUB, 0.8, side="right")
    box("track", 300, HY, 1900, 88, TRACK, radius=22)
    for key, value, x, letter, caption, color in [
        ("s", 0, -280, "A", "Start", START),
        ("g", 1, 850, "B", "End", END),
    ]:
        action = r"a\to " + str(value)
        on = f"a={value}"
        off = f"a={1 - value}"
        description = "Choose the " + caption.lower() + " next"
        box("tab" + key, x, HY, 780, 76, TRACK, action, description, 18)
        box("tabon" + key, x, HY, 780, 76, WHITE, action, description,
            18, cond=[on])
        box("tabbar" + key, x, HY - 32, 720, 9, color, action, description,
            4, cond=[on])
        dot("badge" + key, f"({num(x - 340)},{num(HY + 12)})", color, 28, (),
            action, description)
        label("badgeletter" + key, x - 340, HY + 12, letter, WHITE, 1, (), action)
        label("caption" + key, x - 305, HY + 22, caption + "  ·  click a pin",
              color, 0.78, [on], action, "right")
        label("captionoff" + key, x - 305, HY + 22, caption, SUB, 0.78, [off],
              action, "right")
        for lm in data["landmarks"]:
            cond = [f"{key}={lm['node']}"]
            text = lm["name"] if len(lm["name"]) <= 30 else lm["short"]
            label(f"trip{key}{lm['node']}", x - 305, HY - 10, text, INK, 0.98,
                  cond, action, "right")
        other = [rf"\operatorname{{total}}(\left\{{L_{{n}}={key}:1,0\right\}})=0"]
        label("tripother" + key, x - 305, HY - 10, "Path node ${" + key + "}",
              INK, 0.98, other, action, "right")
    swap = r"(Z,s\to g,g\to s,a\to 0)"
    dot("swapBtn", f"({num(285)},{num(HY)})", WHITE, 40, (), swap, "Swap A and B")
    label("swap", 285, HY, "⇄", INK, 1.25, (), swap)

    # ---- footer band: status + buttons ----------------------------------------
    g.folder("controls", "Controls   /   buttons and live readouts")
    box("footerband", 0, FY, 2 * (FW - 4), FH - TH, WHITE, radius=36)
    box("footerline", 0, -(TH + 3), 2 * (FW - 4), 1.4, LINE)

    def button(key, x, y, w, h, fills, texts, action, size=1.0, radius=12):
        name = texts[0][0]
        for i, (color, cond) in enumerate(fills):
            suffix = "on" * i
            box(key + suffix, x, y, w, h, color, action, name, radius, cond=cond)
        for i, (text, color, cond) in enumerate(texts):
            label(key + "lbl" + str(i), x, y, text, color, size, cond, action)

    button(
        "goBtn", 700, FY, 360, 60,
        [(BLUE_TINT, []), (BLUE, ["p<3"])],
        [
            ("Run", WHITE, ["p=0", "b=0", "r=0"]),
            ("Reroute", WHITE, ["p=0", "b>0", "r=0"]),
            ("Pause", WHITE, ["p<3", "r=1"]),
            ("Resume", WHITE, ["0<p<3", "r=0"]),
            ("Run again", BLUE, ["p>2"]),
        ],
        "G", 1.15, 14,
    )
    button(
        "blockBtn", 1090, FY, 340, 60,
        [(TRACK, []), (RED_TINT, ["b>0"]), (RED, ["n_{x}=1"])],
        [
            ("Block path", SUB, ["b=0", "n_{x}=0"]),
            ("Block path", WHITE, ["b=0", "n_{x}=1"]),
            ("Reopen path", RED, ["b>0", "n_{x}=0"]),
            ("Reopen path", WHITE, ["b>0", "n_{x}=1"]),
        ],
        "M", 1.15, 14,
    )
    button("stepBtn", 40, FY, 170, 52, [(TRACK, [])],
           [("Step", SUB, [])], "S", 0.9, 14)
    button("resetBtn", 260, FY, 170, 52, [(TRACK, [])],
           [("Reset", SUB, [])], r"(Z,a\to 0)", 0.9, 14)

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
        label("status" + str(i), -1250, FY + 16, title, color, 1.4, cond, side="right")
        label("detail" + str(i), -1250, FY - 24, detail, SUB, 0.85, cond, side="right")
    label("dist", -1250, FY + 16, "$" + "{l_d} m  ·  $" + "{l_m} min", BLUE, 1.5,
          ["p=3"], side="right")
    for i, (cond, detail) in enumerate(
        [
            (["b=0", "s=g"], "A and B are the same place"),
            (["b=0", "n_{x}=1"], "Shortest walk. Now block a path on it."),
            (["b>0", "o=1"], "$" + "{o_d} m longer than the open route"),
            (["b>0", "o=0"], "Shortest walk with one path closed"),
        ]
    ):
        label("result" + str(i), -1250, FY - 24, detail, SUB, 0.85, ["p=3", *cond],
              side="right")

    # ---- route overlays -------------------------------------------------------
    g.folder("overlays", "Map   /   explored junctions · route · closure")
    for i in range(layout["seg_chunks"]):
        k = i + 1

        def seg(var, filt, gate=None):
            x = f"zX_{{a{k}}}[{filt}](1-t)+zX_{{b{k}}}[{filt}]t"
            y = f"zY_{{a{k}}}[{filt}](1-t)+zY_{{b{k}}}[{filt}]t"
            ex(
                var + str(k),
                f"({x},{y})" + (when(gate) if gate else ""),
                {"openroute": "#7B9BE0", "halo": WHITE, "route": BLUE,
                 "closed": RED}[var],
                lineWidth=scaled(
                    {"openroute": 4, "halo": 12, "route": 7.5, "closed": 8}[var]),
                lineOpacity="1",
                parametricDomain={"min": "0", "max": "1"},
            )

        seg("openroute", f"O_{{{k}}}=1", gate="o=1")
        seg("halo", f"S_{{{k}}}=1")
        seg("route", f"S_{{{k}}}=1")
        seg("closed", f"B_{{s{k}}}=b")
    dot("visited", "(zX_{m}[C=1],zY_{m}[C=1])", PALE, 6, ["p=1"])
    dot("current", "(zX_{m}[j],zY_{m}[j])", GOLD, 17, ["p=2"])

    # ---- landmark pins --------------------------------------------------------
    g.folder("landmarks", "Places   /   click to choose endpoints")
    ex("select", r"F_{p}(i)=(Z,a\to 1-a," + cases(r"a=0:s\to i", r"g\to i") + ")")
    ex("pinnodes", "L_{n}=" + vec(lm["node"] for lm in data["landmarks"]))
    for lm in data["landmarks"]:
        i = lm["node"]
        # Literal snapped-node coords: Desmos only hit-tests clicks on
        # statically positioned elements, so pins cannot be list lookups.
        x, y = zm(lm["nx"]), zm(lm["ny"])
        action = f"F_{{p}}({i})"
        tier = lm.get("tier", 1)
        cond = ["d_{tl}>2"] if tier > 1 else ()
        dot("pinring" + str(i), f"({x},{y})", INK, 15, cond, action, lm["name"])
        dot("pin" + str(i), f"({x},{y})", WHITE, 9, cond, action, lm["name"])
        lift = cases(f"s={i}:90", f"g={i}:90", "66")
        drop = "-" if lm.get("label_dy", 80) < 0 else "+"
        ex(
            "name" + str(i),
            f"({x},z({num(lm['ny'])}{drop}({lift})))" + when(*cond),
            INK,
            hidden=True,
            showLabel=True,
            label=lm["short"],
            labelSize=scaled(1),
            suppressTextOutline=True,
            dragMode="NONE",
            **click(action, lm["name"]),
        )

    # Block-here offer and closed markers at the path midpoint.
    for key, at, cond, ring, fill, mark, text in [
        ("offer", "q", ["n_{x}=1", "b=0"], RED, WHITE, RED, "Block here"),
        ("closed", "b", ["b>0"], WHITE, RED, WHITE, "Closed"),
    ]:
        xl = chunked_lookup("X_{c", layout["paths"], at)
        yl = chunked_lookup("Y_{c", layout["paths"], at)
        point = f"(z({xl}),z({yl}))"
        description = "Block this path" if key == "offer" else "Reopen this path"
        dot(key + "ring", point, ring, 24, cond, "M", description)
        dot(key + "dot", point, fill, 19, cond, "M", description)
        label(key + "mark", f"z({xl})", f"z({yl})", "✕", mark, 0.8, cond, "M")
        # No text-outline suppression: the white halo keeps the tag legible
        # over street names and geometry.
        ex(
            key + "text",
            f"(z({xl}),z(({yl})-140))" + when(*cond),
            RED,
            hidden=True,
            showLabel=True,
            label=text,
            labelSize=scaled(0.9),
            dragMode="NONE",
            **click("M", description),
        )

    for key, letter, color in [("s", "A", START), ("g", "B", END)]:
        x, y = f"zX_{{m}}[{key}]", f"zY_{{m}}[{key}]"
        action = "F_{p}(" + key + ")"
        dot("ring" + key, f"({x},{y})", WHITE, 32, (), action, "Select " + letter)
        dot("pin" + key, f"({x},{y})", color, 26, (), action, "Select " + letter)
        label("letter" + key, x, y, letter, WHITE, 0.95, ["(s-g)^2>0"], action)
    label("samepin", "zX_{m}[s]", "zY_{m}[s]", "A/B", WHITE, 0.68, ["s=g"], "F_{p}(s)")

    # ---- on-map chrome: zoom rail, scale bar, north, credit --------------------
    g.folder("chrome", "Chrome   /   zoom · scale · credit")
    box("zoomrail", FW - 110, -230, 110, 300, TRACK, radius=24)
    for key, y, text, mult in [("zoomin", -160, "＋", r"\min(z\cdot 1.6,8)"),
                               ("zoomout", -300, "−", r"\max(z/1.6,0.32)")]:
        button(
            key + "Btn", FW - 110, y, 90, 110,
            [(TRACK, []), (WHITE, [])],
            [(text, INK, [])],
            r"z\to " + mult,
            0.95, 20,
        )
    label("zoomcap", FW - 110, -400, "detail", SUB, 0.68, side="center")
    bar = f"([{num(-FW + 70)},{num(-FW + 70)}+100z],[{num(-TH + 40)},{num(-TH + 40)}])"
    ex("scale", bar, SUB, lines=True, points=False, lineWidth=scaled(2.5),
       lineOpacity="1")
    label("scaleunits", -FW + 230, -TH + 40, "100 m", SUB, 0.7)
    label("credit", -FW + 70, -TH + 82,
          "© OpenStreetMap contributors  ·  demonstration — not walking guidance",
          SUB, 0.68, side="right")
    polygon(
        "northarrow",
        [(FW - 80, 500), (FW - 106, 448), (FW - 80, 462), (FW - 54, 448)],
        INK,
    )
    label("north", FW - 80, 430, "N", INK, 0.85)
