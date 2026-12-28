"""Independent Dijkstra on the packed city graph.

Junction numbers are the calculator's global numbers from pack.compile_city()["new"].
Link lengths are pack.shapes() decimetres. Shortcut and overlay logic from the
kernel and partition modules is not used for expected distances.
"""

from __future__ import annotations

import heapq
from collections import defaultdict

from city.pack import compile_city, load, segment, shapes

FAR = 10**18


class City:
    def __init__(self):
        net, cells = load()
        self.net = net
        self.cells = cells
        self.lines, self.lengths = shapes(net)
        packed = compile_city(net, cells)
        self.packed = packed
        self.n = len(net["nodes"])
        self.new = packed["new"]  # original index -> global 1..n
        self.inv = {g: v for v, g in self.new.items()}
        self.cell = packed["cell"]
        self.local = packed["local"]
        self.total = packed["total"]
        self.adj = [[] for _ in range(self.n)]
        self.link_ends = []
        for i, (a, b, *_) in enumerate(net["links"]):
            w = self.lengths[i]
            self.adj[a].append((b, w, i))
            self.adj[b].append((a, w, i))
            self.link_ends.append((a, b, w))
        self.degree = [len(row) for row in self.adj]
        self.point = [self._code_xy(v) for v in range(self.n)]
        self.code_of = {self.point[v]: v for v in range(self.n)}
        self.segments = {}
        self.link_codes = []
        self.flat = set()  # links whose ends round to one metre: drawn as a point, counted as 1 dm
        for i, line in enumerate(self.lines):
            codes = [x * 10**5 + y for x, y in line]
            self.link_codes.append(codes)
            if len(set(codes)) == 1:
                self.flat.add(codes[0])
            for p, q in zip(line, line[1:]):
                a, b = p[0] * 10**5 + p[1], q[0] * 10**5 + q[1]
                w = segment(p, q)
                self.segments[a, b] = w
                self.segments[b, a] = w
        self.closed_index = self._index_closed_codes()

    def _code_xy(self, v):
        x, y = self.packed["P"](self.net["nodes"][v])
        return x * 10**5 + y

    def orig(self, junction):
        return self.inv[junction]

    def glob(self, orig):
        return self.new[orig]

    def _index_closed_codes(self):
        """Map a calculator closed-path code to an original link index."""
        packed = self.packed
        members = [[] for _ in packed["nodes"]]
        for v, c in enumerate(self.cell):
            members[c].append(v)
        for vs in members:
            vs.sort(key=lambda v: self.local[v])
        index = {}
        inside = defaultdict(list)
        for i, (a, b, *_) in enumerate(self.net["links"]):
            if self.cell[a] == self.cell[b]:
                inside[self.cell[a]].append(i)
        for c, rows in enumerate(packed["links"]):
            used = set()
            for raw in rows:
                la = raw % 1000
                lb = (raw // 1000) % 1000
                first = (raw // 10**6) % 10**4
                segs = (raw // 10**10) % 100
                a, b = members[c][la - 1], members[c][lb - 1]
                match = None
                for i in inside[c]:
                    if i in used:
                        continue
                    x, y, *_ = self.net["links"][i]
                    if {x, y} == {a, b} and len(self.lines[i]) - 1 == segs:
                        match = i
                        break
                if match is None:
                    raise RuntimeError(f"packed link in cell {c + 1} did not match a graph link")
                used.add(match)
                index[ (c + 1) * 10**6 + first * 100 + segs ] = match
        return index

    def link_from_code(self, code):
        if not code:
            return None
        if code not in self.closed_index:
            raise KeyError(f"closed path code {code} is not a packed cell link")
        return self.closed_index[code]

    def code_for_link(self, link):
        for code, i in self.closed_index.items():
            if i == link:
                return code
        raise KeyError(f"link {link} has no closed-path code (crossing links cannot be closed)")

    def dijkstra(self, start, goal=None, banned=None):
        """Distances from original node `start`. Optional banned link index."""
        dist = [FAR] * self.n
        prev = [-1] * self.n
        pred_link = [-1] * self.n
        dist[start] = 0
        heap = [(0, start)]
        while heap:
            d, u = heapq.heappop(heap)
            if d != dist[u]:
                continue
            if goal is not None and u == goal:
                break
            for v, w, i in self.adj[u]:
                if banned is not None and i == banned:
                    continue
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    pred_link[v] = i
                    heapq.heappush(heap, (nd, v))
        return dist, prev, pred_link

    def distance(self, s, g, banned=None):
        if s == g and banned is None:
            return 0
        dist, _, _ = self.dijkstra(self.orig(s), self.orig(g), banned)
        d = dist[self.orig(g)]
        return None if d >= FAR else d

    def path_links(self, s, g, banned=None):
        so, go = self.orig(s), self.orig(g)
        if so == go:
            return []
        dist, prev, pred_link = self.dijkstra(so, go, banned)
        if dist[go] >= FAR:
            return None
        links = []
        v = go
        while v != so:
            links.append(pred_link[v])
            v = prev[v]
        links.reverse()
        return links

    def path_nodes(self, s, g, banned=None):
        links = self.path_links(s, g, banned)
        if links is None:
            return None
        nodes = [self.orig(s)]
        for i in links:
            a, b, _ = self.link_ends[i]
            nodes.append(b if nodes[-1] == a else a)
        return nodes

    def intra_distance(self, s, g):
        """Shortest walk that stays inside the start cell."""
        so, go = self.orig(s), self.orig(g)
        if self.cell[so] != self.cell[go]:
            return None
        c = self.cell[so]
        dist = {so: 0}
        heap = [(0, so)]
        while heap:
            d, u = heapq.heappop(heap)
            if d != dist[u]:
                continue
            if u == go:
                return d
            for v, w, i in self.adj[u]:
                if self.cell[v] != c:
                    continue
                nd = d + w
                if nd < dist.get(v, FAR):
                    dist[v] = nd
                    heapq.heappush(heap, (nd, v))
        return None

    def decode_r(self, codes):
        pts = []
        for raw in codes:
            raw = int(round(raw))
            pts.append((raw // 10**5, raw % 10**5, raw))
        return pts

    def walk_length(self, codes):
        pts = self.decode_r(codes)
        total = 0
        for (x1, y1, c1), (x2, y2, c2) in zip(pts, pts[1:]):
            if c1 == c2:
                continue
            key = (c1, c2)
            if key not in self.segments:
                return None, f"no street segment from {c1} to {c2}"
            total += self.segments[key]
        return total, None

    def uses_link(self, codes, link):
        want = self.link_codes[link]
        got = [int(round(v)) for v in codes]
        n, m = len(got), len(want)
        if m <= 1:
            return False
        for seq in (want, want[::-1]):
            for i in range(n - m + 1):
                if got[i : i + m] == seq:
                    return True
        # A walk may share endpoints only; also catch a used link whose
        # simplified shape is a subsequence of consecutive R points.
        segs = set(zip(want, want[1:])) | set(zip(want[1:], want))
        walked = set(zip(got, got[1:]))
        return bool(segs & walked)

    def check_route(self, s, g, codes, length, banned=None):
        errors = []
        if s == g:
            if length != 0:
                errors.append(f"s=g but l_0={length}")
            if codes:
                errors.append(f"s=g but R has {len(codes)} points")
            return errors
        expect = self.distance(s, g, banned)
        if expect is None:
            errors.append("solver found no way, so a drawn route is unexpected")
            return errors
        if length != expect:
            errors.append(f"l_0={length} solver={expect}")
        if not codes:
            errors.append("R is empty")
            return errors
        pts = self.decode_r(codes)
        start_code, goal_code = self.point[self.orig(s)], self.point[self.orig(g)]
        if pts[0][2] != goal_code:
            errors.append(f"R starts at {pts[0][2]} but B is {goal_code}")
        if pts[-1][2] != start_code:
            errors.append(f"R ends at {pts[-1][2]} but A is {start_code}")
        walked, err = self.walk_length(codes)
        if err:
            errors.append(err)
        elif not 0 <= length - walked <= len({p[2] for p in pts} & self.flat):
            errors.append(f"re-added R length {walked} != l_0 {length}")
        if banned is not None and self.uses_link(codes, banned):
            errors.append(f"R still uses closed link {banned}")
        return errors
