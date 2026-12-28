# All of Toronto in one graph

**[Open it in Desmos](https://www.desmos.com/calculator/fdm2dwstgx) and click Run.** Everything happens in the calculator: the map, the search, the route and the distance. No server, script or prepared answer is involved.

![A detour through the Don Valley after a path is closed](city-detour.png)

## What is in it

| | |
| --- | ---: |
| Junctions | 55,483 |
| Links between them | 79,847 |
| Cells | 64, each with 774 to 966 junctions |
| Border junctions | 1,918 |
| Shortcuts between borders | 13,922 |
| Saved size | 3.94 MB |

Sidewalks, crossings, driveways and parking aisles are left out, because they repeat a street that is already there. Separate foot paths are kept.

## How it finds a route

A calculator list holds 10,000 numbers and a saved graph about 4 MB, so the city is cut into 64 cells and only one is searched at a time.

1. **Start cell.** Find the distance from A to every junction in its cell.
2. **Border network.** Spread those distances across the city over shortcuts and the links that cross between cells.
3. **Walk back.** Open the cell with B, settle it from its borders, and follow the route back. Repeat for each cell the route passes through, until it reaches A.

A shortcut is the exact shortest walk between two borders inside a cell. Any walk across the city is a chain of shortcuts and crossing links, so the result is the shortest walk, not an estimate. If a path is closed, the cell it belongs to is searched link by link instead of using its shortcuts. Lengths are whole decimetres, so the calculator and the Python check agree to the digit.

## Checks on 28 December 2026

| Check | Result |
| --- | --- |
| Calculator trips against a separate Dijkstra solver | 52 of 52 distances equal, including closures, dead ends and changed trips |
| Border network against the full city, 300 random pairs | All equal |
| Public graph, signed out, Chrome 1440 × 900 | Run, Block path, Reroute, zoom and pan work. Five trips correct |
| Public graph against the build | All 1,393 rows and every click action match |
| 24 random clicks on the map | 23 picked the nearest junction. The other was on a place name and picked that place |

| Trip | Length | Time |
| --- | ---: | ---: |
| Short walk | 0.93 km | 3.1 s |
| Yorkdale to The Beaches | 17.62 km | 7.8 s |
| The same with a path closed | 17.63 km | 8.5 s |
| North-west corner to The Beaches | 33.12 km | 13.9 s |
| South-west corner to north-east corner | 51.93 km | 20.1 s |

Times are single runs on one Apple M4 with nothing else running. In the 52-trip run one route line was read back empty because the test gave up after 250 ms on a busy machine. With a longer wait it was complete four times out of four.

## Limits

- Desktop only. Phones, Safari and slower computers were not tested.
- Clicking the map does nothing while a search runs. Pins still work.
- The Toronto Islands are drawn but have no paths, since only a ferry reaches them.
- A demonstration, not walking guidance. Distances were not checked on the ground, and closures, stairs and winter conditions are not known.
- About 11 KB is left before the build's own 3.95 MB limit. Desmos saved this file and refused one of 5.35 MB.

## Rebuild

`python3 -m city.build` rebuilds the graph from the bundled data and needs no packages. Rebuilding does not change the public graph.

To start from a new map extract, with `osmium numpy scipy shapely pymetis` installed:

```sh
python -m city.extract Toronto.osm.pbf
python -m city.partition 64
python -m city.layers Toronto.osm.pbf
python3 -m city.build
```

Tests: `python3 -m city.tests offline`, then `python -m city.tests browser` and `python -m city.tests.map_trips` with Playwright installed.

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/).
