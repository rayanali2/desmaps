# Verification report · 28 December 2026

The public graphing calculator accepted all 260 campus expressions and 203 expressions in each of three synthetic states. The [native results](native-results.json) contain the SHA-256 digest of each tested state, browser, original inputs, effective phase, ticks, explored count, elapsed milliseconds, ordered directed edges, highlighted physical paths and selected segment count. The [test log](test-log.txt) includes the separate offline checks. Reproduce with `npm run build` and `npm test`.

## Live calculator

The browser installed each JSON state on desmos.com/calculator and checked expression analysis for every expression ID. [Playwright](../tests/native.mjs) clicked native graph controls, changed input assignments for bulk cases and read the results. The [offline verifier](../tests/verify_native.py) ran afterwards. It checked all 42 results, including adjacency, endpoints, direction, blocked edges, sum of lengths, optimality, walking minutes, highlighted paths and rendered segment counts. The tolerance is the larger of 10⁻⁶ m and 10⁻⁸ times the reference distance. The test accepts equal optima and separately checks deterministic fixture ties.

The 31 campus runs cover 27 distinct ordered endpoint pairs. These times include input dispatch from the Run click through terminal status observation. They exclude page loading and initial state setup. A tick advances search or reconstruction once. Initialization happens on Run and is excluded from the graph's tick count. The next target selection consumes one tick without marking that node as expanded. The ticker requests at least 10 ms between firings. Browser scheduling determines actual cadence.

| Campus sample | Runs | Median | Slowest |
| --- | ---: | ---: | ---: |
| All | 31 | 1.701 s | 3.084 s |
| A* | 16 | 1.091 s | 1.935 s |
| Dijkstra | 15 | 2.733 s | 3.084 s |

The samples differ by query and include a self-query and a disconnected case. Use the matching first and third rows below to compare the algorithms on the same trip. Measurements are from an Apple Silicon Mac running headless Chrome 159.0.8154.113 at 1500 × 940, Node 26.13.1, Playwright 1.66.0 and Python 3.13.9. Timing on other hardware can differ. The other test parts ran beside the start of this suite.

| SLC → LIB | Distance | Expanded | Ticks | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| A* | 478.9331564 m | 74 | 101 | 1.849 s |
| A* with physical path 51 blocked | 528.634196047 m | 78 | 107 | 1.935 s |
| Dijkstra | 478.9331564 m | 128 | 155 | 2.717 s |

[Searching](search.png) · [Original](route.png) · [Closed](blocked.png) · [Rerouted](detour.png) · [Five-node baseline](fixture.png) · [Blocked fixture](fixture-blocked.png) · [Unreachable](unreachable.png)

A second trip, MC → SCH, never uses path 51. Its closure was picked by the graph and clicked on the map. The walk went from 519 m to 541 m.

[The layout check](../tests/layout.mjs) measures the drawn control shapes at 1280 × 800 and 1500 × 940. Each must sit on the paper, clear of the calculator's own buttons. It then sends real wheel, Control + wheel and drag input. The locked sheet must not move, an unlocked copy must, and a resized window must refit the sheet. Frames at 1280 × 800: [ready](ready-1280.png) · [choosing the end](choose-end-1280.png) · [route](route-1280.png) · [closed](blocked-1280.png) · [rerouted](detour-1280.png). Label overlap was reviewed by eye.

The five-node graph returned 7 m on 1 → 2 → 3 → 4 → 5, then 9 m on 1 → 2 → 4 → 5 with physical path 5 closed. A self-query returned zero with an empty path. The isolated node and reverse one-way queries terminated without a route. The suite also verified a first relaxation by hand-set expected lists, a numeric input change after success, invalid start rejection, clickable pins, swap, pause, manual step, mid-search reset and terminal no-ops.

## Browser stability

On 12 December, two initial unsplit runs ended when headless Chrome 158 closed during the extended campus sequence. A separate repeat test on the same headless build completed 15 trips before its browser closed. The browser emitted display-link errors but the root cause is unconfirmed. The main suite uses fresh sessions for groups of up to seven additional campus queries. All comparisons passed with this arrangement.

On 28 December a [headless Chrome 159 run](repeat-log.txt) before the final shared-pin label adjustment completed 20 consecutive trips in one tab. The [visible Chrome 158 run](desktop-repeat-log.txt) is from 12 December and tested the earlier layout. These runs used the standalone file picker and alternated the preset closure through native controls. They check the rounded distance, separate from the 42 full oracle comparisons. Reproduce the desktop check with `npm run repeat -- --headed` or use `DESMAPS_BROWSER=/path/to/chromium npm run repeat`. A browser executable override takes precedence over installed Playwright Chromium and system Chrome.

## Offline checks

Eight Python tests passed. Every pair on the three fixtures, unblocked and with each individual closure, accounts for 550 heap-versus-Bellman–Ford comparisons. Another 24 seeded campus pairs were checked open and with a middle edge closed. For all 132 ordered pin pairs, a mirror of the closure rule always leaves a way around. Separately, 132 distinct ordered landmark pairs on the simplified network agreed with the corresponding unsimplified clipped walking network to a maximum difference of 2.73 × 10⁻⁹ m. This establishes fidelity for those endpoints within the selected data, without certifying campus access.
