# DesMaps · 28 December 2026

**Redesigned, verified and published.** Open [DesMaps in Desmos](https://www.desmos.com/calculator/4jzkzljn1f) or run `npm start`, then click Run, Block path and Reroute. The preset SLC → LIB changes from 479 m to 529 m. [Recording](docs/desmaps.mp4) · [Portable state](dist/graph-state.json) · [Guide](README.md).

- The trip bar names A and B and highlights the one the next pin sets. The main button reads Run, Pause, Resume, Reroute or Run again. Block path turns solid red when a route is ready to block.
- Block now closes a path on the current route. It used to close path 51 whatever the trip was. The old route stays visible and the footer shows the extra distance. Before a route is found, Block does nothing.
- Text, pins and strokes scale with the paper. [1280 × 800](docs/route-1280.png) and [1500 × 940](docs/route.png) share the same framing. The scaling uses the calculator's `width` and `height` values, which are version-sensitive.
- Scrolling no longer moves or zooms the map. The graph uses Desmos's own Lock Viewport setting, with no script. Pinch and drag are ignored too, and the zoom buttons are hidden. Clicks and window resizing still work. The build adds one key to each graph state. Rows and ticker are unchanged.
- Keep the sidebar open. Hiding it crops the trip bar and Run controls, as before, but the lock means zooming out no longer helps. Showing the sidebar restores them.
- `npm run build` rebuilt the cached map and graph states. Network data and the search, relaxation, trace and ticker formulas are unchanged.
- Every part of `npm test` passed, run at the same time rather than in sequence: eight offline tests, 132 network-reduction comparisons, the native probe, the layout and scroll-lock check at both sizes and 42 native oracle comparisons. Campus median 1.701 s and worst 3.084 s. See [log](docs/test-log.txt) and [results](docs/native-results.json).
- [Headless Chrome 159](docs/repeat-log.txt) completed 20 consecutive trips before the lock was added. The recording also predates it and shows the zoom buttons. These automated checks were headless. The visible-browser log is from 12 December and predates this layout. [Details](docs/performance.md).
- The lock was saved to the existing public graph on 28 December and checked signed out at [1280 × 800](docs/public-locked-1280.png) and [1500 × 940](docs/public-locked-1500.png): SLC → LIB 479 m, path 51 closed, 529 m, with wheel input ignored at each stage. All 289 rows and the ticker are identical to the previous public version, and their formulas and click actions match [graph-state.json](dist/graph-state.json). SHA-256 `de6c77486d807a1ab7894e71f2cd636c31cf7237b783692edf98562e31bcb303`. Rebuilding does not update the public graph.
- Choosing the same entrance twice gives one A/B badge and a zero-distance walk.
- Static demonstration, desktop only. No turn instructions or live access checks.

To verify a rebuild, run `npm run build && npm test`. To check the recorded observations offline, run `python3 -m tests.verify_native`.

## All of Toronto

**Published.** [Toronto in Desmos](https://www.desmos.com/calculator/fdm2dwstgx), saved as its own graph on 28 December. The Waterloo and downtown graphs were not changed.

- Checked signed out in Chrome at 1440 × 900: Run, Block path, Reroute, zoom, pan and five trips from 0.9 to 52 km. At 1280 × 800 only the opening view was checked on the public graph. [Reroute](docs/city-public-1440.png) · [Opening view](docs/city-public-1280.png).
- All 52 calculator trips matched a separate solver exactly. [Details, times and limits](docs/city.md).
- Desktop only. Phones, Safari and slower computers were not tested.

## Downtown Toronto

**Published.** [Toronto in Desmos](https://www.desmos.com/calculator/me5b2q2y7f), saved as a separate graph. The Waterloo graph was not changed.

- Checked signed out in Chrome at 1440 × 900 on 28 December: Run gives 1,698 m, Block path and Reroute give 1,704 m, a pin click sets A, + zooms, and wheel and drag input leave the map in place. At 1280 × 800 only the opening view was checked. [Opening view](docs/toronto-public-1280.png) · [Reroute](docs/toronto-public-reroute.png).
- The public graph has the same 871 rows as the build. Six starting lists differ only because Desmos saved them written out as numbers.
- Before publishing, 26 of 26 random landmark trips matched a separate Dijkstra solver within 2%.
- Step and Reset are small at 1280 × 800 with the side panel open. Hide the panel for a larger map.
- Desktop only. Phones, Safari and slower laptops were not tested. Distances were not checked on the ground.
