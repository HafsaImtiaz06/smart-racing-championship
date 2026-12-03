import math
import os
import unittest
from src.core import constants as K
from src.core.graph import Graph
from src.core.models import Vertex, Edge, VertexType, Racer
from src.events.api import EventManager
from src.game.engine import RaceEngine
from src.game.opponents import distance_path, distance_route
from src.game.championship import Championship
from src.game.setup import build_race, default_racers

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CIRCUIT1 = os.path.join(ROOT, "tracks", "circuit1.json")


# ----------------------------------------------------------------------------- synthetic ring track
def make_ring(fuel_k=0.05, mid="station"):
    """Ring: Start 0, CP1..CP10 = vertices 1..10, Finish 11, vertex 12 between CP5 and CP6 (mid = station|nitro|plain),
    a closed-road bypass 3-13-14-4 around the road CP3-CP4, and a shortcut 5-6 that skips vertex 12."""
    order = [0, 1, 2, 3, 4, 5, 12, 6, 7, 8, 9, 10, 11]
    g = Graph("ring")
    pos = {}
    for i, v in enumerate(order):
        a = 2 * math.pi * i / len(order)
        pos[v] = (200 + 100 * math.cos(a), 200 + 100 * math.sin(a))
    for v in (13, 14):
        a = 2 * math.pi * (3 + (v - 13)) / len(order)
        pos[v] = (200 + 135 * math.cos(a), 200 + 135 * math.sin(a))
    types = {0: VertexType.START, 11: VertexType.FINISH,
             12: {"station": VertexType.FUEL_STATION, "nitro": VertexType.NITRO_PICKUP}.get(mid, VertexType.INTERSECTION),
             13: VertexType.INTERSECTION, 14: VertexType.INTERSECTION}
    for v, (x, y) in pos.items():
        cp = v if 1 <= v <= 10 else None
        g.add_vertex(Vertex(v, x, y, types.get(v, VertexType.CHECKPOINT), cp))
    eid, ids = [0], {}

    def road(a, b, shortcut=False, factor=1.1):
        d = math.hypot(pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]) * factor
        g.add_edge(Edge(eid[0], a, b, d, d / 10.0, d * fuel_k, 1, isShortcut=shortcut))
        ids[(a, b)] = ids[(b, a)] = eid[0]
        eid[0] += 1
    for a, b in zip(order, order[1:] + order[:1]):
        road(a, b)
    road(3, 13); road(13, 14); road(14, 4)
    road(5, 6, shortcut=True, factor=1.0)
    g.finalize()
    extra = {"main_route": order[:], "fixed_detour": {str(ids[(3, 4)]): [3, 13, 14, 4]}}
    return g, extra, ids


def engine_for(g, extra, strategies=("human",), laps=1, **kw):
    racers = [Racer(i, "R%d" % i, s == "human", s) for i, s in enumerate(strategies)]
    em = EventManager(g)
    return RaceEngine(g, racers, em, "Balanced", track_extra=extra, laps=laps, **kw), em


def visited(eng, until=1000.0, dt=0.25):
    seen = {c.racer.id: set() for c in eng.cars}
    while not eng.is_finished() and eng.time < until:
        eng.step(dt)
        for c in eng.cars:
            seen[c.racer.id].add(c.racer.currentVertex)
    return seen


