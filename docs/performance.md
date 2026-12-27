# Verification report · 12 December 2026

The public graphing calculator accepted all 151 campus expressions and 115 expressions in each of three synthetic states. The [native results](native-results.json) contain the SHA-256 digest of each tested state, browser, original inputs, effective phase, ticks, explored count, elapsed milliseconds, ordered directed edges, highlighted physical paths and selected segment count. The [test log](test-log.txt) includes the separate offline checks. Reproduce with `npm run build` and `npm test`.

## Live calculator

The browser installed each JSON state on desmos.com/calculator and checked expression analysis for every expression ID. [Playwright](../tests/native.mjs) clicked native graph controls, changed input assignments for bulk cases and read the results. The [offline verifier](../tests/verify_native.py) ran afterwards. It checked all 40 results, including adjacency, endpoints, direction, blocked edges, sum of lengths, optimality, walking minutes, highlighted paths and rendered segment counts. The tolerance is the larger of 10⁻⁶ m and 10⁻⁸ times the reference distance. The test accepts equal optima and separately checks deterministic fixture ties.

The 29 campus runs cover 26 distinct ordered endpoint pairs. These times include input dispatch from the Run click through terminal status observation. They exclude page loading and initial state setup. A tick advances search or reconstruction once. Initialization happens on Run and is excluded from the graph's tick count. The next target selection consumes one tick without marking that node as expanded. The ticker requests at least 10 ms between firings. Browser scheduling determines actual cadence.

| Campus sample | Runs | Median | Slowest |
| --- | ---: | ---: | ---: |
| All | 29 | 1.682 s | 3.083 s |
| A* | 16 | 1.090 s | 1.866 s |
| Dijkstra | 13 | 2.667 s | 3.083 s |

The samples differ by query and include a self-query and a disconnected case. Use the matching first and third rows below to compare the algorithms on the same trip. Measurements are from an Apple Silicon Mac running headless Chrome 158.0.8127.108 at 1500 × 940, Node 25.5.0, Playwright 1.66.0 and Python 3.15.2. Timing on other hardware can differ.

| SLC → LIB | Distance | Expanded | Ticks | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| A* | 478.9331564 m | 74 | 101 | 1.765 s |
| A* with physical path 51 blocked | 528.634196047 m | 78 | 107 | 1.866 s |
| Dijkstra | 478.9331564 m | 128 | 155 | 2.667 s |

[Searching](search.png) · [Original](route.png) · [Rerouted](detour.png) · [Five-node baseline](fixture.png) · [Blocked fixture](fixture-blocked.png) · [Unreachable](unreachable.png)

The five-node graph returned 7 m on 1 → 2 → 3 → 4 → 5, then 9 m on 1 → 2 → 4 → 5 with physical path 5 closed. A self-query returned zero with an empty path. The isolated node and reverse one-way queries terminated without a route. The suite also verified a first relaxation by hand-set expected lists, a numeric input change after success, invalid start rejection, clickable pins, swap, pause, manual step, mid-search reset and terminal no-ops.

## Browser stability

Two initial unsplit runs ended when headless Chrome 158 closed during the extended campus sequence. A separate repeat test on the same headless build completed 15 trips before its browser closed. The browser emitted display-link errors but the root cause is unconfirmed. The main suite uses fresh sessions for groups of up to seven additional campus queries. All 40 comparisons passed with this arrangement.

The separate [visible Chrome 158 run](desktop-repeat-log.txt) and [headless Chromium 149 run](repeat-log.txt) each completed 20 consecutive trips in one tab. These runs used the standalone file picker and alternated the preset closure through native controls. They check the rounded distance, separate from the 40 full oracle comparisons. Reproduce the desktop check with `npm run repeat -- --headed` or use `DESMAPS_BROWSER=/path/to/chromium npm run repeat`. A browser executable override takes precedence over installed Playwright Chromium and system Chrome.

## Offline checks

Seven Python tests passed. Every pair on the three fixtures, unblocked and with each individual closure, accounts for 550 heap-versus-Bellman–Ford comparisons. Another 24 seeded campus pairs were checked open and with a middle edge closed. Separately, 132 distinct ordered landmark pairs on the simplified network agreed with the corresponding unsimplified clipped walking network to a maximum difference of 2.73 × 10⁻⁹ m. This establishes fidelity for those endpoints within the selected data, without certifying campus access.
