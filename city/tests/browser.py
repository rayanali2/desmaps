"""Drive the kernel-only calculator state in headless Chrome."""

from __future__ import annotations

import asyncio
import json
import statistics
import subprocess
import time
from pathlib import Path

from city.tests.solver import City
from city.tests.stamp import stamp

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
PAGES = 4
TRIP_TIMEOUT_MS = 90000
START_GRACE_S = 5


READ_HELPERS = """
async () => {
  const readNum = (latex) => new Promise((resolve) => {
    const e = Calc.HelperExpression({latex});
    let done = false;
    const finish = () => { if (!done) { done = true; resolve(e.numericValue); } };
    e.observe('numericValue', finish);
    setTimeout(finish, 250);
  });
  const readList = (latex) => new Promise((resolve) => {
    const e = Calc.HelperExpression({latex});
    let done = false;
    const finish = () => { if (!done) { done = true; resolve(e.listValue ? Array.from(e.listValue) : e.listValue); } };
    e.observe('listValue', finish);
    setTimeout(finish, 5000);
  });
  const [h, p, r, k, l, s, g, b] = await Promise.all(
    ['h','p','r','k','l_{0}','s','g','b'].map(readNum)
  );
  let R = [], Q = [];
  if (h === 6 || h === 7) {
    [R, Q] = await Promise.all([readList('R'), readList('Q')]);
  }
  return {h, p, r, k, l, s, g, b, R, Q};
}
"""


def build_state(path: Path):
    subprocess.check_call(["python3", "-m", "city.bench", str(path)], cwd=ROOT)
    return json.loads(path.read_text())


async def load_page(page, state):
    await page.goto("https://www.desmos.com/calculator", wait_until="domcontentloaded")
    await page.wait_for_function('typeof window.Calc?.getState === "function"', timeout=60000)
    await page.evaluate("(st) => Calc.setState(st)", state)
    await page.wait_for_function(
        """() => {
          const a = Calc.expressionAnalysis;
          return a && a.h && a.r && a.s && a.g;
        }""",
        timeout=90000,
    )
    await page.wait_for_timeout(4000)
    errors = await page.evaluate(
        """() => {
          const bad = [];
          for (const [id, e] of Object.entries(Calc.expressionAnalysis)) {
            if (e && e.isError) bad.push([id, e.errorMessage || true]);
          }
          return bad;
        }"""
    )
    if errors:
        raise RuntimeError(f"expression errors after setState: {errors[:8]}")


async def set_inputs(page, s, g, b):
    await page.evaluate(
        """([s,g,b]) => Calc.setExpressions([
            {id:'s', latex:'s='+s},
            {id:'g', latex:'g='+g},
            {id:'b', latex:'b='+b},
        ])""",
        [s, g, b],
    )
    await page.wait_for_timeout(100)


async def click_go(page):
    px = await page.evaluate("Calc.mathToPixels({x:0,y:0})")
    await page.mouse.click(px["x"], px["y"] + 46)


async def poll_done(page, timeout_ms=TRIP_TIMEOUT_MS):
    t0 = time.time()
    last = None
    started = False
    while (time.time() - t0) * 1000 < timeout_ms:
        last = await page.evaluate(READ_HELPERS)
        # A previous trip can leave h=6. The click sets r=1, or s=g finishes at once.
        if last["r"] == 1 or last["p"] in (1, 2, 3, 4, 6, 7):
            started = True
        if started and last["h"] in (6, 7) and last["r"] == 0 and last["p"] in (6, 7):
            last["seconds"] = time.time() - t0
            return last
        # The first tick after loading can take about 1.5 s. h=0 before 5 s is not a failure.
        await page.wait_for_timeout(120)
    last = last or {}
    last["seconds"] = time.time() - t0
    last["timeout"] = True
    if not started and last["seconds"] < START_GRACE_S:
        last["timeout"] = True
    return last


def judge(city: City, trip, observed):
    errors = []
    s, g, b = trip["s"], trip["g"], trip.get("b", 0)
    banned = city.link_from_code(b) if b else None
    expect = city.distance(s, g, banned)
    if observed.get("timeout"):
        errors.append(f"timed out h={observed.get('h')} r={observed.get('r')} k={observed.get('k')}")
        return errors, expect
    phase = observed.get("h")
    if expect is None:
        if phase != 7:
            errors.append(f"solver has no way but phase={phase}")
        return errors, expect
    if phase != 6:
        errors.append(f"phase={phase}, solver distance {expect}")
        return errors, expect
    length = int(round(observed["l"])) if observed.get("l") is not None else None
    codes = observed.get("R") or []
    errors.extend(city.check_route(s, g, codes, length, banned))
    return errors, expect


async def run_trip(page, city, trip):
    await set_inputs(page, trip["s"], trip["g"], trip.get("b", 0))
    await click_go(page)
    observed = await poll_done(page)
    errors, expect = judge(city, trip, observed)
    return {
        "kind": trip["kind"],
        "s": trip["s"],
        "g": trip["g"],
        "b": trip.get("b", 0),
        "expect": expect,
        "phase": observed.get("h"),
        "l_0": observed.get("l"),
        "k": observed.get("k"),
        "seconds": observed.get("seconds"),
        "r_len": None if not observed.get("R") else len(observed["R"]),
        "errors": errors,
        "ok": not errors,
    }


