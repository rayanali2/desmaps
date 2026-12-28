"""Build the whole-city Desmos graph.

    python3 -m city.build [--preset "Yorkdale:The Beaches"]

Reads the packed network, its cells and the simplified layers in city/data and
writes city/dist/graph-state.json. Pure standard library; nothing is fetched.
"""

import gzip
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

from runtime.compiler import Graph, cases, vec

from . import draw as drawing
from . import kernel, pack

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
LIMIT = 3_950_000  # bytes; Desmos refuses to save files a little above 4 MB
PRESET = ("Yorkdale", "The Beaches")

# Pins in order of importance: (name in the data, tag it must carry, map label).
PINS = [
    ("CN Tower", "tourism", "CN Tower"),
    ("Toronto Zoo", "tourism", "Toronto Zoo"),
    ("York University, Keele Campus", "amenity", "York University"),
    ("Scarborough Town Centre", "shop", "Scarborough Town Centre"),
    ("High Park", "leisure", "High Park"),
    ("Humber Polytechnic - North Campus", "amenity", "Humber Polytechnic"),
    ("Yorkdale Shopping Centre", "shop", "Yorkdale"),
    ("The Beaches", "place", "The Beaches"),
    ("Aga Khan Museum", "tourism", "Aga Khan Museum"),
    ("North York City Centre", "place", "North York Centre"),
    ("CF Sherway Gardens", "shop", "Sherway Gardens"),
    ("Casa Loma", "building", "Casa Loma"),
    ("Toronto Union Station", "railway", "Union Station"),
    ("CF Fairview Mall", "shop", "Fairview Mall"),
    ("Guild Park and Gardens", "leisure", "Guild Park"),
    ("Evergreen Brick Works", "tourism", "Evergreen Brick Works"),
    ("Royal Ontario Museum", "tourism", "Royal Ontario Museum"),
    ("Distillery District", "tourism", "Distillery District"),
    ("Colonel Samuel Smith Park", "leisure", "Colonel Samuel Smith Park"),
    ("Edwards Gardens", "leisure", "Edwards Gardens"),
    ("BMO Field", "leisure", "BMO Field"),
    ("Downsview Park", "leisure", "Downsview Park"),
    ("Art Gallery of Ontario", "tourism", "Art Gallery of Ontario"),
    ("CF Toronto Eaton Centre", "shop", "Eaton Centre"),
    ("Scotiabank Arena", "leisure", "Scotiabank Arena"),
    ("Seneca Polytechnic", "amenity", "Seneca Polytechnic"),
    ("The Village at Black Creek", "tourism", "Black Creek Village"),
    ("Centennial College - Progress Campus", "amenity", "Centennial College"),
    ("Rouge Park", "place", "Rouge Park"),
]
DISTRICTS = ["Etobicoke", "North York", "Scarborough", "York", "East York"]
# Metres that keep a district's name off Scarborough Town Centre and Highway 427.
NUDGE = {"Scarborough": (0, -2500), "Etobicoke": (2300, 700)}
# Neighbouring towns, written clear of the highways inside their own borders.
AROUND = {"Mississauga": (-1500, 9300), "Vaughan": (7600, 27200), "Markham": (26900, 28700),
          "Pickering": (46600, 30200)}
HOME = (19700, 15436)  # the widest view stays inside the supplied map extract
QUARTERS = 125  # neighbourhood names kept
# These get the room first; the rest follow by how much the map data says of them.
KNOWN = """Downsview,Don Mills,Leaside,Rexdale,Weston,Mimico,Malvern,Agincourt,Leslieville,Parkdale,
The Junction,Riverdale,Long Branch,Thorncliffe Park,West Hill,Forest Hill,Lawrence Park,Yorkville,The Annex,
Willowdale,Newtonbrook,Bayview Village,Birchcliff,Guildwood Village,Highland Creek,Morningside Heights,
Islington Village,Markland Woods,Humber Summit,Jane and Finch,Mount Dennis,York Mills,Swansea,L'Amoreaux,
Wexford,Woburn,Cliffside,Port Lands,Chinatown,Cabbagetown,Kensington Market,Liberty Village,Corktown,
Little Italy,Greektown,Davisville,Port Union,Alderwood,New Toronto,Roncesvalles,Koreatown,Bendale,
Scarborough Village,Emery,The Kingsway,Thistletown,Hillcrest Village,Regent Park,Harbourfront,
Financial District,Flemingdon Park,Crescent Town""".replace("\n", "").split(",")
COLLECTORS = 60  # through streets that get a name when zoomed in