# ----------------------------------------------------------------------------- basic racing
class TestBasics(unittest.TestCase):
    def test_one_lap_each_strategy_finishes(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra, ("human", "fixed_route", "shortcut_first", "min_distance"), laps=1)
        eng.run(1.0)
        res = eng.results(1)
        self.assertTrue(all(math.isfinite(r.finishTime) for r in res))
        self.assertEqual(sorted(r.finishPosition for r in res), [1, 2, 3, 4])
        self.assertTrue(all(c.racer.finished and not c.racer.dnf for c in eng.cars))
        self.assertTrue(all(len(c.lap_times) == 1 for c in eng.cars))

    def test_two_laps_lap_times_add_up(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra, ("fixed_route",), laps=2)
        eng.run(1.0)
        c = eng.cars[0]
        self.assertEqual(len(c.lap_times), 2)
        self.assertAlmostEqual(sum(c.lap_times), c.finish_time, places=6)
        self.assertEqual(c.racer.lap, 2)

    def test_checkpoint_order_is_enforced(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra)
        car = eng.cars[0]
        car.racer.currentVertex = 3            # CP3 reached while CP1 is still the next one
        eng._arrive(car, 1.0)
        self.assertEqual(car.racer.nextCheckpoint, 1)
        car.racer.currentVertex = 1            # CP1 in order
        eng._arrive(car, 2.0)
        self.assertEqual(car.racer.nextCheckpoint, 2)
        car.racer.currentVertex = 11           # Finish before all checkpoints: no lap
        eng._arrive(car, 3.0)
        self.assertEqual(car.laps_done, 0)

    def test_start_state_and_reset(self):
        g, extra, _ = make_ring()
        racers = [Racer(0, "x", True, "human", currentVertex=5, fuel=3.0, nitroCharges=9, lap=4, nextCheckpoint=7)]
        eng = RaceEngine(g, racers, EventManager(g), track_extra=extra)
        r = eng.racers[0]
        self.assertEqual((r.currentVertex, r.fuel, r.nitroCharges, r.lap, r.nextCheckpoint),
                         (0, K.MAX_FUEL, K.START_NITRO, 1, 1))

    def test_bad_main_route_rejected(self):
        g, extra, _ = make_ring()
        extra = dict(extra, main_route=[0, 2, 1, 3, 4, 5, 12, 6, 7, 8, 9, 10, 11])   # CP2 before CP1
        with self.assertRaises(ValueError):
            engine_for(g, extra, ("fixed_route",))

    def test_dt_independent_and_deterministic(self):
        outs = []
        for dt in (0.1, 1.0, 7.3, 0.1):
            g, extra, _ = make_ring(fuel_k=0.12)
            eng, _ = engine_for(g, extra, ("human", "fixed_route", "shortcut_first", "min_distance"), laps=2)
            eng.run(dt)
            outs.append(([(r.racerId, r.finishPosition, round(r.finishTime, 6), round(r.fastestLap, 6))
                          for r in eng.results(1)], eng.log))
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[0], outs[2])
        self.assertEqual(outs[0], outs[3])

    def test_car_position_and_state(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra)
        v0 = g.vertices[0]
        self.assertEqual(eng.car_position(0), (v0.x, v0.y))
        eng.step(1.0)
        car = eng.cars[0]
        self.assertEqual(car.mode, "moving")
        x, y = eng.car_position(0)
        a, b = g.vertices[car.src], g.vertices[car.dst]
        self.assertTrue(min(a.x, b.x) - 1e-9 <= x <= max(a.x, b.x) + 1e-9)
        st = eng.state()
        self.assertEqual(st.time, 1.0)
        self.assertIs(st.graph, g)


# ----------------------------------------------------------------------------- fuel / nitro
class TestResources(unittest.TestCase):
    def test_refuel_limits_and_never_negative(self):
        g, extra, _ = make_ring(fuel_k=0.12)           # a lap needs more than a tank -> stops are mandatory
        eng, _ = engine_for(g, extra, ("human", "fixed_route", "min_distance"), laps=2)
        while not eng.is_finished():
            eng.step(0.5)
            for r in eng.racers:
                self.assertGreaterEqual(r.fuel, -1e-9)
                self.assertLessEqual(r.fuel, K.MAX_FUEL + 1e-9)
        self.assertTrue(any("refuels" in l for l in eng.log))
        for l in eng.log:
            if "refuels" in l:
                self.assertLessEqual(float(l.split("refuels ")[1].split()[0]), K.STATION_MAX_BUY + 1e-9)
        self.assertTrue(all(c.racer.finished for c in eng.cars))

    def test_no_station_no_fuel_is_dnf(self):
        g, extra, _ = make_ring(fuel_k=0.25, mid="plain")
        eng, _ = engine_for(g, extra, ("human",), laps=1)
        eng.run(1.0)
        c = eng.cars[0]
        self.assertTrue(c.racer.dnf and not c.racer.finished)
        self.assertIn("fuel", c.reason)
        self.assertTrue(math.isinf(eng.results(1)[0].finishTime))

    def test_nitro_math(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra)
        e = g.edges[0]
        e.baseTime, e.fuelCost = 10.0, 10.0               # T=10, F=10 (difficulty 1)
        real, fuel, left = eng._traverse(e, 4.0)           # 6 normal-seconds on nitro take 4 real seconds
        self.assertAlmostEqual(real, 4.0 + 4.0)
        self.assertAlmostEqual(fuel, 10 * (2 * 0.6 + 0.4))
        self.assertAlmostEqual(left, 0.0)
        real, fuel, left = eng._traverse(e, 0.0)
        self.assertEqual((real, fuel, left), (10.0, 10.0, 0.0))
        e.baseTime = 3.0                                   # short road: all on nitro, nitro lasts beyond it
        real, fuel, left = eng._traverse(e, 4.0)
        self.assertAlmostEqual(real, 2.0); self.assertAlmostEqual(left, 2.0); self.assertAlmostEqual(fuel, 20.0)

    def test_nitro_pickup_once_per_lap_and_capped(self):
        g, extra, _ = make_ring(mid="nitro")
        eng, _ = engine_for(g, extra, ("fixed_route",), laps=3)
        eng.run(1.0)
        collects = [l for l in eng.log if "collects nitro" in l]
        self.assertEqual(len(collects), 2)                 # 1 start +1 (lap 1) +1 (lap 2) = 3 = MAX; lap 3 is capped
        self.assertEqual(eng.racers[0].nitroCharges, K.MAX_NITRO)

    def test_refuel_advice_uses_dp(self):
        g, extra, _ = make_ring(fuel_k=0.12)
        eng, _ = engine_for(g, extra, ("fixed_route",), laps=1)
        plan, stops = eng.refuel_advice(0)
        self.assertEqual(stops[0], 0)
        self.assertIn(12, stops)
        self.assertEqual(len(plan.purchases), len(stops))


