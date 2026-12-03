# Smart Racing Championship (DAA)

A playable 2D top-down racing game that uses graph algorithms, resource planning, event queues and ranking algorithms in the race itself. Opponents use deterministic strategies; there is no machine learning.

## Requirements

- Python 3.10 or newer
- `pygame-ce` for the game and `matplotlib` for experiment charts
- TDM-GCC / g++ with C++17 for the Experiment 3 and 4 harnesses

Install Python dependencies from the project root:

    python -m pip install -r requirements.txt

## Run the game

    python main.py

The menu uses number keys: `1` starts the three-circuit championship, `2` starts a quick race, `3` opens Track Explorer / Route Planner, `4` opens Algorithm Lab, and `5` opens the standings dashboard. `I` opens instructions and `P` cycles Balanced, Speed, Economy and Safety route presets.

In the route planner, click vertices to set endpoints, `A` toggles A* / Dijkstra, `C` toggles point-to-point / ordered-checkpoint mode, `X` toggles road block mode, and arrow keys change the displayed alternative. Press Enter to race. During a race, Space pauses, `N` requests nitro, and dynamic events trigger automatic replanning. In the lab, number keys select panels, Space/Right advances, Left rewinds, and `0` selects the ranking/top-k panel.

## Tests

    python -m unittest discover tests

The Python suite covers graph, routing, resources, events, generation, ranking, championship and race-engine behavior. It currently reports 256 tests with one skipped optional test.

## Experiments

Run Python experiments from the project root. Add `--quick` for a short smoke run.

    python experiments/exp1_bfs_dfs.py
    python experiments/exp2_dijkstra_astar.py
    python experiments/exp5_sorting.py
    python experiments/challenge2_presets.py
    python experiments/challenge3_live_topk.py

Experiments 3 and 4 use the included C++ harnesses and were run with TDM-GCC 10.3.0 and `-O2`. Their raw outputs and reports are in `experiments/results/exp3_*` and `exp4_*`. The five required experiment reports are `exp1_report.md` through `exp5_report.md`; raw CSVs and charts are stored beside them.

## Project structure

- `src/core`: shared graph and data models
- `src/routing`, `src/planning`, `src/events`, `src/generation`: algorithms and dynamic graph features
- `src/game`: race engine, deterministic opponents, scoring and championship state
- `src/gui`: five-screen Pygame app and algorithm lab panels
- `tracks`: three circuit JSON files and track format notes
- `experiments/results`: raw measurements, summaries, charts and reports
- `reports/TECHNICAL_REPORT.md` and `reports/Smart_Racing_Technical_Report.pdf`: submission report

## Team ownership and submission fields

The report leaves group members, registration numbers and section as fields to fill. The final ZIP name must use the actual group registration numbers and section in the instructor's required format; do not submit a guessed name.