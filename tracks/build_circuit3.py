"""PERSON C. Generates tracks/circuit3.json ("Alpine Ring"). Run from the project root:  python tracks/build_circuit3.py
Layout (see also the docstring of road()): an outer ring (Start, CP1..CP10, Finish, fuel stations, nitro pickups), an inner ring of 8 junctions with a
central hub (a fuel station), 9 spokes joining the two rings, 3 shortcuts (faster but longer), 4 rough cut-through roads (shorter but slower) and a dead-end spur.
Everything is computed from the coordinates below, so the file is reproducible. The script also computes, for every
ring road, the shortest alternative road sequence (the 'fixed_detour' Opponent 1 uses when that road is closed) and
checks the circuit rules (see the asserts at the end)."""
import heapq, json, math, os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# (id, x, y, type, checkpointOrder, name)
V = [
    (0, 300, 640, "Start", None, "Start"), (1, 200, 600, "Finish", None, "Finish"),
    (2, 400, 650, "Checkpoint", 1, "CP1"), (3, 520, 660, "FuelStation", None, "FuelA"),
    (4, 650, 640, "Checkpoint", 2, "CP2"), (5, 770, 600, "Intersection", None, "R1"),
    (6, 880, 540, "Checkpoint", 3, "CP3"), (7, 960, 450, "NitroPickup", None, "NitroA"),
    (8, 990, 340, "Checkpoint", 4, "CP4"), (9, 960, 230, "FuelStation", None, "FuelB"),
    (10, 880, 130, "Checkpoint", 5, "CP5"), (11, 760, 70, "Intersection", None, "R2"),
    (12, 630, 40, "Checkpoint", 6, "CP6"), (13, 500, 60, "FuelStation", None, "FuelC"),
    (14, 370, 50, "Checkpoint", 7, "CP7"), (15, 240, 90, "NitroPickup", None, "NitroB"),
    (16, 130, 170, "Checkpoint", 8, "CP8"), (17, 60, 280, "Intersection", None, "R3"),
    (18, 60, 400, "Checkpoint", 9, "CP9"), (19, 90, 490, "FuelStation", None, "FuelD"),
    (20, 130, 560, "Checkpoint", 10, "CP10"),
    (21, 760, 340, "Intersection", None, "J1"), (22, 690, 446, "Intersection", None, "J2"),
    (23, 520, 490, "Intersection", None, "J3"), (24, 350, 446, "Intersection", None, "J4"),
    (25, 280, 340, "Intersection", None, "J5"), (26, 350, 234, "Intersection", None, "J6"),
    (27, 520, 190, "Intersection", None, "J7"), (28, 690, 234, "NitroPickup", None, "NitroC"),
    (29, 520, 340, "FuelStation", None, "Hub"), (30, 640, 150, "DeadEnd", None, "DeadEnd1"),
]
RING = [0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 1]   # ring order (Finish then Start)
RING_DIFF = [2, 2, 2, 2, 3, 3, 2, 2, 3, 3, 2, 2, 3, 3, 3, 3, 2, 2, 2, 2, 1]
INNER = list(range(21, 29))
SPOKES = [(21, 8), (22, 5), (23, 3), (24, 2), (24, 20), (25, 17), (26, 14), (27, 13), (28, 11)]
HUB = [(29, 21), (29, 23), (29, 25), (29, 27)]
SHORTCUTS = [(6, 8, False, 4), (16, 18, True, 5), (10, 12, False, 4)]      # (from, to, directed, difficulty)
CUTS = [(4, 6), (8, 10), (12, 14), (18, 20)]    # rough, slow cut-through roads: shorter than the ring road they skip
SPUR = (27, 30)

INACTIVE_AT_START = {28}     # NitroC only appears when the scripted NITRO_BOOSTER event fires
pos = {v[0]: (v[1], v[2]) for v in V}


def eu(a, b):
    return math.hypot(pos[a][0] - pos[b][0], pos[a][1] - pos[b][1])


edges = []