# ----------------------------------------------------------------------------- events, detours, recovery
class TestEventsAndRecovery(unittest.TestCase):
    def test_human_reroutes_around_closure(self):
        g, extra, ids = make_ring()
        eng, em = engine_for(g, extra, ("human",), laps=1)
        em.schedule("ROAD_BLOCKAGE", 1.0, ids[(3, 4)])
        seen = visited(eng)[0]
        self.assertTrue({13, 14} <= seen)
        self.assertTrue(eng.cars[0].racer.finished)
        self.assertTrue(any("ROAD_BLOCKAGE" in l for l in em.log))

    def test_fixed_route_uses_documented_detour(self):
        g, extra, ids = make_ring()
        eng, em = engine_for(g, extra, ("fixed_route",), laps=1)
        em.schedule("ROAD_BLOCKAGE", 1.0, ids[(3, 4)])
        seen = visited(eng)[0]
        self.assertTrue({13, 14} <= seen and eng.cars[0].racer.finished)

    def test_no_detour_waits_then_continues_when_road_reopens(self):
        g, extra, ids = make_ring()
        extra = dict(extra, fixed_detour={})
        eng, em = engine_for(g, extra, ("fixed_route",), laps=1)
        em.schedule("ROAD_BLOCKAGE", 1.0, ids[(3, 4)], duration=20.0)
        eng.run(1.0)
        c = eng.cars[0]
        self.assertTrue(c.racer.finished and not c.racer.dnf)
        self.assertTrue(any("waiting" in l for l in eng.log))

    def test_blocked_forever_is_dnf_after_recovery_wait(self):
        g, extra, ids = make_ring()
        eng, em = engine_for(g, extra, ("human",), laps=1)
        for key in ((3, 4), (14, 4), (4, 5)):             # every road into CP4 closes: it is unreachable
            em.schedule("ROAD_BLOCKAGE", 1.0, ids[key])
        eng.run(1.0)
        c = eng.cars[0]
        self.assertTrue(c.racer.dnf and not c.racer.finished)
        self.assertGreaterEqual(c.racer.totalTime, K.RECOVERY_MAX_WAIT)
        self.assertTrue(any("DNF" in l for l in eng.log))

    def test_shortcut_taken_when_open_not_when_closed(self):
        g, extra, ids = make_ring()
        eng, _ = engine_for(g, extra, ("shortcut_first",), laps=1)
        self.assertNotIn(12, visited(eng)[0])              # shortcut 5-6 skips vertex 12
        g, extra, ids = make_ring()
        eng, em = engine_for(g, extra, ("shortcut_first",), laps=1)
        em.schedule("SHORTCUT_TOGGLE", 0.0, ids[(5, 6)])   # closed from the start -> main route
        self.assertIn(12, visited(eng)[0])

    def test_events_applied_before_cars_move_at_same_time(self):
        g, extra, ids = make_ring()
        eng, em = engine_for(g, extra, ("human",), laps=1)
        em.schedule("ROAD_BLOCKAGE", 0.0, ids[(0, 1)])    # first road blocked at t=0: human must not use it
        eng.step(0.0)
        self.assertEqual(eng.cars[0].dst, 11)              # goes the other way round the ring (Start -> Finish)


