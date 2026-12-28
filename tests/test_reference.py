"""Offline oracle checks. These tests never execute Desmos."""

import json
import math
import random
import unittest
from itertools import product

from reference.fixtures import DATA, fixture
from reference.oracle import shortest, validate_path
from runtime.compiler import detours


def read_graph(name):
    return json.loads((DATA / f"{name}.json").read_text())


def bellman_ford(graph, s, t, block):
    """Cross-check the heap oracle with repeated relaxation of the full edge set."""
    d = [math.inf] * (len(graph["nodes"]) + 1)
    d[s] = 0
    edges = [(e["u"], e["v"], e["weight"]) for e in graph["edges"] if e["physical_id"] != block]
    for _ in range(len(graph["nodes"]) - 1):
        changed = False
        for u, v, weight in edges:
            if d[u] + weight < d[v]:
                d[v] = d[u] + weight
                changed = True
        if not changed:
            break
    return d[t]


class OracleTests(unittest.TestCase):
    def check_route(self, graph, s, t, block):
        distance, route = shortest(graph, s, t, block)
        self.assertAlmostEqual(distance, bellman_ford(graph, s, t, block), delta=1e-6)
        validate_path(graph, s, t, block, distance, route)
        return route

    def test_all_fixture_pairs_each_single_closure(self):
        # Every ordered pair including self, with no closure or one physical closure.
        for name in ("fixture", "isolated", "directed"):
            graph = read_graph(name)
            blocks = {0} | {e["physical_id"] for e in graph["edges"]}
            for s, t, block in product(range(1, 6), range(1, 6), sorted(blocks)):
                with self.subTest(name=name, s=s, t=t, block=block):
                    self.check_route(graph, s, t, block)

    def test_known_paths_and_repeatability(self):
        graph = read_graph("fixture")
        self.assertEqual(shortest(graph, 1, 5), (7, [1, 5, 9, 11]))
        self.assertEqual(shortest(graph, 1, 5, 5), (9, [1, 7, 11]))
        self.assertEqual(shortest(graph, 5, 1, 5), (9, [12, 8, 2]))
        self.assertEqual(shortest(graph, 3, 3), (0, []))
        self.assertEqual(shortest(read_graph("isolated"), 1, 5), (math.inf, []))
        self.assertEqual(shortest(graph, 1, 5), (7, [1, 5, 9, 11]))
        self.assertGreater(len(graph["edges"][10]["geometry"]), 2)

    def test_direction_ties_and_parallel_edges(self):
        graph = read_graph("directed")
        graph["edges"].reverse()
        self.assertEqual(shortest(graph, 5, 1), (math.inf, []))
        self.assertEqual(shortest(graph, 1, 5), (5, [2, 5, 7]))
        self.assertEqual(shortest(graph, 1, 5, 2), (5, [3, 5, 7]))
        self.assertEqual(shortest(graph, 1, 5, 5), (5, [4, 6, 7]))
        self.assertEqual(validate_path(graph, 1, 5, 0, 5, [4, 6, 7]), 5)

    def test_invalid_inputs(self):
        graph = read_graph("fixture")
        for query in [
            (0, 1, 0),
            (1, 6, 0),
            (1, 2.5, 0),
            (True, 2, 0),
            (1, 2, -1),
            (1, 2, 8),
            (1, 5, None),
        ]:
            with self.assertRaises(ValueError):
                shortest(graph, *query)
        for weight in (0, -1, math.nan, math.inf):
            graph["edges"][0]["weight"] = weight
            with self.assertRaises(ValueError):
                shortest(graph, 1, 5)

    def test_rejects_bad_native_paths(self):
        graph = read_graph("fixture")
        for block, distance, route in [
            (0, 7, [1, 5, 9]),  # unfinished
            (0, 7, [1, 9, 11]),  # gap
            (0, 7, [1, 2, 1, 5, 9, 11]),  # repeated vertex
            (5, 9, [1, 5, 9, 11]),  # closed
            (0, 9, [1, 7, 11]),  # suboptimal
            (0, 7, [1, 7, 11]),  # incorrect path sum
            (0, 7, [1, 5, 9, 99]),  # unknown ID
            (0, 7.01, [1, 5, 9, 11]),  # outside tolerance
            (0, math.inf, []),  # false unreachable
        ]:
            with self.assertRaises(ValueError):
                validate_path(graph, 1, 5, block, distance, route)
        with self.assertRaises(ValueError):
            validate_path(read_graph("isolated"), 1, 5, 0, math.inf, [1])

    def test_fixture_files_and_geometry(self):
        for name in ("fixture", "isolated", "directed"):
            graph = read_graph(name)
            self.assertEqual(graph, json.loads(json.dumps(fixture(name))))
            coords = {n["id"]: [n["x"], n["y"]] for n in graph["nodes"]}
            for idx, edge in enumerate(graph["edges"], 1):
                line = edge["geometry"]
                self.assertEqual(idx, edge["id"])
                self.assertEqual(coords[edge["u"]], line[0])
                self.assertEqual(coords[edge["v"]], line[-1])
                length = sum(map(math.dist, line, line[1:]))
                self.assertAlmostEqual(length, edge["weight"])

    def test_network_sample_with_closures(self):
        graph = read_graph("network")
        n = len(graph["nodes"])
        self.assertGreaterEqual(n, 50)
        self.assertGreaterEqual(len({x["node"] for x in graph["landmarks"]}), 6)
        physical = {e["id"]: e["physical_id"] for e in graph["edges"]}
        # Map distinct sampled integers to distinct ordered non-self pairs.
        for index in random.Random(135).sample(range(n * (n - 1)), 24):
            u, v = divmod(index, n - 1)
            s, t = u + 1, v + 1 + int(v >= u)
            with self.subTest(s=s, t=t):
                route = self.check_route(graph, s, t, 0)
                self.assertTrue(route, "expected a connected network")
                self.check_route(graph, s, t, physical[route[len(route) // 2]])

    def test_block_offers_a_path_with_a_way_around(self):
        # Mirrors the calculator rule: preset 51 if used, else the middle path with a detour.
        graph = read_graph("network")
        flags = detours(graph["edges"])
        pins = [x["node"] for x in graph["landmarks"]]
        for s, t in product(pins, pins):
            if s == t:
                continue
            _, route = shortest(graph, s, t)
            used = [graph["edges"][i - 1]["physical_id"] for i in route]
            open_paths = [i for i in used if flags[i - 1]]
            with self.subTest(s=s, t=t):
                self.assertTrue(open_paths)
                block = 51 if 51 in used else open_paths[(len(open_paths) + 1) // 2 - 1]
                self.assertLess(shortest(graph, s, t, block)[0], math.inf)


if __name__ == "__main__":
    unittest.main()
