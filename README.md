# DesMaps · Waterloo campus walks

**[Open DesMaps in Desmos](https://www.desmos.com/calculator/4jzkzljn1f) and click Run.** To load the local copy instead, run `npm start`. The preset goes from Student Life Centre to Dana Porter Library. Click **Block path**, then **Reroute**. A red closure near QNC changes the blue route from **479 m · 6.1 min** to **529 m · 6.8 min**.

[Watch the actual 31-second demo](docs/desmaps.mp4) · [Open the portable state](dist/graph-state.json) · [Import instructions](dist/IMPORT.md) · [Native test evidence](docs/native-results.json)

![The Desmos calculator showing the blue SLC to LIB route](docs/route.png)

## All of Toronto

**[Open the city map in Desmos](https://www.desmos.com/calculator/fdm2dwstgx) and click Run.** The whole city in one graph: 55,483 junctions, with the exact shortest walk found inside the calculator. The preset walks 17.6 km from Yorkdale to The Beaches in about eight seconds. Click anywhere on the map to move A and B.

![A walk across Toronto after a path is closed](docs/city-public-1440.png)

[How it works, what was checked and its limits](docs/city.md)

## Downtown Toronto

**[Open the Toronto map in Desmos](https://www.desmos.com/calculator/me5b2q2y7f) and click Run.** It covers downtown from Spadina to Sherbourne with 4,733 junctions and 14,620 directed links, all searched inside the calculator. The preset walks from the CN Tower to St. Lawrence Market: **1,698 m** in about five seconds, or **1,704 m** after **Block path** and **Reroute**.

![The Toronto map after a reroute past a closed path](docs/toronto-public-reroute.png)

Use the + and − buttons to zoom and the arrows to pan. ⌂ returns to the full map. Scrolling and dragging leave it in place. Rebuild with `python3 -m toronto.build`, which uses the bundled map data and writes [toronto/dist/graph-state.json](toronto/dist/graph-state.json). [What it would take to cover all of Toronto, Ontario and Canada](docs/expansion.md).

The rest of this page describes the Waterloo map.

## Open and explore

1. On this Mac, double-click [DesMaps.command](DesMaps.command) or run `npm start` in this folder. The dependencies are installed here. In a fresh checkout install Node.js 20+, run `npm ci` and use installed Chrome or run `npx playwright install chromium`. The calculator site needs internet access. The launcher uses a temporary profile.
2. Click a pin for A, the green start, and another for B, the purple end. The trip bar at the top names both and highlights the one the next pin will set. Click **Start** or **End** to choose. **⇄** swaps them. Open **Places** for full names and node IDs.
3. Press **Run**. Pale blue dots mark explored vertices and gold marks the next vertex. Blue segments appear as the calculator follows the chosen path backward. Pause and click **Step** to advance once. From Ready, the first Step initializes the search. **Reset** clears search progress and retains the endpoints, mode and closure.
4. When a route is found, click **Block path**, or the **Block here** marker on the map, to close one path on it in both directions. The old route stays as a thin line. Press **Reroute** to see the detour and the extra distance. **Reopen path** undoes it.
5. The graph closes path 51 when the route uses it. Otherwise it takes the middle path on the route that has a way around. Before a route is found, **Block path** does nothing.
6. Choose **A\*** or **Dijkstra**, then press Run. The **Inputs** folder contains integer sliders for the start (s), goal (g), closure (b, zero for open) and mode (m, one for A*).

Use the arrows beside G, S and Z in the expression list as alternative controls. Leave the native ticker playing. Grant playback if your browser pauses animations. The viewport is locked, so scrolling, pinching and dragging leave the map in place. The layout was tested at 1280 × 800 and 1500 × 940 with the sidebar open. Text and pins scale with the window. Keep the sidebar open. Hiding it crops the top and bottom of the sheet, and showing it again restores them. To zoom on purpose, open Graph Settings (the wrench), then More Options, and clear **Lock Viewport**.

## What runs where

The [portable graph](dist/graph-state.json) contains the entire network, equations, Actions, labels, drawing geometry and ticker. **Desmos owns the inputs, search, predecessor chain, route, distance and estimated walking time.** A* and Dijkstra share one native search loop. The calculator updates whole lists from the previous tick. There are no prepared route answers. The [launcher](demo/open.mjs) loads the state once, checks readiness and waits for the window to close. No local service or per-tick JavaScript is involved.

The [map pipeline](scripts/network.py) converts real campus paths into 147 vertices and 434 directed edges representing 217 physical paths. The 12 pins are mapped entrances. The [compiler](runtime/compiler.py) writes sparse adjacency lists and [native rendering expressions](runtime/map.py). The [independent Python solver](reference/oracle.py) is confined to verification. Read [the algorithm walkthrough](docs/architecture.md) alongside the [exact expressions](dist/expressions.txt).

## Reproduce the build and evidence

Run from the project root with Python 3.11+ and the Node dependencies above. No Python packages or additional OSM requests are needed.

```sh
npm run build
npm test
```

The build uses the bundled cache and creates the graph states, expression manifest and [checksums](dist/SHA256SUMS). The test command runs the offline reference checks, network reduction check, native syntax probe and browser suite. Allow about 100 seconds on the tested Mac. To recheck the saved observations offline, run `python3 -m tests.verify_native`. To regenerate the recording with FFmpeg and libx264 installed, run `npm run record`.

| Evidence | Observed result |
| --- | --- |
| [Reference tests](tests/test_reference.py) | 8 tests passed, including 550 synthetic and 48 campus comparisons against Bellman–Ford |
| [Geometry reduction](scripts/network_check.py) | All 132 ordered distinct entrance pairs preserved within 2.73 × 10⁻⁹ m |
| [Native probe](docs/native-probe.md) | Round-trip, index, list replacement, simultaneous actions, clickable point and conditional ticker passed |
| [Native browser suite](docs/test-log.txt) | 260 campus expressions accepted. 42 route checks passed across four graphs, including 31 campus queries |
| [Layout check](tests/layout.mjs) | Drawn control shapes stay on the paper and clear of the calculator buttons at both sizes. Wheel, pinch and drag input leaves them in place |

[Performance and limitations](docs/performance.md) separate browser timings from reference tests. [Demo script](docs/demo.md) includes fixture commands and key clicks. [Status](STATUS.md) records browser compatibility observations.

## Map scope and license

[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The [data notes](docs/data.md) document the cached extract, transformation, exclusions and verified entrances. The [MIT license](LICENSE) applies to original code. Desmos and third-party materials remain under their respective terms.

This is a technical demonstration for a clipped campus core. Distances follow the included paths and times assume 1.3 m/s. It cannot check construction, access, stairs, safety or live conditions. The closure is simulated.
