"""PERSON C. Race engine: laps, ordered checkpoints, fuel, nitro, events, recovery, DNF, finishing order.

HOW TIME WORKS. Event-driven, not frame-driven: every car has a `next_time` (arrival at a vertex, end of a fuel stop,
or the next recovery retry). step(dt) repeatedly takes the earliest such moment (ties: lower racer id), first lets the
EventManager apply ALL events up to that moment (heap order, spec 4.5), then lets that car act. The result is therefore
independent of dt: step(0.1) x 100 == step(10.0). Everything is deterministic.

RULES (documented, same for every racer):
  * Start: Start vertex, full tank, K.START_NITRO charges. A lap counts when the racer reaches the Finish vertex after
    checkpoints 1..N in order (arriving at a later checkpoint early counts for nothing).
  * A car already driving along a road finishes that road even if it closes meanwhile; it replans at the next vertex.
  * Fuel for a road is paid when the car departs (effective fuel at that moment). A car without enough fuel for its next
    road tries the nearest reachable active fuel station, else waits; after K.RECOVERY_MAX_WAIT seconds it is DNF.
    Having no open route (closure) is treated the same way. Waiting time counts as race time.
  * Refuelling at an ACTIVE station: each stop takes K.STATION_STOP_TIME seconds and buys up to K.STATION_MAX_BUY
    units; a racer may stop again at the same visit (at most MAX_STOPS_PER_VISIT) while the rule below still says so.
    A racer stops when its fuel is below K.REFUEL_THRESHOLD of the tank, or would fall below it before the next station
    on its route (look-ahead; the route includes the next lap), or when it cannot afford its next road.
  * Nitro: pickup collected on arrival at an active NitroPickup vertex, once per lap per racer, up to K.MAX_NITRO.
    A charge gives K.NITRO_DURATION seconds of K.NITRO_SPEED_FACTOR speed and K.NITRO_FUEL_FACTOR fuel use, and may span
    roads. Computer racers (and the autopilot) activate one on a road with effective time >= NITRO_MIN_EDGE_TIME when the
    fuel left afterwards is still >= NITRO_FUEL_RESERVE.
  * Time limit K.TIME_LIMIT: unfinished racers score nothing; they are ranked by laps done, checkpoints done, the time
    that progress was reached, then racer id. Finishers are ranked by finish time, then racer id.
"""
import math
from typing import Dict, List, Optional
from ..core import constants as K
from ..core.models import RaceResult, RaceState, VertexType
from .opponents import (find_edge, find_edge_any, make_strategy, nearest_station_path)

STALL_RETRY = 1.0          # seconds between recovery retries
NITRO_MIN_EDGE_TIME = 6.0  # computer racers only use nitro on roads at least this long (effective seconds)
NITRO_FUEL_RESERVE = 15.0  # ...and only if this much fuel is still left afterwards
FUEL_MARGIN = 2.0          # look-ahead safety margin when no station is ahead
MAX_STOPS_PER_VISIT = 3    # consecutive fuel stops allowed at one station visit (each: STATION_STOP_TIME, <= STATION_MAX_BUY)


class _Car:
    def __init__(self, racer, strategy):
        self.racer, self.strategy = racer, strategy
        self.mode = "idle"                    # idle | moving | refuel | stalled | done
        self.next_time = 0.0
        self.src = self.dst = self.edge_id = -1
        self.depart = self.arrive = 0.0
        self.nitro_left = 0.0
        self.nitro_request = False
        self.laps_done = 0
        self.cps_done = 0
        self.lap_start = 0.0
        self.lap_times: List[float] = []
        self.last_progress = 0.0
        self.taken = set()                    # (pickup vertex, lap) already collected
        self.stall_since: Optional[float] = None
        self.divert = None                    # [cur .. station] emergency path to a fuel station
        self.divert_i = 0
        self.must_refuel = False
        self.station_checked = False
        self.stops_here = 0
        self.refuel_amount = 0.0
        self.finish_time = math.inf
        self.reason = ""
        self.st = {}                          # strategy-private state


