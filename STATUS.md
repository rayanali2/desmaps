# DesMaps · 12 December 2026

**Native MVP verified.** Run `npm start` from the workspace, then click Run. The preset SLC → LIB changes from 479 m to 529 m after Block path and Run. [Recording](docs/desmaps.mp4) · [Portable state](dist/graph-state.json) · [Guide](README.md).

- The installed desktop launcher opened the calculator and passed its readiness check. The unsigned graph uses no embed key and nothing was published.
- `npm run build` rebuilt the cached Waterloo map and graph states. 147 vertices, 217 physical paths, 434 directed edges and 12 selectable entrances.
- `npm test` passed seven offline tests, 132 network-reduction comparisons, the native syntax probe and 40 native oracle comparisons. Campus median 1.682 s and worst 3.083 s in this sample. See [log](docs/test-log.txt) and [results](docs/native-results.json).
- [Visible Chrome 158](docs/desktop-repeat-log.txt) and [headless Chromium 149](docs/repeat-log.txt) each completed 20 consecutive trips. Headless Chrome 158 exited during longer single-session runs. The main suite uses bounded batches. [Details](docs/performance.md).
- No P0 blocker remains. This is a static demonstration. No turn instructions, public share URL or live access checks. Desktop layout only.

To verify a rebuild, run `npm run build && npm test`. To check the recorded observations offline, run `python3 -m tests.verify_native`.
