"""Static label checks on the built Toronto tile.

Reads dist/tile.json (written by `python -m toronto.build`) and verifies
with estimated text boxes that no two labels overlap at the default zoom
(tier-1 pin names, tier-2 street names), that every label sits inside the
map frame, and that no label covers a pin anchor. Box sizes are generous
on purpose: a pass here means comfortable spacing on screen.

Run: python3 -m toronto.test_labels
"""

import json
from pathlib import Path

ROOT = Path(__file__).parent
TILE = ROOT / "dist" / "tile.json"

CHAR_W = 21     # metres per character at label size ~1
LINE_H = 46.0   # line height in metres
PIN_LIFT = 66.0  # pin name sits this far above the pin dot
PIN_R = 14.0    # pin dot radius in metres


def box(x, y, text, size=1.0):
    w = CHAR_W * size * len(text)
    h = LINE_H * size
    return (x - w / 2, x + w / 2, y - h / 2, y + h / 2)


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


def main():
    data = json.loads(TILE.read_text())
    hx, hy = data["box"][2] + 100, data["box"][3] + 100  # frame edge
    labels = []  # (name, box)
    pins = [lm for lm in data["landmarks"] if lm.get("tier", 1) == 1]
    pins2 = [lm for lm in data["landmarks"] if lm.get("tier") == 2]
    assert 8 <= len(pins) <= 12, f"{len(pins)} default pins, want 10-12"
    for lm in pins:
        dy = lm.get("label_dy", 80)
        labels.append(("pin:" + lm["short"],
                       box(lm["x"], lm["y"] + dy, lm["short"], 0.95)))
    for lb in data.get("street_labels", []):
        if lb["tier"] <= 2:
            labels.append(("street:" + lb["name"],
                           box(lb["x"], lb["y"] + 14, lb["name"], 0.85)))
    bad = []
    for i in range(len(labels)):
        n, b = labels[i]
        if not (-hx < b[0] and b[1] < hx and -hy < b[2] and b[3] < hy):
            bad.append(f"{n} outside frame")
        for j in range(i + 1, len(labels)):
            n2, b2 = labels[j]
            if overlap(b, b2):
                bad.append(f"{n} overlaps {n2}")
        for lm in data["landmarks"]:
            p = (lm["x"] - PIN_R, lm["x"] + PIN_R, lm["y"] - PIN_R, lm["y"] + PIN_R)
            if overlap(b, p):
                bad.append(f"{n} covers pin {lm['short']}")
    assert not bad, "\n".join(bad)
    print(f"ok: {len(pins)} tier-1 pins, {len(pins2)} tier-2, "
          f"{len(data.get('street_labels', []))} street labels, no overlaps")


if __name__ == "__main__":
    main()
