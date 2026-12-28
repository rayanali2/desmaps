# DesMaps · 28 December 2026

**Redesigned, verified and published.** Open [DesMaps in Desmos](https://www.desmos.com/calculator/4jzkzljn1f) or run `npm start`, then click Run, Block path and Reroute. The preset SLC → LIB changes from 479 m to 529 m. [Recording](docs/desmaps.mp4) · [Portable state](dist/graph-state.json) · [Guide](README.md).

- The trip bar names A and B and highlights the one the next pin sets. The main button reads Run, Pause, Resume, Reroute or Run again. Block path turns solid red when a route is ready to block.
- Block now closes a path on the current route. It used to close path 51 whatever the trip was. The old route stays visible and the footer shows the extra distance. Before a route is found, Block does nothing.
- Text, pins and strokes scale with the paper. [1280 × 800](docs/route-1280.png) and [1500 × 940](docs/route.png) share the same framing. The scaling uses the calculator's `width` and `height` values, which are version-sensitive.
- `npm run build` rebuilt the cached map and graph states. Network data and the search, relaxation, trace and ticker formulas are unchanged.
- `npm test` passed eight offline tests, 132 network-reduction comparisons, the native probe, the layout check at both sizes and 42 native oracle comparisons. Campus median 1.700 s and worst 3.087 s. See [log](docs/test-log.txt) and [results](docs/native-results.json).
- [Headless Chrome 159](docs/repeat-log.txt) completed 20 consecutive trips. These automated checks were headless. The visible-browser log is from 12 December and predates this layout. [Details](docs/performance.md).
- The project lead published the graph and checked it signed out at 1280 × 800: SLC → LIB 479 m, path 51 closed, 529 m. The state served by the link was compared with [graph-state.json](dist/graph-state.json). All 289 rows, formulas, click actions and the ticker match. SHA-256 `75713b0a47b107411017bc0df547ac11afbb38d52fb97141ed49cf90f9ab9596`. Rebuilding does not update the public graph.
- Choosing the same entrance twice gives one A/B badge and a zero-distance walk.
- Static demonstration, desktop only. No turn instructions or live access checks.

To verify a rebuild, run `npm run build && npm test`. To check the recorded observations offline, run `python3 -m tests.verify_native`.
