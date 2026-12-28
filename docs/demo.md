# Demonstrate DesMaps

[Live graph](https://www.desmos.com/calculator/4jzkzljn1f)

[Watch the live calculator recording](desmaps.mp4). It begins with the endpoints reversed so that selecting both pins is visible.

1. **0–5 seconds** · Show the expression sidebar and click SLC, then LIB. The A and B badges move and the trip bar highlights the next choice.
2. **5–10 seconds** · Click Run. Follow the gold marker, pale blue explored vertices and blue trace. The SLC to LIB walk reads 479 m and 6.1 min.
3. **10–17 seconds** · Click Block path. Point to the red Closed marker near QNC and the thin line of the old route. Click Reroute. The 529 m walk uses a short detour and now takes an estimated 6.8 min.
4. **17–31 seconds** · Click Dijkstra. Run the same blocked query. More vertices are explored and the distance stays 529 m. Expand Actions to inspect the native transitions.

## Small, inspectable examples

Run `npm start -- fixture` for the five-node demonstration. Step twice and expand Memory to see tentative distances of 2 and 5 for nodes 2 and 3. Run to finish at 7 m through 1 → 2 → 3 → 4 → 5. Block path 5 and run for 9 m through 1 → 2 → 4 → 5. Pick the same node twice for zero.

Run `npm start -- isolated` to see the unreachable state. Run `npm start -- directed` for a one-way diamond with parallel edges. Run forward, swap the endpoints and run again. Only the forward direction connects them.

The capture script collects real Chrome screenshots at a target of 16 frames per second and encodes them with FFmpeg. It clicks the same graph controls, reads final distances and checks the rounded values. There is no overlay or generated map imagery.