# ----------------------------------------------------------------------------- finishing order, time limit, scoring
class TestOrderAndScoring(unittest.TestCase):
    def test_time_limit_ranks_by_progress(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra, ("human", "fixed_route", "min_distance"), laps=2, time_limit=30.0)
        eng.run(1.0)
        self.assertTrue(eng.is_finished())
        res = eng.results(1)
        self.assertTrue(all(math.isinf(r.finishTime) for r in res))
        self.assertEqual(sorted(r.finishPosition for r in res), [1, 2, 3])
        key = {c.racer.id: (-c.laps_done, -c.cps_done, c.last_progress, c.racer.id) for c in eng.cars}
        ranked = [r.racerId for r in res]
        self.assertEqual(ranked, sorted(ranked, key=lambda i: key[i]))

    def test_finishers_rank_before_unfinished(self):
        g, extra, _ = make_ring()
        eng, _ = engine_for(g, extra, ("human", "fixed_route", "min_distance"), laps=2)
        a, b, c = eng.cars
        a.laps_done, a.cps_done = 1, 14                    # most progress but did not finish
        b.finish_time, b.laps_done, b.cps_done = 150.0, 2, 20
        c.finish_time, c.laps_done, c.cps_done = 150.0, 2, 20   # same finish time as b -> lower racer id first
        order = [r.racerId for r in eng.results(7)]
        self.assertEqual(order, [1, 2, 0])
        self.assertEqual([r.finishPosition for r in eng.results(7)], [1, 2, 3])
        self.assertTrue(math.isinf(eng.results(7)[2].finishTime))
        self.assertEqual({r.raceId for r in eng.results(7)}, {7})

    def test_distance_vs_cost_route(self):
        g = Graph("two-ways")
        for i, (x, y) in enumerate([(0, 0), (50, 40), (100, 0)]):
            g.add_vertex(Vertex(i, x, y, VertexType.INTERSECTION))
        g.add_edge(Edge(0, 0, 2, 100.0, 1.0, 1.0))         # direct: long but fast
        g.add_edge(Edge(1, 0, 1, 64.1, 20.0, 1.0))         # via 1: shorter in total distance (2 x 64.1 > 100? no)
        g.add_edge(Edge(2, 1, 2, 30.0, 20.0, 1.0))
        g.finalize()
        self.assertEqual(distance_path(g, 0, 2), [0, 1, 2])  # 94.1 < 100
        self.assertEqual(distance_route(g, 0, [1, 2]), [0, 1, 2])

    @unittest.skipUnless(os.path.exists(CIRCUIT1), "tracks/circuit1.json not found")
    def test_circuit1_full_race_and_championship(self):
        eng, g, em = build_race(CIRCUIT1)
        eng.run(1.0)
        res = eng.results(1)
        self.assertTrue(eng.is_finished())
        self.assertLess(eng.time, K.TIME_LIMIT)
        self.assertTrue(all(c.racer.finished for c in eng.cars), [c.reason for c in eng.cars])
        self.assertTrue(all(len(c.lap_times) == K.LAPS for c in eng.cars))
        champ = Championship([r.id for r in default_racers()], total_races=3)
        scored = champ.record_race(res)
        self.assertEqual(sum(1 for r in scored if r.bonusPoints), 1)
        self.assertEqual(max(scored, key=lambda r: r.pointsAwarded).finishPosition <= 2, True)
        self.assertEqual(champ.standings()[0].racerId, min(scored, key=lambda r: r.finishPosition).racerId)

    @unittest.skipUnless(os.path.exists(CIRCUIT1), "tracks/circuit1.json not found")
    def test_circuit1_with_events_is_deterministic(self):
        outs = []
        for _ in range(2):
            eng, g, em = build_race(CIRCUIT1)
            em.schedule("ROAD_BLOCKAGE", 20.0, 3)           # CP... road 3-4 (R1 - CP2) closes at t=20
            em.schedule("OIL_SPILL", 30.0, 9)
            em.schedule("STATION_AVAILABILITY", 40.0, 13)
            eng.run(1.0)
            outs.append([(r.racerId, r.finishPosition, round(r.finishTime, 6)) for r in eng.results(1)])
        self.assertEqual(outs[0], outs[1])


if __name__ == "__main__":
    unittest.main()
