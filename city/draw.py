"""Map and controls for the whole City of Toronto.

The sheet is fixed, like the downtown graph: the viewport is locked, visitors
zoom with - / + and move with the arrow pad. Zoom goes in six steps, z_t = 0
(whole city) to 5 (about a kilometre), and every map coordinate is drawn at
z(x - c_x), z(y - c_y) in city metres.

Levels 0-2 use the simplified city-wide lines from layers.py. Levels 3-5 draw
the search's own street shapes: the cells that meet the window are put into a
fixed number of slots, and each slot slices its cell's stream.
"""

import math
import re

from runtime.compiler import cases, num, vec
from runtime.map import (BLUE, BLUE_TINT, END, GOLD, INK, LINE, PALE, RED,
                         RED_TINT, START, SUB, TRACK, WHITE, click, when)

WATER, PARK, GROUND, OUTSIDE = "#C3DCEC", "#D8E7D0", "#F4F6F4", "#E7ECEB"
FASTC, MAJORC, STREETC, PATHC = "#8798A5", "#9AA9B4", "#C3CFD6", "#CFDDCF"
SUBWAYC, OLD = "#B58AA9", "#7B9BE0"

HW, FW, FH, TH = 1740, 1450, 820, 720  # sheet, frame and map half sizes
ASPECT = 2.1  # widest paper the sheet still fits, a full 1080p window
BY, FY = (FH + TH) / 2, -(FH + TH) / 2
LEVELS = 6
Z0 = 0.0456  # sheet units per metre with the whole city in view
SHIFT = (20000, 5000)  # keeps layer coordinates positive when packed
GRID = 22  # units between click targets, about 9 pixels
EM = 40.4  # sheet units per em at label size 1
RAIL_X = FW - 90

# Helvetica advance widths, thousandths of an em.
WIDE = {**dict.fromkeys("ijl'|", 222), **dict.fromkeys(" .,ftI/", 278), **dict.fromkeys("r-()", 333),
        **dict.fromkeys("kscvxyzJ", 500), **dict.fromkeys("FTZ", 611), **dict.fromkeys("ABEKPSVXY&", 667),
        **dict.fromkeys("CDHNRUw", 722), **dict.fromkeys("GOQ", 778), "M": 833, "m": 833, "W": 944}


def scaled(size):
    return num(size) + "w_{u}"


def text_width(text, size):
    return EM * size * sum(WIDE.get(ch, 556) for ch in text) / 1000


def scale(level):
    return Z0 * 2**level


def packed(lines, close=False):
    """x * 10^5 + y for every point, 0 between separate lines."""
    out = []
    for l in lines:
        out += [(x + SHIFT[0]) * 10**5 + y + SHIFT[1] for x, y in l] + [0]
    return out


def click_grid():
    nx, ny = 2 * (FW - 12) // GRID + 1, 2 * (TH - 8) // GRID + 1
    assert nx * ny < 10000
    return nx, ny


def slots_needed(boxes, level, centre, half):
    """Most cells any window at this level can meet."""
    hx, hy = FW / scale(level), TH / scale(level)
    best = 0
    xs = sorted({v for b in boxes for v in (b[0] - hx + 1, b[2] + hx - 1)})
    ys = sorted({v for b in boxes for v in (b[1] - hy + 1, b[3] + hy - 1)})
    for x in xs:
        if abs(x - centre[0]) > half[0]:
            continue
        col = [b for b in boxes if b[0] < x + hx and b[2] > x - hx]
        for y in ys:
            if abs(y - centre[1]) <= half[1]:
                best = max(best, sum(b[1] < y + hy and b[3] > y - hy for b in col))
    return best


