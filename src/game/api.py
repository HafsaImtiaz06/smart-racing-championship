"""PERSON C. CONTRACT (frozen).
RaceEngine (engine.py) owns the Racer list, the clock and the main loop. It calls routing.api.plan_route (A) for the
human autopilot, EventManager.advance_to / notify_collected (B), and exposes refuel_advice() backed by
planning.api.refuel_plan (B). It replans a racer whenever Graph.version changed. award_points lives in scoring.py."""
from .scoring import award_points
from .engine import RaceEngine
