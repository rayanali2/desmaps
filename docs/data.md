# Waterloo walking network

[© OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The cached extract, derived network, building outlines and embedded map data are available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The source-code license covers only the original software.

## Reproduce the dataset

From the repository root with Python 3.11 or newer, run the following offline commands.

```sh
python3 scripts/network.py
python3 -m scripts.network_check
```

The build checks the uncompressed cache hash before reading any geometry. It validates node and edge IDs, endpoint coordinates, finite positive costs, reverse geometry, connectivity, unique landmarks and entrance membership. The second command independently compares heap-based shortest distances between every ordered pair of distinct landmarks on the clipped graph and the simplified network. Its observed result on this extract was **132 pairs passed**, maximum absolute difference **2.73 × 10⁻⁹ m**, below the 10⁻⁶ m test threshold. This measures graph reduction only. Native calculator results are reported separately.

One [Overpass](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) request on 2026-12-12 at 04:53:11 UTC (December 11 in Waterloo) covered 43.4655 to 43.4791° N and 80.5543 to 80.5355° W, approximately 750 m on each side of the centre. [Provenance](../data/provenance.json) records the exact query, endpoint, retrieval and source timestamps, response hash and filtered cache hash. The [gzip cache](../data/waterloo.osm.json.gz) keeps all 14,094 nodes, 2,807 ways and two relations with original coordinates, geometry and references. A tag allowlist excludes unrelated contact information, editor notes and commercial metadata.

For a fresh snapshot, use a separate working directory to preserve the tested files. Run these commands from the repository root.

```sh
snapshot=$(mktemp -d)
mkdir "$snapshot/scripts" "$snapshot/data"
cp scripts/network.py "$snapshot/scripts/"
python3 "$snapshot/scripts/network.py" --fetch
```

The script sends one bounded request only when the cache is absent. Recheck the 12 entrances, access, bounds, IDs and selected demonstration closure before using refreshed data. The source changes over time and a new extract can legitimately fail the pinned entrance checks.

## How geometry becomes a graph

Coordinates are local metres with east to the right and north up. The equirectangular projection multiplies longitude change in radians by Earth's mean radius (6,371,008.8 m) and the cosine of 43.4723°. Northing is latitude change in radians times that radius. Both differences are relative to 43.4723°, −80.5449°. The builder rounds projected points to six decimal places, sums segment lengths along the full geometry and stores costs to nine decimals. These digits preserve computation precision. They do not indicate survey accuracy.

The demo covers a 575 × 453 m campus core, bounded by −160 to 415 m east and −345 to 108 m north of the origin. A segment must have both endpoints in the window. Only consecutive nodes along an OSM way create edges. Paths connect through shared OSM node IDs, so projected crossings alone cannot create shortcuts.

The filter accepts mapped footways, pedestrian ways, paths, stairs and cycleways explicitly permitting foot travel. It excludes indoor routes, area perimeters, restricted or conditional access and unrecognized barriers. A specific foot tag overrides general access. The chosen segments have no pedestrian directional restrictions and appear as paired directed edges sharing a physical ID. A future explicit pedestrian direction tag on a candidate way triggers a review.

| Stage | Nodes | Undirected links |
| --- | ---: | ---: |
| Clipped paths in 21 components | 1,027 | 1,096 |
| Largest connected component | 822 | 896 |
| After pruning branches ending away from selected doors | 582 | 656 |
| After collapsing chains and dropping self-loops | 147 | 217 |

Each degree-two chain becomes a single link with all its bends and summed length. Selected entrances remain vertices. A bend is retained when needed to distinguish parallel routes. Self-loops through no other junction or entrance have positive cost, so traversing one cannot improve a shortest path. The [result](../data/network.json) contains 434 directed rows covering 619 underlying geometric segments in each orientation. The [25 building outlines](../data/context.json) are for context only. Their polygons use Douglas–Peucker simplification at a 2 m tolerance and coordinates rounded to 0.1 m. The last vertex connects back to the first.

## Landmark evidence

Each destination uses a particular mapped entrance on the named feature. All 12 are exact graph nodes, yielding **0 m snap distance**. The network stores entrance latitude, longitude and OSM IDs. The short labels are display abbreviations.

| Label | Building | OSM door | Graph ID |
| --- | --- | --- | ---: |
| SLC | [Student Life Centre](https://www.openstreetmap.org/way/43250627) | [1932758446](https://www.openstreetmap.org/node/1932758446) | 43 |
| LIB | [Dana Porter Library](https://www.openstreetmap.org/way/43250626) | [2878722568](https://www.openstreetmap.org/node/2878722568) | 93 |
| DC | [William G. Davis Computer Research Centre](https://www.openstreetmap.org/relation/8765264) | [1924311148](https://www.openstreetmap.org/node/1924311148) | 24 |
| MC | [Mathematics & Computer](https://www.openstreetmap.org/way/43250630) | [3725159555](https://www.openstreetmap.org/node/3725159555) | 99 |
| RCH | [J. R. Coutts Engineering Lecture Hall](https://www.openstreetmap.org/way/43250607) | [1983443927](https://www.openstreetmap.org/node/1983443927) | 86 |
| NH | [Ira G. Needles Hall](https://www.openstreetmap.org/way/43250620) | [1932758443](https://www.openstreetmap.org/node/1932758443) | 42 |
| EIT | [Centre for Environmental and Information Technology](https://www.openstreetmap.org/way/188703119) | [1767875321](https://www.openstreetmap.org/node/1767875321) | 23 |
| QNC | [Mike & Ophelia Lazaridis Quantum Nano Centre](https://www.openstreetmap.org/way/182091547) | [2878722572](https://www.openstreetmap.org/node/2878722572) | 94 |
| STC | [Science Teaching Complex](https://www.openstreetmap.org/way/370204260) | [7613140841](https://www.openstreetmap.org/node/7613140841) | 131 |
| HS | [Health Services](https://www.openstreetmap.org/way/43250611) | [1503534652](https://www.openstreetmap.org/node/1503534652) | 11 |
| SCH | [South Campus Hall](https://www.openstreetmap.org/way/43250637) | [1435948814](https://www.openstreetmap.org/node/1435948814) | 5 |
| M3 | [Mathematics 3](https://www.openstreetmap.org/way/1342934521) | [1933039840](https://www.openstreetmap.org/node/1933039840) | 45 |

The graph demonstrates shortest distance on this subset only. Real routes may use other entrances, outdoor paths beyond the boundary, open plazas or indoor connections. A mapped entrance does not guarantee current access. Steps, construction, weather, time restrictions and accessibility make the demo unsuitable for reliable guidance.
