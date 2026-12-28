# How DesMaps computes a route

Click two pins and press Run. Each tick changes a small part of the search. Pale blue dots show which vertices already have final distances. Once the destination has the lowest eligible score, the graph traces the winning edges back to the starting pin and draws them in blue.

## From a street to a list

The [network builder](../scripts/network.py) reads [cached OpenStreetMap data](data.md). It stores each junction or selected door as a vertex. A directed edge represents one allowed traversal of a path. Its weight is the summed length of its bends in metres. The reverse traversal has its own edge ID and shares the same physical path ID.

The [compiler](../runtime/compiler.py) emits 1-based coordinate lists X and Y, source U, destination V, length W and physical ID B. It sorts every vertex's outgoing edges by weight and then edge ID. It pads each row to the maximum degree and concatenates the rows into O. The campus network uses five slots per vertex. The extra edge 435 has destination zero and cost 10¹². It represents unused slots. O contains local connections only. No origin-to-destination answers are compiled.

## From a click to a search

The graph stores origin s, goal g, blocked path b and mode m. A pin runs a native action that assigns the selected endpoint and flips the next selection. Map controls clear the old search. Sliders can also change any input. A mismatch with the initialization snapshot masks old results and makes the next run initialize the new query. The effective phase p is 0 ready, 1 searching, 2 tracing, 3 found, 4 unreachable or 5 invalid/error.

G starts or pauses. S initializes on the first manual step and advances one transition while paused. The reset button calls Z and switches the picker to the origin. Initialization R gives the origin distance zero, every other node the finite sentinel 10¹², and clears the predecessor edge list P and closed mask C. A self-query immediately yields phase 3. Each automatic tick calls A only when the run flag r is on. Terminal transitions turn r off.

## Why the selected distance is final

In Dijkstra mode the graph selects the smallest tentative distance D among open vertices. In A* mode the score adds a lower bound on the remaining distance. X and Y are in metres. The implementation uses this score for each open vertex i.

$$
F_i = D_i + m\,\alpha\sqrt{(X_i-X_g)^2 + (Y_i-Y_g)^2}
$$

Mode m is 0 for Dijkstra or 1 for A*. The compiler caps the scale α at one and at every positive-length edge's weight divided by its straight-line distance. Rounding that minimum down to eight decimals gives 0.99999999 on campus. By the triangle inequality, taking an edge can decrease the estimated remaining distance by at most its cost. This consistency property allows a selected vertex to stay closed. Removing a path preserves it. Closed vertices receive score twice the sentinel. The lowest node ID breaks score ties. A selected distance at the sentinel means no open reachable vertex remains.

The chosen vertex u supplies a row of O. Blocked slots become padding. For each destination, E takes the first matching slot, so parallel edges use the cheapest enabled option, with edge ID breaking ties. The candidate K is the current distance plus that edge's weight. If K improves D, the action replaces D and P together using the old lists. C closes u. The vector work compares at most five slots per destination on campus. It never scans the entire edge list for each destination.

For example, the first fixture expansion changes D to [0,2,5,10¹²,10¹²] and P to [0,1,3,0,0]. Node 3 initially uses edge 3 from node 1. Expanding node 2 finds a shorter distance of 3 and replaces the predecessor with edge 5. This is relaxation. The [recorded browser checks](native-results.json) include the first expansion.

## How the blue line appears

On reaching the goal, the graph switches to tracing. Starting at j equal to the goal, w = P[j] identifies the incoming edge. Its source U[w] gives the next vertex toward the origin. Each tick prepends w to Q and marks its physical path in H. Q ends in a zero sentinel so that a zero-edge answer works without a typed empty list. A missing parent, excessive chain length or total transition limit stops a malformed trace. Positive edge costs require strictly decreasing distances on a valid trace.

The [map generator](../runtime/map.py) emits one pair of endpoints per original line segment. A list-valued parametric expression interpolates each pair independently. The segment-to-physical-path list indexes H, so a reverse traversal highlights the same bends and unrelated lines never join. The final distance comes from D[g]. The graph rounds the display to whole metres and computes minutes by dividing unrounded metres by 78, the distance walked in one minute at 1.3 m/s. The independent tests sum the ordered edges again and verify every highlighted physical path and the selected segment count.

## How a closure is chosen

Block closes a path on the route you can see. The native formula q returns the preset path 51 when the route uses it. Otherwise it takes the middle path among those whose ends stay connected when they close. The compiler writes that property as the list N, one flag per physical path. It describes the network, not any trip. If no path on the route qualifies, q falls back to the middle path and the next run can report No route.

The action M sets b to q and clears the search. In the same step it copies the open route and its distance into o_h and o_l, tagged with the current A and B. The map draws that copy as a thin line and the footer shows the difference in whole metres. Changing either endpoint hides the comparison. M only reopens a path when no route is ready to block.

Open the Actions, Search and Trace folders or read the [exact formula manifest](../dist/expressions.txt) to inspect the transitions. The implementation has no runtime dependency on the reference solver.
