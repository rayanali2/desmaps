"""Run offline packed-data checks and the calculator trip suite.

    python3 -m city.tests offline
    ../qa/bin/python -m city.tests browser
    ../qa/bin/python -m city.tests
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from city.tests.stamp import stamp

OUT = Path(__file__).resolve().parent / "out"


def run_offline():
    from city.tests.browser import build_state
    from city.tests.offline import run

    OUT.mkdir(exist_ok=True)
    state_path = OUT / "bench-state.json"
    build_state(state_path)
    report = run(str(state_path))
    (OUT / "offline.json").write_text(json.dumps(report, indent=2))
    print("offline", "ok" if report["ok"] else "FAIL", report["stamp"])
    for key in ("lists", "links", "shortcuts", "overlay"):
        fails = report[key]["failures"]
        print(f"  {key}: {len(fails)} failures")
        for item in fails[:8]:
            print("   ", item)
    return report["ok"]


def run_browser():
    from city.tests.browser import main as browser_main

    try:
        browser_main()
        return True
    except SystemExit as e:
        return e.code == 0


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    print("stamp", stamp())
    ok = True
    if mode in ("all", "offline"):
        ok = run_offline() and ok
    if mode in ("all", "browser"):
        ok = run_browser() and ok
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
