"""Circuit 3 (Person C): spec checklist + opponent detours + full races. Regenerate the file with
python tracks/build_circuit3.py"""
import json
import math
import os
import unittest
from src.core import constants as K
from src.core.models import Racer, VertexType
from src.core.track_io import load_track
from src.game.setup import build_race, default_racers

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PATH = os.path.join(ROOT, "tracks", "circuit3.json")


def edge_between(g, a, b, skip=None):
    return next((e for e, nb in g.all_neighbors(a) if nb == b and e.id != skip), None)


class TestCircuit3Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = load_track(PATH)
        with open(PATH, encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_checkpoints_start_finish(self):
        g = self.g
        self.assertEqual(g.start_vertex(), 0)
        self.assertEqual(sum(v.type == VertexType.FINISH for v in g.vertices.values()), 1)
        orders = sorted(v.checkpointOrder for v in g.vertices.values() if v.checkpointOrder is not None)
        self.assertEqual(orders, list(range(1, 11)))

    def test_required_features(self):
        g = self.g
        types = [v.type for v in g.vertices.values()]
        self.assertGreaterEqual(sum(e.isShortcut for e in g.edges.values()), 2)
        self.assertGreaterEqual(types.count(VertexType.FUEL_STATION), 2)
        self.assertGreaterEqual(types.count(VertexType.NITRO_PICKUP), 1)
        dead = [v.id for v in g.vertices.values() if v.type == VertexType.DEAD_END]
        self.assertTrue(dead)
        self.assertTrue(all(len(g.all_neighbors(v)) == 1 for v in dead))

    def test_has_a_cycle_and_is_connected(self):
        g = self.g
        seen, stack = set(), [0]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            stack.extend(nb for _, nb in g.all_neighbors(u))
        self.assertEqual(seen, set(g.vertices))
        undirected = len(g.edges)
        self.assertGreater(undirected, len(g.vertices) - 1)          # a connected graph with E >= V has a cycle

    def test_geometry_admissible_for_astar(self):
        self.assertEqual(self.g.validate_geometry(), [])

    def test_main_route(self):
        g, route = self.g, self.data["main_route"]
        self.assertEqual((route[0], route[-1]), (g.start_vertex(), g.finish_vertex()))
        for a, b in zip(route, route[1:]):
            self.assertIsNotNone(edge_between(g, a, b), (a, b))
        cps = [v for v in route if g.vertices[v].checkpointOrder is not None]
        self.assertEqual(cps, g.checkpoints_in_order())

    def test_every_detour_is_a_valid_alternative(self):
        g = self.g
        det = self.data["fixed_detour"]
        route = self.data["main_route"]
        needed = [edge_between(g, a, b).id for a, b in zip(route, route[1:])]
        needed.append(edge_between(g, g.finish_vertex(), g.start_vertex()).id)      # lap-2 connector
        for eid in needed:
            self.assertIn(str(eid), det)
        for key, path in det.items():
            e = g.edges[int(key)]
            self.assertIn((path[0], path[-1]), [(e.from_, e.to), (e.to, e.from_)])
            for a, b in zip(path, path[1:]):
                self.assertIsNotNone(edge_between(g, a, b, skip=e.id), "detour %s uses the closed road" % key)

    def test_scripted_events_are_valid(self):
        eng, g, em = build_race(PATH)
        self.assertEqual(len(em.queue), len(self.data["events"]))


class TestCircuit3Races(unittest.TestCase):
    def test_all_racers_finish_two_laps_every_preset(self):
        for preset in K.PRESETS:
            eng, g, em = build_race(PATH, preset=preset)
            eng.run(1.0)
            self.assertTrue(eng.is_finished(), preset)
            self.assertLess(eng.time, K.TIME_LIMIT, preset)
            self.assertTrue(all(c.racer.finished for c in eng.cars), (preset, [c.reason for c in eng.cars]))
            self.assertTrue(all(len(c.lap_times) == K.LAPS for c in eng.cars), preset)

    def test_strategies_actually_differ(self):
        eng, g, em = build_race(PATH)
        eng.run(1.0)
        times = {round(r.finishTime, 3) for r in eng.results(1)}
        self.assertGreaterEqual(len(times), 3)

    def test_scripted_events_all_fire(self):
        eng, g, em = build_race(PATH)
        eng.run(1.0)
        text = "\n".join(em.log)
        for kind in ("NITRO_BOOSTER", "ROAD_BLOCKAGE", "SHORTCUT_TOGGLE", "OIL_SPILL", "SPEED_RESTRICTION",
                     "STATION_AVAILABILITY"):
            self.assertIn(kind + " applied", text)
        self.assertIn("SHORTCUT_TOGGLE reopened", text)

    def test_deterministic(self):
        outs = []
        for _ in range(2):
            eng, g, em = build_race(PATH)
            eng.run(1.0)
            outs.append(([(r.racerId, r.finishPosition, round(r.finishTime, 6)) for r in eng.results(1)], eng.log))
        self.assertEqual(outs[0], outs[1])

    def test_opponent1_survives_closure_of_any_main_route_road(self):
        with open(PATH, encoding="utf-8") as f:
            route = json.load(f)["main_route"]
        g0 = load_track(PATH)
        for a, b in zip(route, route[1:]):
            eng, g, em = build_race(PATH, racers=[Racer(1, "Opp1", False, "fixed_route")], laps=1)
            em.queue = type(em.queue)()                       # drop the scripted events: test this closure alone
            em.schedule("ROAD_BLOCKAGE", 0.0, edge_between(g0, a, b).id)
            eng.run(1.0)
            car = eng.cars[0]
            self.assertTrue(car.racer.finished, "closing road %d-%d: %s" % (a, b, car.reason))

    def test_human_planner_handles_each_preset_after_a_closure(self):
        for preset in K.PRESETS:
            eng, g, em = build_race(PATH, preset=preset, racers=[Racer(0, "You", True, "human")], laps=1)
            em.schedule("ROAD_BLOCKAGE", 5.0, 5)
            eng.run(1.0)
            self.assertTrue(eng.cars[0].racer.finished, preset)


if __name__ == "__main__":
    unittest.main()
