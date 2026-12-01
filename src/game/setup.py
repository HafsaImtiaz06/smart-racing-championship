"""PERSON C. Build a ready-to-run race from a circuit JSON (used by Quick Race, Championship and the tests)."""
import json
from ..core import constants as K
from ..core.models import Racer
from ..core.track_io import load_track
from ..events.api import EventManager
from .engine import RaceEngine

NAMES = {0: "You", 1: "Opp1 FixedRoute", 2: "Opp2 Shortcut", 3: "Opp3 MinDist"}
STRATEGIES = {0: "human", 1: "fixed_route", 2: "shortcut_first", 3: "min_distance"}


def default_racers():
    return [Racer(i, NAMES[i], i == K.HUMAN_ID, STRATEGIES[i]) for i in (K.HUMAN_ID,) + tuple(K.OPPONENT_IDS)]


def load_track_extra(path):
    """Everything in the circuit JSON except vertices/edges (main_route, fixed_detour, lap_boundary, events...)."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {k: v for k, v in data.items() if k not in ("vertices", "edges")}


def schedule_scripted_events(manager, extra):
    """JSON 'events': [{type, time, target, duration|null}] -> EventManager.schedule (heap order is deterministic)."""
    for ev in extra.get("events", []):
        manager.schedule(ev["type"], ev["time"], ev["target"], ev.get("duration"))


def build_race(track_path, preset="Balanced", racers=None, laps=None, time_limit=None, human_auto_nitro=True):
    """Returns (engine, graph, event_manager). Fresh graph and event manager every call (races never share state)."""
    g = load_track(track_path)
    extra = load_track_extra(track_path)
    em = EventManager(g)
    schedule_scripted_events(em, extra)
    eng = RaceEngine(g, racers or default_racers(), em, preset, track_extra=extra, laps=laps,
                     time_limit=time_limit, human_auto_nitro=human_auto_nitro)
    return eng, g, em