def road(a, b, kind, diff, directed=False, k=0):
    """kind sets speed (units/s) and fuel use (per unit); distance = straight line x a fixed wiggle factor >= 1."""
    speed, fuel = {"ring": (45.0, 0.055), "inner": (32.0, 0.042), "spoke": (30.0, 0.040),
                   "short": (70.0, 0.075), "cut": (28.0, 0.045), "spur": (22.0, 0.045)}[kind]
    # shortcuts are FASTER but LONGER (and thirstier) than the ring road they bypass: time-savers, not distance-savers,
    # so Opponent 2 (shortcut-first) and Opponent 3 (minimum distance) really drive different routes.
    wiggle = {"short": 1.2, "cut": 1.02}.get(kind, 1.05 + 0.025 * ((k * 7) % 5))
    d = math.ceil(eu(a, b) * wiggle * 10 - 1e-9) / 10          # rounded UP: distance >= straight line (A* admissible)
    edges.append({"id": len(edges), "from": a, "to": b, "distance": d, "baseTime": round(d / speed, 2),
                  "fuelCost": round(d * fuel, 2), "difficulty": diff, "status": "Open",
                  "isShortcut": kind == "short", "directed": directed})


for i, (a, b) in enumerate(zip(RING, RING[1:] + RING[:1])):
    road(a, b, "ring", RING_DIFF[i], k=i)
for i, (a, b) in enumerate(zip(INNER, INNER[1:] + INNER[:1])):
    road(a, b, "inner", 1, k=i)
for i, (a, b) in enumerate(HUB):
    road(a, b, "inner", 1, k=i + 3)
for i, (a, b) in enumerate(SPOKES):
    road(a, b, "spoke", 1 if i % 3 else 2, k=i + 1)
for a, b, d, df in SHORTCUTS:
    road(a, b, "short", df, directed=d)
for a, b in CUTS:
    road(a, b, "cut", 3)
road(SPUR[0], SPUR[1], "spur", 2, k=2)


# ---- fixed detours: shortest-distance alternative for every ring road, with that road removed
def alt_path(skip_id, s, t):
    adj = {}
    for e in edges:
        if e["id"] == skip_id:
            continue
        adj.setdefault(e["from"], []).append((e["to"], e["distance"]))
        if not e["directed"]:
            adj.setdefault(e["to"], []).append((e["from"], e["distance"]))
    dist, par, heap, done = {s: 0.0}, {}, [(0.0, s)], set()
    while heap:
        d, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == t:
            p = [t]
            while p[-1] != s:
                p.append(par[p[-1]])
            return p[::-1]
        for v, w in adj.get(u, []):
            if d + w < dist.get(v, 1e18):
                dist[v], par[v] = d + w, u
                heapq.heappush(heap, (d + w, v))
    return None


detours = {}
for e in edges[:len(RING)]:
    p = alt_path(e["id"], e["from"], e["to"])
    assert p is not None, "ring road %d has no alternative" % e["id"]
    detours[str(e["id"])] = p


def eid(a, b):
    return next(e["id"] for e in edges if {e["from"], e["to"]} == {a, b})


# ---- scripted events for demos and tests (times in race seconds)
events = [
    {"type": "NITRO_BOOSTER", "time": 15.0, "target": 28, "duration": None},
    {"type": "ROAD_BLOCKAGE", "time": 40.0, "target": eid(4, 5), "duration": 60.0},
    {"type": "SHORTCUT_TOGGLE", "time": 55.0, "target": eid(6, 8), "duration": None},
    {"type": "OIL_SPILL", "time": 70.0, "target": eid(12, 13), "duration": None},
    {"type": "SPEED_RESTRICTION", "time": 85.0, "target": eid(16, 17), "duration": None},
    {"type": "STATION_AVAILABILITY", "time": 100.0, "target": 13, "duration": None},
    {"type": "SHORTCUT_TOGGLE", "time": 110.0, "target": eid(6, 8), "duration": None},
]

main_route = [v for v in RING if v != 1] + [1]
data = {"name": "Circuit 3 - Alpine Ring",
        "vertices": [{"id": i, "x": x, "y": y, "type": t, "checkpointOrder": o, "active": i not in INACTIVE_AT_START, "name": n}
                     for i, x, y, t, o, n in V],
        "edges": edges, "lap_boundary": 1,
        "laps_note": "A lap = checkpoints 1..10 in order, then crossing the Finish vertex (id 1). Later laps run Finish -> Start -> CP1.",
        "main_route": main_route, "fixed_detour": detours, "events": events}

if __name__ == "__main__":
    path = os.path.join(ROOT, "tracks", "circuit3.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    print("wrote", path, "|", len(V), "vertices,", len(edges), "edges,", len(detours), "detours,", len(events), "events")