# ---- placing names ---------------------------------------------------------


def turned(x, y, half, tall, degrees):
    """Corners of a text box centred on x, y."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return [(x + a * half * c - b * tall * s, y + a * half * s + b * tall * c)
            for a, b in ((1, 1), (-1, 1), (-1, -1), (1, -1))]


def apart(p, q):
    """True when two convex boxes have a line between them."""
    for shape in (p, q):
        for (ax, ay), (bx, by) in zip(shape, shape[1:3]):
            nx, ny = by - ay, ax - bx
            u, v = [x * nx + y * ny for x, y in p], [x * nx + y * ny for x, y in q]
            if max(u) < min(v) or max(v) < min(u):
                return True
    return False


class Space:
    """Names already on the map, in city metres; one check per zoom level."""

    def __init__(self):
        self.items = []

    def fits(self, boxes, level, high=drawing.LEVELS - 1, name=None, spread=0):
        z = drawing.scale(level)
        shapes = [turned(x * z, y * z + up, half, tall, turn) for x, y, up, half, tall, turn in boxes]
        for low, top, other, same in self.items:
            if low > high or top < level:
                continue
            zz = z  # farther in, everything only moves apart
            if same == name and name and math.dist(boxes[0][:2], other[0][:2]) * zz < spread:
                return False
            for x, y, up, half, tall, turn in other:
                x, y = x * zz, y * zz + up
                for s, b in zip(shapes, boxes):
                    if abs(x - s_mid(s)[0]) > half + b[3] + 60 or abs(y - s_mid(s)[1]) > half + b[3] + 60:
                        continue
                    if not apart(s, turned(x, y, half, tall, turn)):
                        return False
        return True

    def add(self, boxes, level, high=drawing.LEVELS - 1, name=None):
        self.items.append((level, high, boxes, name))


def s_mid(shape):
    return (shape[0][0] + shape[2][0]) / 2, (shape[0][1] + shape[2][1]) / 2


def find(named, name, tag):
    hits = [(t, x, y) for t, x, y in named if t["name"] == name and tag in t]
    return max(hits, key=lambda r: len(r[0])) if hits else None


def places(net, city, layers):
    x0, y0 = city["origin"]
    named = [(t, x - x0, y - y0) for t, x, y in net["named"]]
    flat = [(v // 10**5, v % 10**5) for row in city["nodes"] for v in row]

    def snap(x, y):
        close = [i for i, p in enumerate(flat) if abs(p[0] - x) < 900 and abs(p[1] - y) < 900]
        i = min(close, key=lambda i: math.dist(flat[i], (x, y)))
        return dict(node=i + 1, x=flat[i][0], y=flat[i][1])

    space, last = Space(), drawing.LEVELS - 1
    names = []

    def text(words, x, y, size, color, lows, high=last, must=False):
        half = drawing.text_width(words, size) / 2
        for low in lows:
            boxes = [(x, y, 0, half + 8, 20 * size + 4, 0)]
            if must or space.fits(boxes, low, high):
                space.add(boxes, low, high)
                names.append(dict(text=words, x=round(x), y=round(y), size=size, color=color,
                                  low=low, high=high, half=half))
                return True
        return False

    for name in DISTRICTS:
        t, x, y = find(named, name, "place")
        dx, dy = NUDGE.get(name, (0, 0))
        text(name.upper(), x + dx, y + dy, 1.0, drawing.SUB, [0], 1, must=True)
    text("Lake Ontario", 30500, 4200, 1.1, "#6C95AE", [0], 1, must=True)
    for name, x, y in layers["towns"]:
        if name in AROUND:
            # Keep the town's name in the widest view, on its own side of the border.
            x, y = AROUND[name]
            text(name, x, y, 0.9, "#8A9AA5", [0], 2, must=True)

    def pin_boxes(x, y, words, size, lift, ring):
        half = drawing.text_width(words, size) / 2
        return [(x, y, lift, half + 8, 20 * size + 3, 0), (x, y, 0, ring, ring, 0)], half

    pins = []
    for i, (name, tag, short) in enumerate(PINS):
        hit = find(named, name, tag)
        assert hit, name
        spot = snap(hit[1], hit[2])
        for low in range(0 if i < 12 else 1, last + 1):
            for lift in (46, -46):
                boxes, half = pin_boxes(spot["x"], spot["y"], short, 0.86, lift, 16)
                if space.fits(boxes, low):
                    space.add(boxes, low)
                    pins.append(dict(spot, name=short, text=short, size=0.86, low=low, named=low,
                                     lift=lift, half=half))
                    break
            else:
                continue
            break
        else:
            raise AssertionError("no room for " + name)

    stops = {}
    for t, x, y in named:
        if t.get("railway") == "station" and t.get("station") in ("subway", "light_rail"):
            stops.setdefault((t["name"]), []).append((t["station"] != "subway", x, y))
    stations = []
    for name, rows in sorted(stops.items(), key=lambda r: min(r[1])[0]):
        _, x, y = min(rows)
        spot = snap(x, y)
        if any(p["node"] == spot["node"] for p in pins + stations) or name == "Union":
            continue
        for low in range(3, last + 1):
            for lift in (36, -36):
                boxes, half = pin_boxes(spot["x"], spot["y"], name, 0.74, lift, 12)
                if space.fits(boxes, low):
                    break
            else:
                continue
            break
        space.add(boxes, low)
        stations.append(dict(spot, name=name, text=name, size=0.74, low=3, named=low, lift=lift, half=half))

    taken = {p["name"] for p in pins + stations} | set(DISTRICTS)
    quarters = [(t, x, y) for t, x, y in named if t.get("place") in ("neighbourhood", "quarter")]
    rank = {name: i for i, name in enumerate(KNOWN)}
    quarters.sort(key=lambda r: (rank.get(r[0]["name"], 99), -len(r[0]), r[0]["name"]))
    near = pins + stations
    for t, x, y in quarters:
        if t["name"] in taken or len(near) >= len(pins) + len(stations) + QUARTERS:
            continue
        taken.add(t["name"])
        text(t["name"], x, y, 0.84, drawing.INK, range(1, last + 1))
        near = near + [dict(name=t["name"], x=round(x), y=round(y), node=0)]

    streets, extra = [], 0
    for name, main, length, spots in layers["streets"]:
        if not main:
            if extra >= COLLECTORS:
                continue
            extra += 1
        words = re.sub(r" (Street|Avenue|Road|Boulevard|Drive)$", "", name)
        size = 0.72 if main else 0.66
        half = drawing.text_width(words, size) / 2
        groups = []
        for x, y, turn in spots:
            turn = (turn + 90) % 180 - 90
            for group in groups:
                if abs((turn - group["turn"] + 90) % 180 - 90) < 9:
                    group["spots"].append((x, y))
                    break
            else:
                groups.append(dict(turn=turn, spots=[(x, y)]))
        for group in sorted(groups, key=lambda s: -len(s["spots"]))[:2 if main else 1]:
            kept, turn = [], group["turn"]
            for low in range(2 if main else 4, last + 1):
                # Middle of the street first, then outward.
                order = sorted(group["spots"], key=lambda s: math.dist(s, group["spots"][len(group["spots"]) // 2]))
                for x, y in order:
                    boxes = [(x, y, 0, half + 10, 17 * size + 3, turn)]
                    if space.fits(boxes, low, name=name, spread=1300):
                        space.add(boxes, low, name=name)
                        kept.append((x, y, low))
            if kept:
                reach = half * abs(math.cos(math.radians(turn))) + 10
                streets.append(dict(text=words, size=size, half=reach, turn=turn, spots=kept))
    return dict(pins=pins, stations=stations, near=near, names=names, streets=streets)


# ---- the graph -------------------------------------------------------------


def controls(ex):
    """Buttons only leave a request; the ticker carries it out.

    The calculator recompiles every click action whose formula mentions a
    changed value, so a button holding the whole search step would slow each
    tick. i_t = 1 asks for one step, i_t = 2 for closing or opening a path.
    """
    ex("request", "i_{t}=0")
    ex("manual", "S=" + cases(r"r=1:r\to 0", r"p<5:i_{t}\to 1"))
    ex("run", "G=" + cases(r"r=1:r\to 0", r"0<p<5:r\to 1", r"(h\to 0,r\to 1)"))
    ex("togglepath", r"M=\left\{n_{x}+b>0:i_{t}\to 2\right\}")
    ex("reset", r"Z=h\to 0,r\to 0,k\to 0,j\to 1,l_{0}\to 0,i_{t}\to 0,R\to [],Q\to []")


TICK = cases(
    "r=1:" + cases(r"h>5:r\to 0", "A"),
    r"i_{t}=1:(A,i_{t}\to 0)",
    "i_{t}=2:B_{m}",
)


def readouts(ex):
    ex("reached", r"n_{o}=\operatorname{total}(\left\{O<f:1,0\right\})")
    ex("minutes", r"l_{t}=\operatorname{round}(l_{0}/780)")
    ex("hours", r"l_{h}=\operatorname{floor}(l_{t}/60)")
    ex("rest", r"l_{n}=\operatorname{mod}(l_{t},60)")
    ex("km", r"l_{k}=\operatorname{round}(l_{0}/10^{4},1)")
    ex("target", "q=" + cases("p=6:" + cases(
        r"\operatorname{length}(Q)>0:Q[\operatorname{ceil}(\operatorname{length}(Q)/2)]", "0"), "0"))
    ex("nextstep", "n_{x}=" + cases("p=6:" + cases("b=0:" + cases("q>0:1", "0"), "0"),
                                    "p=7:" + cases("b>0:1", "0"), "0"))
    keep = lambda new, old: cases("p=6:" + cases(f"b=0:{new}", old), old)
    ex("toggleclosure", r"B_{m}=(Z,b\to " + cases("b=0:q", "0")
       + r",o_{p}\to " + keep("10^{5}s+g", "o_{p}") + r",o_{l}\to " + keep("l_{0}", "o_{l}")
       + r",W\to " + keep("R", "W") + ")")
    ex("compare", "o_{c}=" + cases("b>0:" + cases("o_{p}=10^{5}s+g:1", "0"), "0"))
    ex("extra", r"o_{d}=\operatorname{round}((l_{0}-o_{l})/10)")


def build(preset=PRESET):
    net, cells = pack.load()
    city = pack.compile_city(net, cells)
    with gzip.open(pack.DATA / "layers.json.gz", "rt", encoding="utf-8") as f:
        layers = json.load(f)
    marks = places(net, city, layers)
    by_name = {p["name"]: p for p in reversed(marks["near"]) if p["node"]}
    start, goal = (int(p) if p.isdigit() else by_name[p]["node"] for p in preset)

    xs, ys = zip(*layers["city"])
    marks["centre"] = HOME
    marks["far"] = [max(max(v) - c, c - min(v)) + 400 for v, c in zip((xs, ys), HOME)]
    reach = [max(0, c - h / drawing.scale(3)) for c, h in zip(marks["far"], (drawing.FW, drawing.TH))]
    marks["slots"] = drawing.slots_needed(city["boxes"], 3, marks["centre"], reach)
    kind = []
    for i, (a, b, _, k, _) in enumerate(net["links"]):
        if city["cell"][a] != city["cell"][b]:
            kind += [pack.group(k) + 1] * len(city["shape"][i]) + [0]
    assert len(kind) == len(city["cross_stream"])
    marks["cross_kind"] = kind
    lists, _ = pack.chunk(city["nodes"])
    offsets = [sum(map(len, lists[:i])) for i in range(len(lists))]
    marks["node_lists"] = list(zip(offsets, map(len, lists)))

    g = Graph()
    ex = g.expr
    g.viewport = (-drawing.HW, drawing.HW, -drawing.HW / drawing.ASPECT, drawing.HW / drawing.ASPECT)
    g.note("title", "DesMaps   /   Toronto  •  the whole city on foot")
    g.note("help", "1   Click the map for A, then again for B.\n"
                   "2   Press Run.\n"
                   "3   Press Block path, then Reroute.\n"
                   "Use − / ＋ to zoom and the arrows to move. ⌂ shows the whole city.")
    g.note("legend", "The same controls as actions: run or pause, step, reset.")
    ex("play", "G", "#1559F7")
    ex("single", "S", "#446079")
    ex("clear_", r"Z,a\to 0", "#446079")
    g.note("creditnote", "© OpenStreetMap contributors\nhttps://www.openstreetmap.org/copyright\n"
                         "Demonstration — not walking guidance.")
    g.folder("inputs", "Inputs   /   s start · g goal · z zoom level · c centre")
    for key, latex, low, high in (("s", f"s={start}", 1, city["total"]), ("g", f"g={goal}", 1, city["total"]),
                                  ("level", "z_{t}=0", 0, drawing.LEVELS - 1)):
        ex(key, latex, slider=dict(hardMin=True, hardMax=True, min=str(low), max=str(high), step="1"))
    ex("cx", f"c_{{x}}={marks['centre'][0]}")
    ex("cy", f"c_{{y}}={marks['centre'][1]}")
    ex("b", "b=0")
    g.folder("actions", "Actions   /   run · step · reset")
    controls(ex)
    g.folder("machine", "Memory   /   distances · route · open cell")
    kernel.state(ex, start, goal, len(city["border"]))
    g.folder("network", "Network   /   junctions · links · street shapes of 64 cells")
    m, spans = kernel.tables(ex, city)
    g.folder("search", "Search   /   border network, then cell by cell")
    kernel.search(ex, m, spans, city["slots"])
    g.folder("readouts", "Readouts   /   length · time · which path to close")
    readouts(ex)
    drawing.draw(g, city, layers, marks)
    ids = [row["id"] for row in g.rows]
    assert len(ids) == len(set(ids)), {i for i in ids if ids.count(i) > 1}
    for row in g.rows:
        # A plain formula draws nothing, so its colour is only weight.
        if row["type"] == "expression" and not {"label", "pointSize", "lines", "slider"} & set(row) \
                and row.get("folderId"):
            row.pop("color", None)
    state = g.state()
    state["expressions"]["ticker"] = dict(
        handlerLatex=TICK, minStepLatex="0", playing=True)
    return state, marks, city


def check(state):
    """Things the calculator would only complain about after loading."""
    seen, twice = {}, []
    for row in state["expressions"]["list"]:
        latex = row.get("latex", "")
        hit = re.match(r"^([A-Za-z](?:_\{[^{}]*\})?)(?:\([a-z,]*\))?=", latex)
        if hit:
            if hit[1] in seen:
                twice.append((hit[1], seen[hit[1]], row["id"]))
            seen[hit[1]] = row["id"]
        for part in re.findall(r"\[([-\d.,]+)\]", latex):
            assert part.count(",") < 10000, row["id"]
        assert len(latex) < 2000 or "folderId" in row, row["id"] + " must sit in a folder"
        assert row["type"] != "folder" or row["collapsed"]
        if "=" not in latex.split("\\left\\{")[0] and row.get("pointSize"):
            assert row.get("dragMode") == "NONE", row["id"]
    assert not twice, twice


def main():
    preset = PRESET
    if "--preset" in sys.argv:
        preset = tuple(sys.argv[sys.argv.index("--preset") + 1].split(":"))
    state, marks, city = build(preset)
    check(state)
    text = json.dumps(state, separators=(",", ":"), ensure_ascii=False)
    size = len(text.encode())
    DIST.mkdir(exist_ok=True)
    (DIST / "graph-state.json").write_text(text)
    weight = defaultdict(int)
    for row in state["expressions"]["list"]:
        weight[row.get("folderId", "top")] += len(json.dumps(row, separators=(",", ":"), ensure_ascii=False).encode()) + 1
    info = dict(bytes=size, limit=LIMIT, expressions=len(state["expressions"]["list"]), preset=preset,
                slots=marks["slots"], pins=len(marks["pins"]), stations=len(marks["stations"]),
                names=len(marks["names"]), streets=len(marks["streets"]),
                street_spots=sum(len(s["spots"]) for s in marks["streets"]), near=len(marks["near"]),
                folders=dict(weight))
    (DIST / "info.json").write_text(json.dumps(info, indent=1) + "\n")
    print(json.dumps(info))
    assert size <= LIMIT, f"{size} bytes is over {LIMIT}"


if __name__ == "__main__":
    main()