async def run_scenario(page, city, scenario):
    kind = scenario["kind"]
    rows = []
    if kind == "change_mid_run":
        first, second = scenario["first"], scenario["second"]
        await set_inputs(page, first["s"], first["g"], first.get("b", 0))
        await click_go(page)
        # Wait until the search is actually running, then change the ends.
        t0 = time.time()
        while time.time() - t0 < 12:
            now = await page.evaluate(READ_HELPERS)
            if now["r"] == 1 and now["h"] in (1, 2, 3, 4):
                break
            await page.wait_for_timeout(80)
        await set_inputs(page, second["s"], second["g"], second.get("b", 0))
        await click_go(page)
        observed = await poll_done(page)
        trip = {"kind": kind, **second}
        errors, expect = judge(city, trip, observed)
        rows.append({
            "kind": kind, "s": second["s"], "g": second["g"], "b": second.get("b", 0),
            "expect": expect, "phase": observed.get("h"), "l_0": observed.get("l"),
            "k": observed.get("k"), "seconds": observed.get("seconds"),
            "errors": errors, "ok": not errors,
        })
        return rows
    if kind == "two_in_a_row":
        for step in (scenario["first"], scenario["second"]):
            row = await run_trip(page, city, {"kind": kind, **step})
            rows.append(row)
        return rows
    if kind == "reopen":
        first = dict(scenario["first"])
        row = await run_trip(page, city, first)
        rows.append(row)
        opened = {"kind": "reopen", "s": first["s"], "g": first["g"], "b": 0}
        rows.append(await run_trip(page, city, opened))
        return rows
    raise ValueError(kind)


async def worker(page, city, jobs, results, label):
    for job in jobs:
        if job["type"] == "trip":
            row = await run_trip(page, city, job["trip"])
            results.append(row)
            print(f"{label} {row['kind']} s={row['s']} g={row['g']} b={row['b']} "
                  f"{'PASS' if row['ok'] else 'FAIL'} {row['seconds']:.1f}s", flush=True)
        else:
            rows = await run_scenario(page, city, job["scenario"])
            results.extend(rows)
            for row in rows:
                print(f"{label} {row['kind']} s={row['s']} g={row['g']} b={row['b']} "
                      f"{'PASS' if row['ok'] else 'FAIL'} {row['seconds']:.1f}s", flush=True)


async def run_browser(catalog, state):
    from playwright.async_api import async_playwright

    city = City()
    jobs = [{"type": "trip", "trip": t} for t in catalog["trips"] if t["kind"] != "reopen_closed"]
    jobs += [{"type": "scenario", "scenario": s} for s in catalog["scenarios"]]
    buckets = [[] for _ in range(PAGES)]
    for i, job in enumerate(jobs):
        buckets[i % PAGES].append(job)

    results = []
    t0 = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        pages = []
        for _ in range(PAGES):
            page = await browser.new_page(viewport={"width": 1400, "height": 900})
            pages.append(page)
        # setState of the packed city is heavy; load pages one after another.
        for page in pages:
            await load_page(page, state)
        buckets_results = [[] for _ in range(PAGES)]
        await asyncio.gather(*[
            worker(pages[i], city, buckets[i], buckets_results[i], f"p{i+1}") for i in range(PAGES)
        ])
        for part in buckets_results:
            results.extend(part)
        await browser.close()
    return results, time.time() - t0


def summarise(results):
    by_kind = {}
    for row in results:
        slot = by_kind.setdefault(row["kind"], {"pass": 0, "fail": 0, "n": 0})
        slot["n"] += 1
        slot["pass" if row["ok"] else "fail"] += 1
    times = [r["seconds"] for r in results if r.get("seconds") is not None]
    lengths = [(r.get("expect") or 0, r.get("seconds") or 0) for r in results if r.get("ok")]
    buckets = {"short_<5km": [], "mid_5_15km": [], "long_>15km": []}
    for dist, sec in lengths:
        if dist < 50000:
            buckets["short_<5km"].append(sec)
        elif dist < 150000:
            buckets["mid_5_15km"].append(sec)
        else:
            buckets["long_>15km"].append(sec)
    timing = {}
    for name, xs in buckets.items():
        if xs:
            timing[name] = {"n": len(xs), "median": statistics.median(xs), "worst": max(xs)}
    fails = [r for r in results if not r["ok"]]
    fails.sort(key=lambda r: (r.get("expect") is None, r.get("expect") or 0, r["s"], r["g"]))
    return {
        "by_kind": by_kind,
        "pass": sum(1 for r in results if r["ok"]),
        "fail": len(fails),
        "n": len(results),
        "timing": timing,
        "median_s": statistics.median(times) if times else None,
        "worst_s": max(times) if times else None,
        "failures": fails,
    }


def main():
    OUT.mkdir(exist_ok=True)
    mark = stamp()
    state_path = OUT / "bench-state.json"
    state = build_state(state_path)
    from city.tests.catalog import build

    catalog = build()
    (OUT / "catalog.json").write_text(json.dumps(catalog, indent=2))
    results, wall = asyncio.run(run_browser(catalog, state))
    summary = summarise(results)
    report = {"stamp": mark, "wall_seconds": wall, "summary": summary, "results": results}
    (OUT / "browser.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({"stamp": mark, "wall_seconds": wall, "summary": {k: summary[k] for k in summary if k != "failures"}, "failures": summary["failures"]}, indent=2))
    raise SystemExit(0 if summary["fail"] == 0 else 1)


if __name__ == "__main__":
    main()
