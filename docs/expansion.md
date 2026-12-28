# Can DesMaps cover Toronto, Ontario and Canada?

28 December 2026. Research and local prototypes only. The shipped graph, map cache and public link are unchanged.

> **Corrected later the same day.** This study said all of Toronto could not fit in one graph with street-level routes. It can. [The city graph](city.md) holds the whole city and finds exact shortest walks inside the calculator. Three assumptions below were wrong for it:
>
> - **Network size.** Sidewalks, crossings and driveways repeat a street that is already there. Without them the city is 55,483 junctions, not 238,815.
> - **Joining tiles.** Square 2 km tiles have 17,685 border junctions. Cells cut where few streets cross have 1,918, and 13,922 shortcuts instead of 2.1 million.
> - **Saving.** A 4.0 MB state saves to an account. A 5.35 MB one is refused.
>
> The rest is kept as it was written.

## Answer

| Scale | Native Desmos only | Recommendation |
| --- | --- | --- |
| A Toronto neighbourhood, about 2 to 3 km across | **Yes.** Real walking routes in 2 to 5 s | Build this first |
| All of Toronto | **As an atlas** of roughly 200 linked graphs plus one overview graph | Build after the first tile passes its gates |
| Whole Toronto in one graph with street-level walking routes | ~~No~~ **Yes**, see the correction above | Built |
| Ontario or Canada, overview map with cities and main roads | **Plausible**, not prototyped | Later, public-domain data |
| Ontario or Canada with street-level walking routes | **No**, unless a server sends tiles and routes | Hybrid only |

Two facts decide this. A calculator list holds 10,000 numbers at most. A saved graph also cannot fetch more data while it runs, so everything it knows must be inside it. "Google Maps-like" is realistic for look, pan, zoom, pins and a walking route inside one tile. Address search, live closures, transit, traffic and one continuous national map are not.

## What was measured

Every calculator figure below comes from the public calculator in signed-out headless Chrome 159 on an Apple M4. Nothing was saved or published. Phones, other computers and visible browser windows were not tested.

### How big the walking network is

Source: a 26 December OpenStreetMap extract for Toronto, processed outside this repository. The city polygon is 641 km².