class RaceEngine:
    def __init__(self, graph, racers: list, events, preset: str = "Balanced", track_extra: dict = None,
                 laps: int = None, time_limit: float = None, human_auto_nitro: bool = True):
        """graph: core Graph. racers: list[Racer] (reset to the start state here). events: EventManager for this graph.
        track_extra: the circuit JSON's extra keys (main_route, fixed_detour, ...), needed by Opponents 1 and 2."""
        self.g, self.events, self.preset = graph, events, preset
        self.laps = K.LAPS if laps is None else laps
        self.time_limit = K.TIME_LIMIT if time_limit is None else time_limit
        self.human_auto_nitro = human_auto_nitro
        self.start, self.finish = graph.start_vertex(), graph.finish_vertex()
        self.cp_ids = graph.checkpoints_in_order()
        if not self.cp_ids:
            raise ValueError("track has no mandatory checkpoints")
        extra = track_extra or {}
        self.time = 0.0
        self.log: List[str] = []
        self._over = False
        self.cars: List[_Car] = []
        for r in racers:
            r.currentVertex, r.fuel, r.nitroCharges = self.start, K.MAX_FUEL, K.START_NITRO
            r.lap, r.nextCheckpoint, r.totalTime, r.finished, r.dnf = 1, 1, 0.0, False, False
            self.cars.append(_Car(r, make_strategy(r, preset, extra)))
        self._by_id: Dict[int, _Car] = {c.racer.id: c for c in self.cars}
        if len(self._by_id) != len(self.cars):
            raise ValueError("racer ids must be unique")
        for c in self.cars:
            c.strategy.prepare(self)

    # ------------------------------------------------------------------ public API
    @property
    def racers(self):
        return [c.racer for c in self.cars]

    def is_finished(self) -> bool:
        return self._over

    def step(self, dt: float) -> None:
        if self._over:
            return
        target = min(self.time + dt, self.time_limit)
        while True:
            car = self._next_car()
            if car is None or car.next_time > target:
                break
            self._world_to(car.next_time)
            self._handle(car)
        self._world_to(target)
        self.time = target
        for c in self.cars:
            if c.mode != "done":
                c.racer.totalTime = target
        if all(c.mode == "done" for c in self.cars):
            self._over = True
        elif self.time >= self.time_limit:
            for c in self.cars:
                if c.mode != "done":
                    c.mode, c.reason = "done", "time limit"
                    c.racer.totalTime = self.time_limit
            self._say(self.time_limit, None, "time limit reached")
            self._over = True

    def run(self, dt: float = 1.0, max_time: float = None) -> None:
        """Headless: step until the race is over (used by Quick Race tests and experiments)."""
        limit = self.time_limit if max_time is None else max_time
        while not self._over and self.time < limit:
            self.step(dt)

    def request_nitro(self, racer_id: int) -> None:
        """GUI: the human presses the nitro key. Used on the next departure if a charge is available."""
        self._by_id[racer_id].nitro_request = True

    def car_position(self, racer_id: int):
        """(x, y) for drawing; interpolated along the road while the car is driving."""
        c = self._by_id[racer_id]
        g = self.g
        a = g.vertices[c.src if c.mode == "moving" else c.racer.currentVertex]
        if c.mode != "moving":
            return (a.x, a.y)
        b = g.vertices[c.dst]
        f = 1.0 if c.arrive <= c.depart else min(1.0, max(0.0, (self.time - c.depart) / (c.arrive - c.depart)))
        return (a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f)

    def state(self) -> RaceState:
        """Read-only snapshot for the GUI overlays (core.models.RaceState). Log lines from the engine and from the
        EventManager are merged by their t=... time stamp."""
        def stamp(s):
            try:
                return float(s.split()[0][2:])
            except ValueError:
                return 0.0
        lines = sorted(list(self.events.log) + self.log, key=stamp)
        return RaceState(graph=self.g, racers=self.racers, time=self.time, event_log=lines)

    def results(self, race_id: int) -> list:
        """list[RaceResult] with finishPosition set (unscored: use game.api.award_points / Championship.record_race).
        Finishers first (finish time, racer id); others by (laps done, checkpoints done, time reached, racer id).
        Non-finishers get finishTime = math.inf."""
        fin = sorted((c for c in self.cars if math.isfinite(c.finish_time)), key=lambda c: (c.finish_time, c.racer.id))
        rest = sorted((c for c in self.cars if not math.isfinite(c.finish_time)),
                      key=lambda c: (-c.laps_done, -c.cps_done, c.last_progress, c.racer.id))
        out = []
        for pos, c in enumerate(fin + rest, 1):
            fastest = min(c.lap_times) if c.lap_times else math.inf
            out.append(RaceResult(race_id, c.racer.id, pos, c.finish_time, fastest))
        return out

    def refuel_advice(self, racer_id: int, max_stations: int = 3):
        """GUI / resource panel: optimal fuel purchases along the racer's planned route, from Person B's refuel DP
        (planning.api.refuel_plan). Stops = the racer's current vertex + the next active stations on its look-ahead
        route (at most `max_stations`, to keep the DP small); destination = the end of that look-ahead.
        Returns (RefuelPlan, stop_vertex_ids). purchases[0] is what to buy at the first stop (0 if it is not a station)."""
        from ..planning.refuel import refuel_plan
        car = self._by_id[racer_id]
        path = self._lookahead(car)
        g, cur = self.g, car.racer.currentVertex
        if not path:
            return None, []
        stops, need, acc = [cur], [], 0.0
        for a, b in zip(path, path[1:]):
            e = find_edge_any(g, a, b)
            acc += g.effective_fuel(e) if e is not None else 0.0
            if g.vertices[b].type == VertexType.FUEL_STATION and g.is_service_available(b) and len(stops) <= max_stations:
                stops.append(b)
                need.append(acc)
                acc = 0.0
        need.append(acc)
        avail = [g.vertices[v].type == VertexType.FUEL_STATION and g.is_service_available(v) for v in stops]
        return refuel_plan(need, avail, K.MAX_FUEL, car.racer.fuel), stops

    # ------------------------------------------------------------------ internals
    def _say(self, t, car, what):
        who = "" if car is None else car.racer.name + " "
        self.log.append("t=%.1f %s%s" % (t, who, what))

    def _next_car(self):
        best = None
        for c in self.cars:
            if c.mode == "done":
                continue
            k = (c.next_time, c.racer.id)
            if best is None or k < best[0]:
                best = (k, c)
        return best[1] if best else None

    def _world_to(self, t):
        self.events.advance_to(t)

    def open_edge(self, u, v):
        return find_edge(self.g, u, v, self.preset)

    def _handle(self, car):
        t, r = car.next_time, car.racer
        if car.mode == "moving":
            r.currentVertex = car.dst
            car.station_checked, car.stops_here = False, 0
            self._arrive(car, t)
            if car.mode == "done":
                return
        elif car.mode == "refuel":
            r.fuel = min(K.MAX_FUEL, r.fuel + car.refuel_amount)
            car.refuel_amount = 0.0
            car.station_checked = False          # re-evaluate with the new fuel: another stop may be needed
        car.mode = "idle"
        self._decide(car, t)

    def _arrive(self, car, t):
        g, r, v = self.g, car.racer, car.racer.currentVertex
        vert, n = g.vertices[v], len(self.cp_ids)
        if r.nextCheckpoint <= n and vert.checkpointOrder == r.nextCheckpoint:
            r.nextCheckpoint += 1
            car.cps_done += 1
            car.last_progress = t
        if (vert.type == VertexType.NITRO_PICKUP and vert.active and r.nitroCharges < K.MAX_NITRO
                and (v, r.lap) not in car.taken):
            car.taken.add((v, r.lap))
            r.nitroCharges += 1
            self.events.notify_collected(v)
            self._say(t, car, "collects nitro at %d (%d charges)" % (v, r.nitroCharges))
        if v == self.finish and r.nextCheckpoint > n:
            car.lap_times.append(t - car.lap_start)
            car.lap_start, car.last_progress = t, t
            car.laps_done += 1
            self._say(t, car, "completes lap %d in %.1fs" % (car.laps_done, car.lap_times[-1]))
            if car.laps_done >= self.laps:
                car.mode, r.finished, car.finish_time, r.totalTime = "done", True, t, t
                self._say(t, car, "FINISHES")
            else:
                r.lap += 1
                r.nextCheckpoint = 1

    # ---- decisions at a vertex
    def _decide(self, car, t):
        g, r = self.g, car.racer
        for _ in range(3):
            cur = r.currentVertex
            vert = g.vertices[cur]
            # 1. fuel stop (once per visit)
            if (not car.station_checked and car.stops_here < MAX_STOPS_PER_VISIT
                    and vert.type == VertexType.FUEL_STATION and g.is_service_available(cur)):
                car.station_checked = True
                amt = self._refuel_amount(car)
                if amt > 1e-9:
                    self._start_refuel(car, t, amt)
                    return
            # 2. where next
            nxt = self._next_vertex(car)
            edge = self.open_edge(cur, nxt) if nxt is not None else None
            if edge is None:
                self._stall(car, t, "has no open route")
                return
            # 3. nitro and fuel for this road
            n0, activate = car.nitro_left, False
            if n0 <= 0 and r.nitroCharges > 0 and self._wants_nitro(car, edge):
                n0, activate = K.NITRO_DURATION, True
            dur, fuel, n_after = self._traverse(edge, n0)
            if fuel > r.fuel + 1e-9 and n0 > 0:          # cannot afford the nitro fuel penalty: drive without it
                n0, activate, car.nitro_left = 0.0, False, 0.0
                dur, fuel, n_after = self._traverse(edge, 0.0)
            if fuel > r.fuel + 1e-9:
                room = K.MAX_FUEL - r.fuel
                if (vert.type == VertexType.FUEL_STATION and g.is_service_available(cur)
                        and car.stops_here < MAX_STOPS_PER_VISIT and room > 1e-9):
                    self._start_refuel(car, t, min(K.STATION_MAX_BUY, room))
                    return
                path = nearest_station_path(g, cur, r.fuel)
                if path is not None:
                    car.divert, car.divert_i, car.must_refuel = path, 0, True
                    self._say(t, car, "is low on fuel, heads for station %d" % path[-1])
                    continue
                self._stall(car, t, "is out of fuel")
                return
            # 3b. never strand yourself: if this road leaves no way to a station, go to the nearest station NOW
            if not car.divert and self._would_strand(car, nxt, fuel):
                path = nearest_station_path(g, cur, r.fuel)
                if path is not None:
                    car.divert, car.divert_i, car.must_refuel = path, 0, True
                    car.nitro_left = 0.0 if activate is False and car.nitro_left <= 0 else car.nitro_left
                    self._say(t, car, "would run dry, heads for station %d" % path[-1])
                    continue
            # 4. depart
            if activate:
                r.nitroCharges -= 1
                car.nitro_request = False
                self._say(t, car, "uses nitro (%d left)" % r.nitroCharges)
            car.nitro_left = n_after if n_after > 1e-9 else 0.0
            r.fuel -= fuel
            car.mode, car.src, car.dst, car.edge_id = "moving", cur, nxt, edge.id
            car.depart, car.arrive, car.next_time = t, t + dur, t + dur
            car.stall_since = None
            car.station_checked, car.stops_here = False, 0
            self._commit(car)
            return
        self._stall(car, t, "cannot decide a route")

    def _next_vertex(self, car):
        cur = car.racer.currentVertex
        if car.divert:
            nxt = car.divert[car.divert_i + 1]
            if self.open_edge(cur, nxt) is not None:
                return nxt
            car.divert = None                            # emergency path closed: fall back to the strategy
        return car.strategy.next_vertex(self, car)

    def _commit(self, car):
        if car.divert:
            car.divert_i += 1
            if car.divert_i >= len(car.divert) - 1:
                car.divert = None
        else:
            car.strategy.commit(car)

    def _stall(self, car, t, why):
        r = car.racer
        if car.stall_since is None:
            car.stall_since = t
            self._say(t, car, why + "; waiting up to %.0fs" % K.RECOVERY_MAX_WAIT)
        deadline = car.stall_since + K.RECOVERY_MAX_WAIT
        if t >= deadline - 1e-9:
            car.mode, r.dnf, car.reason, r.totalTime = "done", True, why, t
            self._say(t, car, "DNF (%s)" % why)
        else:
            car.mode, car.next_time = "stalled", min(t + STALL_RETRY, deadline)

    # ---- resources
    def _traverse(self, edge, n0):
        """(real seconds, fuel, nitro seconds left) for one road with n0 seconds of nitro available."""
        g = self.g
        T, F = g.effective_time(edge), g.effective_fuel(edge)
        if n0 <= 0 or T <= 0:
            return T, F, max(0.0, n0)
        p = min(T, K.NITRO_SPEED_FACTOR * n0)            # part of the road (in normal seconds) driven on nitro
        real = p / K.NITRO_SPEED_FACTOR + (T - p)
        fuel = F * (K.NITRO_FUEL_FACTOR * p / T + (T - p) / T)
        return real, fuel, n0 - p / K.NITRO_SPEED_FACTOR

    def _wants_nitro(self, car, edge):
        r = car.racer
        if r.isHuman and not self.human_auto_nitro:
            ok = car.nitro_request
        else:
            ok = self.g.effective_time(edge) >= NITRO_MIN_EDGE_TIME
        if not ok:
            return False
        _, fuel_nitro, _ = self._traverse(edge, K.NITRO_DURATION)
        _, fuel_plain, _ = self._traverse(edge, 0.0)
        if r.fuel - fuel_nitro < NITRO_FUEL_RESERVE:
            return False
        to_station, total = self._fuel_profile(car)
        need = to_station if to_station is not None else total
        # the extra fuel nitro burns must not make the next station (or the finish) unreachable
        return need is None or r.fuel - need - (fuel_nitro - fuel_plain) >= FUEL_MARGIN

    def _start_refuel(self, car, t, amount):
        car.stops_here += 1
        car.mode = "refuel"
        car.refuel_amount, car.next_time = amount, t + K.STATION_STOP_TIME
        self._say(t, car, "refuels %.1f at station %d" % (amount, car.racer.currentVertex))

    def _refuel_amount(self, car):
        r = car.racer
        room = K.MAX_FUEL - r.fuel
        if room <= 1e-9:
            car.must_refuel = False
            return 0.0
        cap = min(K.STATION_MAX_BUY, room)
        if car.must_refuel:
            car.must_refuel = False
            return cap
        thr = K.REFUEL_THRESHOLD * K.MAX_FUEL
        if r.fuel < thr:
            return cap
        to_station, total = self._fuel_profile(car)
        if to_station is not None:
            return cap if r.fuel - to_station < thr else 0.0
        if total is not None:
            return cap if r.fuel - total < FUEL_MARGIN else 0.0
        return 0.0

    def _lookahead(self, car):
        """Vertices from here to the Finish of this lap, then (if laps remain) the lap template again."""
        path = car.strategy.upcoming(self, car)
        if not path:
            return None
        more = self.laps - car.laps_done - 1
        tpl = car.strategy.template
        if more > 0 and tpl:
            path = path + (tpl[1:] * more)
        return path

    def _fuel_profile(self, car):
        """(fuel to the next ACTIVE station ahead or None, fuel to the end of the race) along the look-ahead route.
        (None, None) if there is no route to look along."""
        path = self._lookahead(car)
        if not path:
            return None, None
        g, total, to_station = self.g, 0.0, None
        for a, b in zip(path, path[1:]):
            e = find_edge_any(g, a, b)
            if e is not None:
                total += g.effective_fuel(e)
            if to_station is None and g.vertices[b].type == VertexType.FUEL_STATION and g.is_service_available(b):
                to_station = total
        return to_station, total

    def _would_strand(self, car, nxt, road_fuel):
        """True if, after driving this road, the car could neither reach a fuel station nor finish the race."""
        g, r = self.g, car.racer
        v = g.vertices[nxt]
        if v.type == VertexType.FUEL_STATION and g.is_service_available(nxt):
            return False
        _, total = self._fuel_profile(car)
        if total is not None and total <= r.fuel - FUEL_MARGIN:
            return False                                  # enough fuel to finish the race anyway
        return nearest_station_path(g, nxt, r.fuel - road_fuel - FUEL_MARGIN) is None
