"""PERSON C. Driving strategies. Opponent 1 fixed route (+fixed detour), 2 shortcut-first (fallback main route),
3 min total distance, plus the autopilot used for the human racer. All deterministic (no randomness, no ML).

Strategy contract used by RaceEngine:
    prepare(engine)               once, before the race (computes the lap template used for fuel look-ahead)
    ensure_path(engine, car)      make car.st["path"] valid for the car's current vertex; None = no route right now
    next_vertex(engine, car)      next vertex to drive to, or None (blocked / unreachable -> engine applies recovery)
    commit(car)                   the engine really departed: advance along the path
    upcoming(engine, car)         vertices from the current vertex to the Finish of the current lap
    lap_template(engine)          vertices of one full lap Finish -> CPs in order -> Finish (fuel look-ahead only)

Recovery (identical for ALL racers, implemented in the engine): no route or no fuel -> try the nearest reachable fuel
station -> else wait, retrying every second, up to K.RECOVERY_MAX_WAIT seconds -> else DNF. Waiting time counts.
"""
import heapq
from ..core import constants as K
from ..routing.planner import plan_route, route_vertices


# ------------------------------------------------------------------ graph helpers (only use Graph's public API)
def find_edge(g, u, v, preset=K.DEFAULT_PRESET):
    """Cheapest OPEN edge u -> v, or None (blocked roads are invisible to Graph.neighbors)."""
    best = None
    for e, nb in g.neighbors(u):
        if nb == v:
            key = (g.edge_cost(e, preset), e.id)
            if best is None or key < best[0]:
                best = (key, e)
    return best[1] if best else None


def find_edge_any(g, u, v):
    """Lowest-id edge u -> v even if Blocked (to look up fixed detours by edge id)."""
    best = None
    for e, nb in g.all_neighbors(u):
        if nb == v and (best is None or e.id < best.id):
            best = e
    return best


def distance_path(g, s, t):
    """Dijkstra on road length (distance). Open roads only. Returns [s..t] or None."""
    if s == t:
        return [s]
    dist, parent, done, c = {s: 0.0}, {}, set(), 0
    heap = [(0.0, 0, s)]
    while heap:
        d, _, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == t:
            path = [t]
            while path[-1] != s:
                path.append(parent[path[-1]])
            return path[::-1]
        for e, v in g.neighbors(u):
            if v in done:
                continue
            nd = d + e.distance
            if nd < dist.get(v, float("inf")):
                dist[v] = nd
                parent[v] = u
                c += 1
                heapq.heappush(heap, (nd, c, v))
    return None


def distance_route(g, cur, targets):
    """Minimum-distance route visiting `targets` in the given order (checkpoint order is never changed)."""
    out, here = [cur], cur
    for t in targets:
        leg = distance_path(g, here, t)
        if leg is None:
            return None
        out.extend(leg[1:])
        here = t
    return out


def nearest_station_path(g, src, fuel):
    """Path (by distance) from src to the nearest ACTIVE fuel station that the car can reach with `fuel`
    (edges whose cumulative fuel would exceed `fuel` are not used). Returns [src..station] or None."""
    from ..core.models import VertexType
    dist, used, parent, done, c = {src: 0.0}, {src: 0.0}, {}, set(), 0
    heap = [(0.0, 0, src)]
    while heap:
        d, _, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u != src and g.vertices[u].type == VertexType.FUEL_STATION and g.is_service_available(u):
            path = [u]
            while path[-1] != src:
                path.append(parent[path[-1]])
            return path[::-1]
        for e, v in g.neighbors(u):
            nf = used[u] + g.effective_fuel(e)
            if v in done or nf > fuel + 1e-9:
                continue
            nd = d + e.distance
            if nd < dist.get(v, float("inf")):
                dist[v], used[v], parent[v] = nd, nf, u
                c += 1
                heapq.heappush(heap, (nd, c, v))
    return None


def _remaining_cps(engine, racer):
    return engine.cp_ids[racer.nextCheckpoint - 1:]


# ------------------------------------------------------------------ base + replanning strategies
class Strategy:
    name = "base"

    def __init__(self, extra=None):
        self.extra = extra or {}
        self.template = None

    def prepare(self, engine):
        self.template = self.lap_template(engine)

    def lap_template(self, engine):
        return None

    def commit(self, car):
        car.st["i"] += 1

    def upcoming(self, engine, car):
        path = self.ensure_path(engine, car)
        return list(path[car.st["i"]:]) if path else None


class _Planned(Strategy):
    """Replans from the current vertex whenever the graph changed (Graph.version) or the car left its path."""

    def _plan_from(self, engine, cur, cp_ids):
        raise NotImplementedError

    def lap_template(self, engine):
        return self._plan_from(engine, engine.finish, engine.cp_ids)

    def ensure_path(self, engine, car):
        st, cur = car.st, car.racer.currentVertex
        path = st.get("path")
        if (st.get("version") != engine.g.version or path is None
                or st["i"] >= len(path) - 1 or path[st["i"]] != cur):
            st["path"] = self._plan_from(engine, cur, _remaining_cps(engine, car.racer))
            st["i"], st["version"] = 0, engine.g.version
        return st["path"]

    def next_vertex(self, engine, car):
        path = self.ensure_path(engine, car)
        if not path or car.st["i"] + 1 >= len(path):
            return None
        return path[car.st["i"] + 1]