| Toronto | Foot paths only (today's campus rule) | Foot paths plus walkable streets |
| --- | ---: | ---: |
| Junctions and dead ends | 89,911 | **238,815** |
| Links between them | 123,380 | **364,511** |
| Line pieces to draw at 2 m detail | 209,627 | 514,974 |
| Disconnected pieces | 2,810 | 1,900 |
| Share of path points in the largest piece | 94.2% | 98.0% |

The campus graph has 147 junctions because it keeps only what 12 chosen doors need. Routing from anywhere cannot prune that way.

| Tile size, paths plus streets | Tiles | Median junctions | 90th percentile | Largest |
| --- | ---: | ---: | ---: | ---: |
| 1 km | 701 | 311 | 631 | 1,756 |
| **2 km** | **198** | **1,146** | **2,308** | **4,548** |
| 4 km | 60 | 4,122 | 7,389 | 12,238 (over the limit) |

The wider extract, 63 by 49 km around Toronto, has 477,536 junctions. Ontario and Canada were **not** counted. Scaling by 2021 census population gives a low guess and scaling by extract file size gives a high one. Canada's file holds a lot of lakes and forest, so its high figure is probably far too high.

| | Junctions | Routing data at the measured 137 bytes per junction |
| --- | ---: | ---: |
| Toronto | 238,815 (counted) | 33 MB |
| Ontario | 1 to 5 million (estimate) | 0.2 to 0.7 GB |
| Canada | 3 to 30 million (estimate) | 0.4 to 4 GB |

### How fast routes run

Today's search settles about one junction per tick. The prototype, "frontier", updates every junction in the tile at once, eight hops per tick. It still runs entirely in calculator formulas and still finds the shortest distance. Each time is from clicking Run to the finished route, without the map drawn.

| Real Toronto tile | Junctions | Today's search, 5 trips | Frontier, 6 trips | Load | State |
| --- | ---: | ---: | ---: | ---: | ---: |
| Downtown, 0.5 km | 345 | 1.5 s (1.1 to 3.7) | **0.5 s** (0.4 to 0.6) | 0.2 s | 31 KB |
| Downtown, 0.9 km | 1,189 | 9.5 s (4.2 to 12.9) | **1.0 s** (0.8 to 1.1) | 0.2 to 0.7 s | 163 KB |
| Scarborough, 3 km | 3,844 | does not fit | **2.0 s** (1.8 to 2.6) | 0.5 to 0.6 s | 457 KB |
| Downtown, 2 km | 5,247 | does not fit | **2.6 s** (2.2 to 2.9) | 0.6 to 0.9 s | 716 KB |
| Downtown, 2.8 km | 9,365 | does not fit | **4.8 s** (4.1 to 11.1) | 1.1 to 2.0 s | 1.29 MB |

Times are medians with the range in brackets. Frontier trips include one closed path per tile. The 11.1 s run is unexplained; the same trip took 4.1 s in an earlier run. All 45 recorded runs, including four with one hop per tick, matched the reference distance. The test compared distances only. It did not re-add every link the way the campus suite does.

Today's compiler stops at about 1,250 to 2,000 junctions, because it stores junctions × busiest junction in one list. A 1 km downtown square already needs 12,024 entries.

### How fast the map draws

The test pans the map every tick over real downtown geometry.

| Line pieces | Today's style, one curve per piece | One connected list with gaps |
| --- | ---: | ---: |
| 1,000 | 39 ms per step | **17 ms** |
| 4,000 | 143 ms | **23 ms** |
| 10,000 | 334 ms | **46 ms** |
| 18,744 (all of the 3 km downtown tile) | not run | **104 ms** |

- Below 33 ms feels smooth, so a tile should show about 5,000 pieces at a time. Fewer pieces when zoomed out matters more than hiding what is off screen. Hiding it with formulas gave no gain (108 ms without, 113 ms with).
- 200 place names cost nothing visible. 800 names cost 52 ms per step. Each text name is its own expression, because a list label can only print numbers.
- Three million numbers (17.7 MB) loaded in 12.5 s with no formulas using them. So a big file may open, but it is slow before it does anything.
- A list of 10,001 is refused: "Lists may not have more than 10,000 elements."
- A loaded ticker stays still until the person clicks an action. Every tile needs a visible first click.
- Links inside notes are clickable and open a new tab. That is what makes an atlas possible.

### How trustworthy the walking routes are

There is no ground truth here, only two independent sources: OpenStreetMap and the City of Toronto's [Pedestrian Network](https://open.toronto.ca/dataset/pedestrian-network/) (64,714 points, 8,028 km). 600 random trips of 0.5 to 2.5 km were attempted.

| Compared with the city network | Trips compared | Typical difference | 1 in 10 differ by more than | Differ by over 10% |
| --- | ---: | ---: | ---: | ---: |
| OSM foot paths only | 195 | 1.1% | 10.5% | 12.3% |
| **OSM paths plus streets** | **366** | **1.1%** | **9.0%** | **8.7%** |

- **Use paths plus streets.** With foot paths alone, only 33% of trips had both ends within 25 m of a junction. With streets it was 61%.
- The remaining gap is partly this test: it snaps to junctions, not to the nearest point along a street. A real tile must snap to the street itself.
- The missing trips are the harder ones, so the percentages above are probably flattering.
- Neither source proves that a door is open, a sidewalk is clear or a route is accessible. The city itself lists known gaps in completeness and classification.
- The prototype ignores gates and foot-only one-way rules. The campus pipeline handles both and must be reused.

## Native-only design

**Boundary: the saved graph contains all map data, search, route, distance and drawing. No script, server or extension runs while it is used.** Preparing the data beforehand is ordinary offline work.

1. **Tile.** A 2 km core with a 400 m margin on every side. The densest square tested, downtown, fits at 9,365 junctions. Split any tile that goes over 9,500.
2. **Search.** Replace the one-at-a-time search with frontier for tiles. Keep today's version for the campus demo, where watching it explore is the point.
3. **Zoom.** Three levels chosen by a zoom value inside the graph: main roads, all streets, then paths and names. The graph's own buttons control it. No supported way for formulas to read the calculator's built-in zoom was found, so pinch zoom only magnifies.
4. **Drawing.** One connected list per road class, simplified to 2 m close up and 10 m or more zoomed out.
5. **Names.** Up to 200 per level. Choose and space them offline, since the calculator will not stop names overlapping.
6. **Atlas.** The overview graph shows districts. Its notes link to tiles, and each tile links to its neighbours.

**Hard limit of the atlas:** a link cannot carry the chosen start and end into the next graph. Trips that leave a tile need one of these, stated plainly on the map: a coarse "approximate" route on the overview, or a fixed link out to another map.

**Why not two-level routing for the whole city?** (Wrong, see the correction above.) Joining 2 km tiles needs 17,685 border junctions and about 2.1 million shortcuts. That is over 200 full lists before any map is drawn. Larger tiles barely reduce it.

## Optional hybrid

**Boundary: the calculator still draws the map and can still compute the route inside the loaded tile. A web page outside it fetches tiles, searches addresses and, for longer trips, computes the route on a server.** This must be labelled as a different product. A route computed on the server must never be presented as computed by Desmos.

| Job | Native | Hybrid |
| --- | --- | --- |
| Map data | Inside the saved graph | Fetched per tile from our own files |
| Route inside a tile | Calculator formulas | Calculator formulas |
| Route across tiles | None, or approximate | Our own routing server, labelled |
| Address search | Short list of places | Server |
| Works from a plain Desmos link | Yes | No, needs our page |

The hybrid is the only honest route to continuous Ontario or Canada coverage. It costs hosting, a Desmos API key and upkeep. At that point a normal web map does the job better, so its only real purpose is showing off Desmos.

## Data and licences

This is a reading of the published terms, not legal advice.

| Source | Use it for | Condition |
| --- | --- | --- |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/) | Streets, paths, doors, buildings | Credit on the map. A tile embeds the data itself, so treat it as a derived database: publish under ODbL and offer the data |
| [Toronto Open Data](https://www.toronto.ca/city-government/data-research-maps/open-data/open-data-licence/) | Cross-checking sidewalks and crossings | "Contains information licensed under the Open Government Licence – Toronto." Keep it as a check until mixing it with ODbL data is reviewed |
| [Statistics Canada](https://www.statcan.gc.ca/en/terms-conditions/open-licence) | National boundaries and roads | "Adapted from Statistics Canada, name of product, reference date. This does not constitute an endorsement by Statistics Canada of this product." |
| [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) | Canada and Ontario overview | Public domain, no credit needed |
| **Google Maps** | **Nothing inside the map** | See below |

- **Google.** The [platform terms](https://cloud.google.com/maps-platform/terms) section 3.2.3 bars scraping, caching, creating content from Google Maps and using its core services with a non-Google map. The [Google Maps terms](https://www.google.com/help/terms_maps/) also bar using it to build another mapping dataset. Do not trace it, copy names or distances from it, or tune routes against it. Do not call the product Google Maps.
- **Linking out is fine.** [Google Maps URLs](https://developers.google.com/maps/documentation/urls/get-started) are official, need no key and support walking directions: `https://www.google.com/maps/dir/?api=1&origin=LAT,LON&destination=LAT,LON&travelmode=walking`.
- **OSM equivalent:** `https://www.openstreetmap.org/directions?engine=fossgis_osrm_foot&route=LAT,LON;LAT,LON`.
- Native notes hold fixed links, so each covers a preset trip. A link built from the pins someone chose needs the hybrid page.
- **Do not use public OSM services as a backend.** The [tile policy](https://operations.osmfoundation.org/policies/tiles/) forbids bulk and offline downloads. [Nominatim](https://operations.osmfoundation.org/policies/nominatim/) allows one request a second and discourages bulk use. The [public walking router](https://routing.openstreetmap.de/about.html) allows one a second with no heavy usage. Use downloaded extracts such as [Geofabrik](https://download.geofabrik.de/north-america/canada.html) and host our own.
- **Desmos.** The [terms](https://www.desmos.com/terms) limit the calculator to personal non-commercial or classroom use, and framing it needs consent. A hybrid page falls under the [API terms](https://www.desmos.com/api-terms): the free tier covers personal use or a 90-day internal trial, and commercial use needs a paid plan or agreement.

## Release plan and decision gates

Each release ships only if its gate passes. A failure stops the work there and leaves something usable behind.

| Release | What people get | Gate to pass | If it fails |
| --- | --- | --- | --- |
| **0. Frontier tile, private** | Downtown Toronto tile with map, names and routing together | Route within 6 s and pan within 50 ms on a visible browser and one ordinary laptop. 50 trips and 20 closures match the reference link by link. **The state saves and reopens from a real account** | Shrink to 1 km tiles |
| **1. One Toronto neighbourhood** | Public tile, any junction to any junction | 95% of random points inside the core snap within 25 m of a street. 30 trips checked on the ground or against city data, with every gap over 10% explained. Credit visible. Owner approves publishing | Stay a demo with chosen places |
| **2. Toronto atlas** | Overview plus about 200 tiles | First 5 linked tiles work end to end. The tile build is automatic, repeatable and checked. Someone agrees to own updates | Publish only the best 5 to 10 areas |
| **3. Ontario and Canada overview** | Outline, main roads, cities, links to finished tiles | Under 5,000 line pieces and 200 names per zoom level, with no walking-route claim | Static picture in the overview |
| **4. Hybrid (separate decision)** | Continuous map and long trips | Written OK from Desmos for the use, hosting budget approved, and a clear reason not to use a normal web map | Do not build |

**Recommendation: approve release 0 only.** It answers the largest unknowns cheaply. Decide on the atlas after seeing it.

## Main risks

| Risk | Why it matters | Response |
| --- | --- | --- |
| Save size limit | No official figure was found. Tested since: 4.0 MB saves, 5.35 MB is refused | Keep states under 4.0 MB |
| Map and routing together | Each was timed alone. Together they will be slower | Second check in release 0 |
| Phones and slow laptops | Only a fast Mac was tested | Test before release 1, or say desktop only |
| Desmos changes | The state format, `width` and `height` are not promised to stay the same | Rerun the browser tests before each release |
| 200 graphs to keep current | Every update means republishing by hand, with new links to repair | Automate checks, or keep the atlas small |
| Wrong or unsafe walking advice | Closures, steps, private doors and winter conditions are missing | Keep the current "demonstration, not guidance" wording |

## Reproduce

Nothing here downloads data. Supply the files yourself and keep generated tiles outside the repository, since they contain OpenStreetMap data. The Python tools need `osmium numpy scipy matplotlib`.

```sh
python experiments/scale/toronto_counts.py Toronto.osm.pbf boundary.json TILES
python experiments/scale/compare_sources.py pednet.csv TILES/foot.npz TILES/combined.npz
python3 -m experiments.scale.make_states TILES STATES
node experiments/scale/bench_route.mjs STATES '500m|900m'
node experiments/scale/bench_render.mjs TILES/downtown-1500.json draw   # or limits, cull, labels, bulk
```

- **Extract:** [BBBike Toronto](https://download.bbbike.org/osm/bbbike/Toronto/), SHA-256 `a40fc4370260532c7f83f6db4c9fbcd8b753c3fc7e42d394e58c49d38075dd7b`. `boundary.json` is the [city boundary](https://open.toronto.ca/dataset/regional-municipal-boundary/) as a list of longitude and latitude pairs.
- **Raw results:** [network counts](../experiments/scale/results/toronto-counts.json) · [source comparison](../experiments/scale/results/source-comparison.json) · [routes](../experiments/scale/results/route-benchmark.json) · [drawing and limits](../experiments/scale/results/render-benchmark.json)
- **Not in the raw results:** the 477,536 regional count came from a one-off run of the same code over the whole extract.

Counts and comparisons contain information from © OpenStreetMap contributors (ODbL) and information licensed under the Open Government Licence – Toronto.