def draw(g, city, layers, marks):
    """marks: places, labels and streets already placed by build.py."""
    def ex(key, latex, color=INK, **opts):
        # A function of one number would otherwise be plotted as a curve.
        if re.match(r"\w(_\{\w+\})?\(\w\)=", latex):
            opts["hidden"] = True
        g.expr("." + key, latex, color, **opts)

    cx0, cy0 = marks["centre"]

    def box(key, x, y, w, h, color, action=None, description="", radius=0, cond=(), outline="",
            opacity="1"):
        corners = []
        for sx, sy, turn in [(1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)]:
            a, b = x + sx * (w / 2 - radius), y + sy * (h / 2 - radius)
            for step in range(4 if radius else 1):
                t = math.radians(turn + 30 * step)
                corners.append((round(a + radius * math.cos(t)), round(b + radius * math.sin(t))))
        ex(
            key,
            r"\operatorname{polygon}(" + ",".join(f"({num(a)},{num(b)})" for a, b in corners) + ")"
            + when(*cond),
            color, fill=True, fillOpacity=opacity, lines=bool(outline), lineWidth=outline or "1",
            lineOpacity="1", **click(action, description),
        )

    def label(key, x, y, text, color=INK, size=1, cond=(), action=None, side="default", plain=True):
        ex(
            key, f"({num(x)},{num(y)})" + when(*cond), color, hidden=True, showLabel=True,
            label=text, labelSize=scaled(size), labelOrientation=side, suppressTextOutline=plain,
            dragMode="NONE", **click(action, text),
        )

    def dot(key, point, color, size, cond=(), action=None, description="", opacity="1"):
        ex(
            key, point + when(*cond), color, pointSize=size if type(size) is str else scaled(size),
            pointOpacity=opacity, dragMode="NONE", **click(action, description),
        )

    def stroke(key, x, y, color, width, cond=(), **opts):
        # The calculator walks every element of every plotted list on each
        # update, blank or not, so a hidden line has to be an empty list.
        for c in cond:
            x = cases(f"{c}:{x}", "[]")
        ex(
            key, f"(z({x}-c_{{x}}),z({y}-c_{{y}}))", color, lines=True, points=False,
            lineWidth=width if type(width) is str else scaled(width), lineOpacity="1", **opts,
        )

    def unpack(key, name, values, width=10**5, shift=SHIFT):
        """name_x and name_y from a packed list; 0 becomes a gap."""
        assert len(values) < 10000, (key, len(values))
        ex(key, f"{name}=" + vec(values))
        base = name.rstrip("}")
        e = round(math.log10(width))
        for axis, body, off in (
            ("x", rf"\operatorname{{floor}}({name}/10^{{{e}}})", shift[0]),
            ("y", rf"\operatorname{{mod}}({name},10^{{{e}}})", shift[1]),
        ):
            ex(key + axis, f"{base}{axis}}}=" + cases(f"{name}>0:{body}-{off}"))
        return base + "x}", base + "y}"

    def level_width(key, name, values):
        ex(key, f"{name}=" + vec(values) + "[z_{t}+1]w_{u}")
        return name

    # ---- view ---------------------------------------------------------------
    g.folder("view", "View   /   zoom level · centre · window")
    ex("unit", r"w_{u}=\operatorname{width}/" + str(round(1440 * HW / 1660)))
    ex("zoom", f"z={num(Z0)}\\cdot 2^{{z_{{t}}}}")
    for axis, centre, far, half in (("x", cx0, marks["far"][0], FW), ("y", cy0, marks["far"][1], TH)):
        reach = r"\max(0," + f"{num(far)}-{half}/({num(Z0)}\\cdot 2^{{t}}))"
        ex("reach" + axis, f"u_{{{axis}}}(t)=" + reach)
        ex("hold" + axis, f"h_{{{axis}}}(c,t)=\\max({num(centre)}-u_{{{axis}}}(t),"
                          f"\\min({num(centre)}+u_{{{axis}}}(t),c))")
    # Labels keep clear of the frame edge, the zoom rail, the credit and the arrow.
    edge = (
        rf"\left|x\right|<{FW - 16}-w:" + cases(
            rf"\left|y\right|<{TH - 26}:" + cases(
                f"x+w>{RAIL_X - 85}:" + cases("y<-45:0", "y>400:0", "1"),
                f"y<{-TH + 125}:" + cases(f"x-w<{-FW + 640}:0", "1"),
                "1"), "0"), "0")
    ex("clear", "v_{l}(x,y,w)=" + cases(*edge))
    ex("lp", r"P_{l}(x,y,w)=(z(x-c_{x}),z(y-c_{y}))\left\{v_{l}(z(x-c_{x}),z(y-c_{y}),w)=1\right\}")

    # ---- land and water -----------------------------------------------------
    g.folder("land", "Map   /   lake · parks · rivers · city limits")
    box("ground", 0, 0, 2 * FW, 2 * TH + 20, OUTSIDE)

    def areas(key, name, shapes, color):
        points = [l[::1] for l in shapes]
        unpack(key, name, packed(points))
        starts, pos = [], 1
        for l in points:
            starts.append(pos)
            pos += len(l) + 1
        base = name.rstrip("}")
        a = "A_{h" + base[3:] + "a}"
        ex(key + "a", a + "=" + vec(starts + [pos]))
        span = f"[{a}[i]...{a}[i+1]-2]"
        ex(
            key + "fill",
            rf"\left[\operatorname{{polygon}}((z({base}x}}{span}-c_{{x}}),z({base}y}}{span}-c_{{y}})))"
            rf"\operatorname{{for}}i=[1...{len(points)}]\right]",
            color, fill=True, fillOpacity="1", lines=False,
        )

    areas("cityarea", "H_{c}", [layers["city"]], GROUND)
    areas("lake", "H_{l}", layers["lake"], WATER)
    areas("isle", "H_{i}", layers["islands"], GROUND)
    areas("park", "H_{p}", layers["parks"], PARK)
    areas("water", "H_{w}", layers["water"], WATER)
    x, y = unpack("border", "H_{b}", packed(layers["border"]))
    stroke("limits", x, y, "#8FA0AC", 1.6, lineStyle="DASHED")

    # ---- city-wide lines ----------------------------------------------------
    g.folder("wide", "Map   /   highways · subway · main roads · collectors")
    wide = level_width("wmain", "w_{m}", [1.3, 1.9, 2.4, 3, 4.5, 7])
    fast = level_width("wfast", "w_{f}", [2.6, 3.4, 4.4, 5.5, 8, 12])
    small = level_width("wstreet", "w_{s}", [1, 1, 1.4, 1.3, 2.6, 4.5])
    thin = level_width("wpath", "w_{p}", [1, 1, 1, 1, 1.4, 2.2])
    x, y = unpack("coll", "H_{k}", packed(layers["collectors"]))
    stroke("collectors", x, y, STREETC, small, ["z_{t}=2"])
    x, y = unpack("main", "H_{m}", packed(layers["main"]))
    stroke("mainroads", x, y, MAJORC, wide, ["z_{t}<3"])

    # ---- every street, from the search's own shapes -------------------------
    g.folder("close", "Map   /   every street and path of the cells in view")
    boxes = city["boxes"]
    for i, name in enumerate(("x_{lo}", "y_{lo}", "x_{hi}", "y_{hi}")):
        ex("box" + str(i), name + "=" + vec(b[i] for b in boxes))
    for i in range(3):
        ex("mark" + str(i), f"m_{{{'spe'[i]}}}=" + vec(m[i + 1] for m in city["marks"]))
    count = marks["slots"]
    cells = len(boxes)
    ex("half", rf"h_{{w}}=[{FW},{TH}]/z")
    ex(
        "seen",
        "v_{s}=" + cases(
            rf"z_{{t}}>2:[1...{cells}]\left[" + cases(
                "x_{lo}<c_{x}+h_{w}[1]:" + cases(
                    "x_{hi}>c_{x}-h_{w}[1]:" + cases(
                        "y_{lo}<c_{y}+h_{w}[2]:" + cases("y_{hi}>c_{y}-h_{w}[2]:1", "0"), "0"), "0"),
                "0") + r"=1\right]", "[]"),
    )
    ex("seencount", r"n_{v}=\operatorname{length}(v_{s})")
    for i in range(1, count + 1):
        v, G = f"v_{{c{i}}}", f"g_{{s{i}}}"
        X, Y = f"x_{{s{i}}}", f"y_{{s{i}}}"
        ex(f"slot{i}", f"{v}=" + cases(rf"n_{{v}}\ge {i}:v_{{s}}[{i}]", "0"))
        ex(f"shape{i}", f"{G}=" + cases(rf"{v}>0:G_{{f}}(\max(1,{v}))", "[0]"))
        ex(f"sx{i}", f"{X}=" + cases(rf"{G}>0:\operatorname{{floor}}({G}/10^{{4}})+X_{{0}}[\max(1,{v})]"))
        ex(f"sy{i}", f"{Y}=" + cases(rf"{G}>0:\operatorname{{mod}}({G},10^{{4}})+Y_{{0}}[\max(1,{v})]"))
    x, y = "x_{kc}", "y_{kc}"
    ex("crosskind", "K_{x}=" + vec(marks["cross_kind"]))
    ex("crossx", x + r"=\operatorname{floor}(C_{g}/10^{5})")
    ex("crossy", y + r"=\operatorname{mod}(C_{g},10^{5})")
    for key, span, color, width, kind, level in (
        ("path", "m_{p}[V]...m_{e}[V]-1", PATHC, thin, 3, 3),
        ("street", "m_{s}[V]...m_{p}[V]-1", STREETC, small, 2, 2),
        ("road", "1...m_{s}[V]-1", MAJORC, wide, 1, 2),
    ):
        gate = f"z_{{t}}>{level}"
        stroke("cross" + key, x + rf"\left\{{K_{{x}}={kind}\right\}}", y, color, width, [gate])
        for i in range(1, count + 1):
            v = f"v_{{c{i}}}"
            at = "[" + span.replace("V", rf"\max(1,{v})") + "]"
            stroke(f"{key}{i}", f"x_{{s{i}}}{at}", f"y_{{s{i}}}{at}", color, width,
                   [f"{v}>0"] + [gate] * (level > 2))
    x, y = unpack("fast", "H_{f}", packed(layers["fast"]))
    stroke("highways", x, y, FASTC, fast)
    x, y = unpack("subway", "H_{s}", packed(layers["subway"]))
    stroke("subwaylines", x, y, SUBWAYC, 2.2)

    # ---- names on the map ---------------------------------------------------
    g.folder("names", "Map   /   districts · streets")
    for i, n in enumerate(marks["names"]):
        low, high = n["low"], n["high"]
        gate = [f"z_{{t}}>{low - 1}"] * (low > 0) + [f"z_{{t}}<{high + 1}"] * (high < LEVELS - 1)
        ex(
            f"n{i}", f"P_{{l}}({n['x']},{n['y']},{round(n['half'])})" + when(*gate), n["color"],
            hidden=True, showLabel=True, label=n["text"], labelSize=scaled(n["size"]), dragMode="NONE",
        )
    # One expression per street name; each spot shows from its own zoom level on.
    ex("sl", r"S_{l}(x,y,t,w)=P_{l}(x[t\le z_{t}],y[t\le z_{t}],w)")
    for i, s in enumerate(marks["streets"]):
        put = lambda k: vec(p[k] for p in s["spots"])
        ex(
            f"r{i}", f"S_{{l}}({put(0)},{put(1)},{put(2)},{round(s['half'])})", SUB, hidden=True,
            showLabel=True, label=s["text"], labelSize=scaled(s["size"]), dragMode="NONE",
            **(dict(labelAngle=num(round(math.radians(s["turn"]), 3))) if s["turn"] else {}),
        )

    # ---- click anywhere -----------------------------------------------------
    g.folder("anywhere", "Click   /   the nearest junction to any spot on the map")
    nx, ny = click_grid()
    left, low = -(nx - 1) * GRID // 2, -(ny - 1) * GRID // 2
    ex("gx", rf"x_{{q}}(i)={left}+{GRID}\operatorname{{mod}}(i-1,{nx})")
    ex("gy", rf"y_{{q}}(i)={low}+{GRID}\operatorname{{floor}}((i-1)/{nx})")
    parts = []
    for i, (offset, size) in enumerate(marks["node_lists"], 1):
        # Squared distance and junction number in one whole number.
        ex(
            f"near{i}",
            rf"n_{{q{i}}}(x,y)=\min(10^{{5}}((\operatorname{{floor}}(N_{{{i}}}/10^{{5}})-x)^{{2}}"
            rf"+(\operatorname{{mod}}(N_{{{i}}},10^{{5}})-y)^{{2}})+[{offset + 1}...{offset + size}])",
        )
        parts.append(f"n_{{q{i}}}(x,y)")
    ex("nearest", r"n_{q}(x,y)=\operatorname{mod}(\min(" + ",".join(parts) + r"),10^{5})")
    ex("choose", "F_{p}(i)=(Z,a\\to 1-a," + cases(r"a=0:s\to i", r"g\to i") + ")")
    ex("pickspot", r"F_{q}(i)=F_{p}(n_{q}(\operatorname{round}(c_{x}+x_{q}(i)/z),"
                   r"\operatorname{round}(c_{y}+y_{q}(i)/z)))")
    # Empty during a run: these many points would slow every tick.
    ex("spots", "i_{q}=" + cases(f"r=0:[1...{nx * ny}]", "[]"))
    ex(
        "grid", rf"(x_{{q}}(i_{{q}}),y_{{q}}(i_{{q}}))", INK, pointSize=scaled(9),
        pointOpacity="0", dragMode="NONE",
        **click(r"F_{q}(\operatorname{index})", "Place A or B here"),
    )

    # ---- the search and its route -------------------------------------------
    g.folder("overlays", "Map   /   reached borders · route · closed path")
    # Each border junction is one end of its first crossing link.
    ex("bp", r"g_{p}=C_{g}[\operatorname{floor}(C_{1}/1000)+"
             r"\left\{\operatorname{mod}(C_{1},2)=1:0,\operatorname{floor}(\operatorname{mod}(C_{1},1000)/2)\right\}]")
    ex("bx", r"x_{bp}=\operatorname{floor}(g_{p}/10^{5})")
    ex("by", r"y_{bp}=\operatorname{mod}(g_{p},10^{5})")
    ex("busy", "p_{w}=" + cases("p=2:1", "p=3:1", "p=4:1", "0"))
    ex("spread", "x_{o}=" + cases("p_{w}=1:x_{bp}[O<f]", "[]"))
    ex("spready", "y_{o}=" + cases("p_{w}=1:y_{bp}[O<f]", "[]"))
    dot("visited", "(z(x_{o}-c_{x}),z(y_{o}-c_{y}))", PALE, 4.5, opacity=cases("p=2:0.6", "0.3"))
    ex("oldx", r"x_{w}=\operatorname{floor}(W/10^{5})")
    ex("oldy", r"y_{w}=\operatorname{mod}(W,10^{5})")
    stroke("openroute", "x_{w}", "y_{w}", OLD, 4, ["o_{c}=1"])
    ex("routex", r"x_{r}=\operatorname{floor}(R/10^{5})")
    ex("routey", r"y_{r}=\operatorname{mod}(R,10^{5})")
    stroke("halo", "x_{r}", "y_{r}", WHITE, 11, ["p>2"])
    stroke("route", "x_{r}", "y_{r}", BLUE, 6.5, ["p>2"])
    ex("tip", r"r_{t}=" + cases(r"p_{w}=1:" + cases(r"\operatorname{length}(R)>0:R[\operatorname{length}(R)]", "0"), "0"))
    dot("current", r"(z(\operatorname{floor}(r_{t}/10^{5})-c_{x}),z(\operatorname{mod}(r_{t},10^{5})-c_{y}))",
        GOLD, 14, ["r_{t}>0"])
    ex("marked", "b_{m}=" + cases("b>0:b", "q"))
    ex("markcell", r"b_{c}=\max(1,\operatorname{floor}(b_{m}/10^{6}))")
    ex("markshape", "b_{g}=" + cases(
        r"b_{m}>0:G_{f}(b_{c})[\operatorname{floor}(\operatorname{mod}(b_{m},10^{6})/100)+"
        r"[0...\operatorname{mod}(b_{m},100)]]", "[0,0]"))
    ex("markx", r"b_{x}=\operatorname{floor}(b_{g}/10^{4})+X_{0}[b_{c}]")
    ex("marky", r"b_{y}=\operatorname{mod}(b_{g},10^{4})+Y_{0}[b_{c}]")
    stroke("closedpath", "b_{x}", "b_{y}", RED, 8, ["b>0"])

    # ---- pins ---------------------------------------------------------------
    g.folder("pins", "Places   /   pins and stations to choose from")
    pins, stations = marks["pins"], marks["stations"]
    for key, name, rows, ring, core, sizes in (
        ("st", "s", stations, SUBWAYC, WHITE, (9, 5)),
        ("pin", "p", pins, INK, WHITE, (13, 7.5)),
    ):
        ex(key + "x", f"x_{{{name}n}}=" + vec(p["x"] for p in rows))
        ex(key + "y", f"y_{{{name}n}}=" + vec(p["y"] for p in rows))
        ex(key + "t", f"t_{{{name}n}}=" + vec(p["low"] for p in rows))
        ex(key + "n", f"j_{{{name}n}}=" + vec(p["node"] for p in rows))
        at = f"P_{{l}}(x_{{{name}n}}\\left\\{{t_{{{name}n}}\\le z_{{t}}\\right\\}},y_{{{name}n}},14)"
        action = f"F_{{p}}(j_{{{name}n}}[\\operatorname{{index}}])"
        dot(key + "ring", at, ring, sizes[0], (), action, "Choose this place")
        dot(key + "core", at, core, sizes[1], (), action, "Choose this place")
        for i, p in enumerate(rows):
            ex(
                f"{key}l{i}",
                rf"P_{{l}}({p['x']},{p['y']}+{num(p['lift'])}/z,{round(p['half'])})"
                + (when(f"z_{{t}}>{p['named'] - 1}") if p["named"] else ""),
                INK if key == "pin" else SUB, hidden=True, showLabel=True, label=p["text"],
                labelSize=scaled(p["size"]), dragMode="NONE", suppressTextOutline=False,
                **click(f"F_{{p}}({p['node']})", p["name"]),
            )

    g.folder("ends", "Trip   /   A · B · where to close a path")
    ex("mid", r"b_{i}=\left[\operatorname{floor}(\frac{\operatorname{length}(b_{x})+1}{2}),"
              r"\operatorname{ceil}(\frac{\operatorname{length}(b_{x})+1}{2})\right]")
    ex("midx", r"x_{mb}=z(\operatorname{mean}(b_{x}[b_{i}])-c_{x})")
    ex("midy", r"y_{mb}=z(\operatorname{mean}(b_{y}[b_{i}])-c_{y})")
    ex("midin", "v_{m}=" + cases(rf"\left|x_{{mb}}\right|<{FW - 40}:" + cases(
        rf"\left|y_{{mb}}\right|<{TH - 40}:1", "0"), "0"))
    for key, cond, ring, fill, mark, text in [
        ("offer", ["n_{x}=1", "b=0"], RED, WHITE, RED, "Block here"),
        ("shut", ["b>0"], WHITE, RED, WHITE, "Closed"),
    ]:
        cond = cond + ["v_{m}=1"]
        description = "Block this path" if key == "offer" else "Reopen this path"
        point = "(x_{mb},y_{mb})"
        dot(key + "ring", point, ring, 24, cond, "M", description)
        dot(key + "dot", point, fill, 19, cond, "M", description)
        for part, at, words, color, size, plain in (
            ("mark", point, "✕", mark, 0.8, True), ("text", "(x_{mb},y_{mb}-58)", text, RED, 0.9, False)):
            ex(key + part, at + when(*cond), color, hidden=True, showLabel=True, label=words,
               labelSize=scaled(size), suppressTextOutline=plain, dragMode="NONE", **click("M", description))
    for v in "sg":
        ex("node" + v, f"N_{{{v}}}=N_{{f}}(c_{{{v}}})[l_{{{v}}}]")
        ex("nodex" + v, rf"x_{{{v}m}}=\operatorname{{floor}}(N_{{{v}}}/10^{{5}})")
        ex("nodey" + v, rf"y_{{{v}m}}=\operatorname{{mod}}(N_{{{v}}},10^{{5}})")
    for key, letter, color in [("g", "B", END), ("s", "A", START)]:
        at = f"(z(x_{{{key}m}}-c_{{x}}),z(y_{{{key}m}}-c_{{y}}))"
        action = rf"a\to {int(key == 'g')}"
        dot("end" + key, at, WHITE, 32, (), action, "Move " + letter)
        dot("endin" + key, at, color, 26, (), action, "Move " + letter)
        ex("letter" + key, at + when("(s-g)^{2}>0"), WHITE, hidden=True, showLabel=True, label=letter,
           labelSize=scaled(0.95), suppressTextOutline=True, dragMode="NONE",
           **click(action, "Move " + letter))
    ex("lettersame", "(z(x_{sm}-c_{x}),z(y_{sm}-c_{y}))" + when("s=g"), WHITE, hidden=True, showLabel=True,
       label="A/B", labelSize=scaled(0.62), suppressTextOutline=True, dragMode="NONE")

    # ---- frame mask ---------------------------------------------------------
    g.folder("mask", "Map   /   keeps zoomed content inside the frame")
    far = 3 * HW
    box("maskL", -(far + FW) / 2, 0, far - FW, 2 * far, WHITE)
    box("maskR", (far + FW) / 2, 0, far - FW, 2 * far, WHITE)
    box("maskT", 0, (far + TH) / 2, 2 * FW + 4, far - TH, WHITE)
    box("maskB", 0, -(far + TH) / 2, 2 * FW + 4, far - TH, WHITE)
    for key, y in (("headerline", TH), ("footerline", -TH)):
        ex(key, f"([{-FW},{FW}],{y})", LINE, lines=True, points=False, lineWidth=scaled(1.4),
           lineOpacity="1")

    # ---- header: wordmark and trip bar --------------------------------------
    g.folder("trip", "Trip   /   choose A and B")
    mark = [(-1436, BY - 18), (-1402, BY + 24), (-1364, BY - 8), (-1328, BY + 30)]
    ex("icon", "[" + ",".join(f"({num(x)},{num(y)})" for x, y in mark) + "]", BLUE, lines=True,
       points=False, lineWidth=scaled(4), lineOpacity="1")
    dot("iconstart", f"({num(mark[0][0])},{num(mark[0][1])})", START, 10)
    dot("iconend", f"({num(mark[-1][0])},{num(mark[-1][1])})", END, 10)
    label("wordmark", -1288, BY + 22, "DesMaps", INK, 1.5, side="right")
    label("subhead", -1288, BY - 18, "City of Toronto", SUB, 0.8, side="right")
    box("track", 290, BY, 2320, 88, TRACK, radius=22)
    tabs = [("s", 0, -320, "A", "Start", START), ("g", 1, 900, "B", "End", END)]
    for key, value, x, letter, caption, color in tabs:
        action = rf"a\to {value}"
        on, off = f"a={value}", f"a={1 - value}"
        words = "Choose the " + caption.lower() + " next"
        box("tab" + key, x, BY, 1076, 76, TRACK, action, words, 18)
        box("tabon" + key, x, BY, 1076, 76, WHITE, action, words, 18, [on])
        box("tabbar" + key, x, BY - 34, 1030, 7, color, action, words, 3, [on])
        dot("badge" + key, f"({x - 494},{num(BY + 6)})", color, 28, (), action, words)
        label("badgeletter" + key, x - 494, BY + 6, letter, WHITE, 1, (), action)
        label("caption" + key, x - 452, BY + 22, caption + "  ·  click the map", color, 0.78, [on],
              action, "right")
        label("captionoff" + key, x - 452, BY + 22, caption, SUB, 0.78, [off], action, "right")
        label("trip" + key, x - 452, BY - 11, "near", SUB, 0.98, [f"e_{{{key}}}=1"], action, "right")
    near = marks["near"]
    ex("nearx", "X_{n}=" + vec(p["x"] for p in near))
    ex("neary", "Y_{n}=" + vec(p["y"] for p in near))
    ex("nearn", "J_{n}=" + vec(p["node"] for p in near))
    for key, value, x, *_ in tabs:
        ex("dn" + key, f"d_{{{key}}}=(X_{{n}}-x_{{{key}m}})^{{2}}+(Y_{{n}}-y_{{{key}m}})^{{2}}")
        ex("in" + key, rf"i_{{{key}}}=[1...{len(near)}][d_{{{key}}}=\min(d_{{{key}}})][1]")
        ex("en" + key, f"e_{{{key}}}=" + cases(f"J_{{n}}[i_{{{key}}}]={key}:0", "1"))
    base = [x - 452 for _, _, x, *_ in tabs]
    ex("tripx", f"x_{{t}}={vec(base)}+[e_{{s}},e_{{g}}]\\cdot 86")
    ex("tripi", "i_{n}=[i_{s},i_{g}]")
    ex("tripat", rf"T_{{r}}(k)=(x_{{t}}[i_{{n}}=k],{num(BY - 11)})")
    for i, p in enumerate(near, 1):
        ex(f"t{i}", f"T_{{r}}({i})", INK, hidden=True, showLabel=True, label=p["name"],
           labelSize=scaled(0.98), labelOrientation="right", suppressTextOutline=True, dragMode="NONE")
    swap = r"(Z,s\to g,g\to s,a\to 0)"
    dot("swapBtn", f"({290},{num(BY)})", WHITE, 40, (), swap, "Swap A and B")
    label("swap", 290, BY, "⇄", INK, 1.25, (), swap)

    # ---- footer: status and buttons -----------------------------------------
    g.folder("controls", "Controls   /   buttons and live readouts")

    def button(key, x, y, w, h, fills, texts, action, size=1.0, radius=12):
        for i, (color, cond) in enumerate(fills):
            box(key + "on" * i, x, y, w, h, color, action, texts[0][0], radius, cond)
        for i, (text, color, cond) in enumerate(texts):
            label(f"{key}lbl{i}", x, y, text, color, size, cond, action)

    button("stepBtn", 210, FY, 190, 56, [(TRACK, [])], [("Step", SUB, [])], "S", 0.9, 14)
    button("resetBtn", 430, FY, 190, 56, [(TRACK, [])], [("Reset", SUB, [])], r"(Z,a\to 0)", 0.9, 14)
    button(
        "goBtn", 780, FY, 390, 64, [(BLUE_TINT, []), (BLUE, ["p<5"])],
        [("Run", WHITE, ["p=0", "b=0", "r=0"]), ("Reroute", WHITE, ["p=0", "b>0", "r=0"]),
         ("Pause", WHITE, ["p<5", "r=1"]), ("Resume", WHITE, ["0<p<5", "r=0"]),
         ("Run again", BLUE, ["p>5"])], "G", 1.15, 14,
    )
    button(
        "blockBtn", 1230, FY, 420, 64, [(TRACK, []), (RED_TINT, ["b>0"]), (RED, ["n_{x}=1"])],
        [("Block path", SUB, ["b=0", "n_{x}=0"]), ("Block path", WHITE, ["b=0", "n_{x}=1"]),
         ("Reopen path", RED, ["b>0", "n_{x}=0"]), ("Reopen path", WHITE, ["b>0", "n_{x}=1"])],
        "M", 1.15, 14,
    )
    x = -1436
    for i, (cond, title, color, detail) in enumerate([
        (["p=0", "a=1"], "Choose the end", INK, "Click anywhere on the map to place B"),
        (["p=0", "a=0", "b=0"], "Ready", INK, "Press Run, or click the map to move A"),
        (["p=0", "a=0", "b>0"], "Path closed", RED, "Press Reroute to find a way around it"),
        (["0<p<3", "r=1"], "Searching", INK, "$" + "{n_o} crossings between areas reached"),
        (["0<p<5", "r=0"], "Paused", INK, "$" + "{n_o} crossings reached in $" + "{k} steps"),
        (["2<p<5", "r=1"], "Tracing the route", INK, "Following the shortest way back to A"),
        (["p=7", "b=0"], "No route", RED, "These two places are not connected"),
        (["p=7", "b>0"], "No route", RED, "The closure cuts off every way through"),
    ]):
        label(f"status{i}", x, FY + 18, title, color, 1.4, cond, side="right")
        label(f"detail{i}", x, FY - 25, detail, SUB, 0.85, cond, side="right")
    km, walk = "$" + "{l_k} km  ·  ", "$" + "{l_n} min"
    label("dist", x, FY + 18, km + walk, BLUE, 1.5, ["p=6", "l_{h}=0"], side="right")
    label("disth", x, FY + 18, km + "$" + "{l_h} h " + walk, BLUE, 1.5, ["p=6", "l_{h}>0"], side="right")
    for i, (cond, detail) in enumerate([
        (["b=0", "s=g"], "A and B are the same place"),
        (["b=0", "n_{x}=1"], "Shortest walk. Now block a path on it."),
        (["b>0", "o_{c}=1", "o_{d}>0"], "$" + "{o_d} m longer than the open route"),
        (["b>0", "o_{c}=1", "o_{d}=0"], "Another way, just as short"),
        (["b>0", "o_{c}=0"], "Shortest walk with one path closed"),
    ]):
        label(f"result{i}", x, FY - 25, detail, SUB, 0.85, ["p=6", *cond], side="right")

    # ---- on-map controls ----------------------------------------------------
    g.folder("chrome", "Chrome   /   zoom · pan · scale · credit")
    box("zoomrail", RAIL_X, -205, 110, 260, TRACK, radius=24)

    def move(t, cx="c_{x}", cy="c_{y}"):
        return rf"(z_{{t}}\to {t},c_{{x}}\to h_{{x}}({cx},{t}),c_{{y}}\to h_{{y}}({cy},{t}))"

    for key, y, text, t, live in [("zoomin", -145, "＋", rf"\min({LEVELS - 1},z_{{t}}+1)", f"z_{{t}}<{LEVELS - 1}"),
                                  ("zoomout", -265, "−", r"\max(0,z_{t}-1)", "z_{t}>0")]:
        button(key + "Btn", RAIL_X, y, 90, 110, [(TRACK, []), (WHITE, [live])],
               [(text, INK, [live]), (text, "#B4C0C8", [live.replace("<", "=").replace(">", "=")])], move(t), 0.95, 20)
    label("zoomcap", RAIL_X, -358, "zoom", SUB, 0.68, plain=False)
    pad = -520
    step = lambda axis, sign, by: f"c_{{{axis}}}{sign}{by}/z"
    box("panpad", RAIL_X, pad, 180, 180, TRACK, radius=30)
    for key, dx, dy, arrow, action, words in [
        ("panup", 0, 56, "▲", move("z_{t}", cy=step("y", "+", 500)), "Move north"),
        ("pandown", 0, -56, "▼", move("z_{t}", cy=step("y", "-", 500)), "Move south"),
        ("panleft", -56, 0, "◀", move("z_{t}", cx=step("x", "-", 900)), "Move west"),
        ("panright", 56, 0, "▶", move("z_{t}", cx=step("x", "+", 900)), "Move east"),
        ("panhome", 0, 0, "⌂", rf"(z_{{t}}\to 0,c_{{x}}\to {num(cx0)},c_{{y}}\to {num(cy0)})", "Whole city"),
    ]:
        box(key, RAIL_X + dx, pad + dy, 54, 54, WHITE, action, words, 12)
        label(key + "lbl", RAIL_X + dx, pad + dy, arrow, INK, 0.95, (), action)
    label("pancap", RAIL_X, pad - 115, "pan", SUB, 0.68, plain=False)
    ex("barsize", "b_{s}=[5000,2000,1000,500,200,100][z_{t}+1]")
    ex("scale", rf"({-FW + 40}+[0,0,1,1]b_{{s}}z,{-TH + 34}+[10,0,0,10])", SUB, lines=True, points=False,
       lineWidth=scaled(2.5), lineOpacity="1")
    for i, text in enumerate(("5 km", "2 km", "1 km", "500 m", "200 m", "100 m")):
        ex(f"scaletext{i}", rf"({-FW + 52}+b_{{s}}z,{-TH + 36})" + when(f"z_{{t}}={i}"), SUB, hidden=True,
           showLabel=True, label=text, labelSize=scaled(0.7), labelOrientation="right", dragMode="NONE")
    label("credit", -FW + 30, -TH + 82, "© OpenStreetMap contributors", SUB, 0.68, side="right", plain=False)
    north = [(RAIL_X, 640), (RAIL_X - 26, 588), (RAIL_X, 602), (RAIL_X + 26, 588)]
    ex("northarrow", r"\operatorname{polygon}(" + ",".join(f"({a},{b})" for a, b in north) + ")", INK,
       fill=True, fillOpacity="1", lines=False)
    label("north", RAIL_X, 568, "N", INK, 0.85, plain=False)