class HumanAutopilot(_Planned):
    """The human racer when no GUI input is given: ordered-checkpoint A* route under the chosen preset (spec 5.2)."""
    name = "human"

    def __init__(self, preset=K.DEFAULT_PRESET, extra=None):
        super().__init__(extra)
        self.preset = preset

    def _plan_from(self, engine, cur, cp_ids):
        plan = plan_route(engine.g, cur, cp_ids, engine.finish, self.preset, "astar")
        return route_vertices(plan) if plan.found else None


class MinDistance(_Planned):
    """Opponent 3: always the route with minimum total distance (through the checkpoints in order); recomputed
    after every graph change."""
    name = "min_distance"

    def _plan_from(self, engine, cur, cp_ids):
        return distance_route(engine.g, cur, list(cp_ids) + [engine.finish])


# ------------------------------------------------------------------ fixed-route strategies
class FixedRoute(Strategy):
    """Opponent 1: follow the stored main route (one lap, Start..Finish). If the next road is blocked, splice in the
    documented fixed detour for that road (tracks JSON 'fixed_detour', keyed by edge id; usable in either direction);
    if there is no detour or a detour road is closed too, report 'no route' (engine: wait / recover).
    Later laps start at the Finish vertex: shortest-distance connector to the first checkpoint, then the main route."""
    name = "fixed_route"

    def __init__(self, extra):
        super().__init__(extra)
        self.main = list(extra.get("main_route") or [])
        self.detours = {str(k): list(v) for k, v in (extra.get("fixed_detour") or {}).items()}

    def prepare(self, engine):
        main = self.main
        need = list(engine.cp_ids) + [engine.finish]
        pos = [main.index(v) if v in main else -1 for v in need]
        if not main or -1 in pos or pos != sorted(pos):
            raise ValueError("main_route must visit every mandatory checkpoint in order and end at the Finish")
        super().prepare(engine)

    def _target_index(self, engine, racer):
        n = len(engine.cp_ids)
        tv = engine.cp_ids[racer.nextCheckpoint - 1] if racer.nextCheckpoint <= n else engine.finish
        return self.main.index(tv)

    def _build(self, engine, cur, racer):
        main, j = self.main, self._target_index(engine, racer)
        ci = main.index(cur) if cur in main else None
        if ci is not None and ci <= j:
            return main[ci:]
        conn = distance_path(engine.g, cur, main[j])
        return None if conn is None else conn + main[j + 1:]

    def lap_template(self, engine):
        class _R:                                   # fake racer: lap start (next checkpoint = 1)
            nextCheckpoint = 1
        return self._build(engine, engine.finish, _R)

    def ensure_path(self, engine, car):
        st, cur = car.st, car.racer.currentVertex
        path = st.get("path")
        if path is None or st["i"] >= len(path) - 1 or path[st["i"]] != cur:
            st["path"] = self._build(engine, cur, car.racer)
            st["i"] = 0
        return st["path"]

    def _before_step(self, engine, car):
        pass

    def _splice_detour(self, engine, car, cur, nxt):
        g, st = engine.g, car.st
        e = find_edge_any(g, cur, nxt)
        det = self.detours.get(str(e.id)) if e is not None else None
        if not det:
            return False
        if det[0] == cur and det[-1] == nxt:
            seg = list(det)
        elif det[0] == nxt and det[-1] == cur:
            seg = det[::-1]
        else:
            return False
        if any(find_edge(g, a, b) is None for a, b in zip(seg, seg[1:])):
            return False                            # detour itself is closed
        i = st["i"]
        st["path"] = st["path"][:i] + seg + st["path"][i + 2:]
        return True

    def next_vertex(self, engine, car):
        if not self.ensure_path(engine, car):
            return None
        self._before_step(engine, car)
        st, cur = car.st, car.racer.currentVertex
        path, i = st["path"], st["i"]
        if i + 1 >= len(path):
            return None
        nxt = path[i + 1]
        if find_edge(engine.g, cur, nxt) is None:
            if not self._splice_detour(engine, car, cur, nxt):
                return None
            nxt = st["path"][st["i"] + 1]
        return nxt


class ShortcutFirst(FixedRoute):
    """Opponent 2: the main route, but at every vertex take a designated shortcut if it starts here, is OPEN, is legal
    (right direction) and jumps FORWARD along the route without skipping a mandatory checkpoint. A closed shortcut is
    simply not taken (fallback = main route). A blocked main-route road uses the fixed detour like Opponent 1."""
    name = "shortcut_first"

    def _before_step(self, engine, car):
        from ..core.models import EdgeStatus
        g, st, cur = engine.g, car.st, car.racer.currentVertex
        path, i = st["path"], st["i"]
        for e in sorted((x for x in g.edges.values() if x.isShortcut), key=lambda x: x.id):
            if e.status != EdgeStatus.OPEN:
                continue
            ends = [(e.from_, e.to)] + ([] if e.directed else [(e.to, e.from_)])
            for a, b in ends:
                if a != cur or b not in path[i + 1:]:
                    continue
                j = path.index(b, i + 1)
                if j <= i + 1:
                    continue                        # not a real shortcut (next vertex anyway)
                if any(g.vertices[v].checkpointOrder is not None for v in path[i + 1:j]):
                    continue                        # would skip a mandatory checkpoint
                st["path"] = path[:i + 1] + [b] + path[j + 1:]
                return


def make_strategy(racer, preset, extra):
    t = racer.strategyType
    if t == "human":
        return HumanAutopilot(preset, extra)
    if t == "fixed_route":
        return FixedRoute(extra)
    if t == "shortcut_first":
        return ShortcutFirst(extra)
    if t == "min_distance":
        return MinDistance(extra)
    raise ValueError("unknown strategyType %r" % (t,))
