# Smart Racing Championship
## Design and Analysis of Algorithms - Technical Report

**Project:** Smart Racing Championship - The Algorithmic Racing Challenge  
**Course / section:** Design and Analysis of Algorithms / [FILL SECTION]  
**Group members:** [FILL ACTUAL NAMES]  
**Registration numbers:** [FILL ACTUAL REGISTRATION NUMBERS]  
**Submission date:** [FILL DATE]

## 1. Introduction and problem statement

Smart Racing Championship models a race as travel through a changing road network. A player and three deterministic opponents must visit ten checkpoints in order, conserve fuel, use nitro strategically, and respond when roads or service locations change. The project demonstrates algorithm design through gameplay: route searches choose roads, planning algorithms recommend resources, heaps schedule events, and sorting algorithms rank championship results.

The design prioritizes algorithm correctness and measurable behavior over graphics complexity. The same graph and algorithm implementations serve the race engine, the route planner, the Algorithm Lab and the experiments.

## 2. Architecture and game flow

The program is organized into `src/core`, `src/routing`, `src/planning`, `src/events`, `src/generation`, `src/game`, `src/ranking` and `src/gui`. Circuit data lives in `tracks/*.json`; reproducible studies and raw measurements live in `experiments/`.

The five accessible screens are Main Menu, Track Explorer / Route Planner, Racing Screen, Algorithm Lab / Visualization, and Championship Dashboard. Championship mode advances through circuits 1, 2 and 3; Quick Race runs one circuit. The planner displays reachable checkpoints, preset route alternatives and route cost, distance and estimated time. Race events mutate the existing graph, increment its version and cause route plans to be recalculated. After a race, results update championship points and the dashboard shows the complete ranking and top-k racers.

## 3. Data models, assumptions and rules

Each circuit is an adjacency-list graph `G=(V,E)`. Vertices include unique IDs, map coordinates, type, optional checkpoint order and service availability. Edges include endpoints, non-negative distance, base time, fuel cost, difficulty, status, shortcut flag and directedness. Blocked edges are excluded from routing; restricted roads remain traversable with penalties. Graph updates do not rebuild the graph.

Racers store identity, deterministic strategy, current vertex, fuel, nitro, lap, next checkpoint and elapsed time. Events store type, target, trigger time, priority and insertion sequence; the event key is `(triggerTime, priority, insertionSequence)`. Simultaneous events therefore have a deterministic order. Temporary effects expire independently; cancellation is lazy in the event heap.

Routes optimize the exact non-negative scalar cost

`w_d*(distance/d_ref) + w_t*(effective_time/t_ref) + w_f*(effective_fuel/f_ref) + w_r*((effective_difficulty-1)/4) + w_o*obstacle_penalty`.

The preset weights sum to one and are defined in `src/core/constants.py`. Distance, time and fuel are normalized by graph references; risk and obstacle penalties are bounded. The scalar is a decision aid and cannot make fuel, time and nitro physically interchangeable. The UI also reports distance, time and fuel separately. A* uses the graph's minimum base cost-per-distance ratio times Euclidean distance, which is admissible only when every edge distance is at least the straight-line separation; the tracks are checked for this condition.

The race has two laps by default, a full starting tank, limited nitro and a 900-second time limit. A road closure is applied without rebuilding the graph. Cars already on an edge finish that edge and then replan. If a car has no viable route or fuel plan, it attempts recovery and is marked DNF after the documented wait limit rather than freezing silently. The four racer strategies are human autopilot, fixed route, shortcut first and minimum distance; all are deterministic.

## 4. Algorithm design, correctness and gameplay roles

| Algorithm | Implementation and live role | Correctness basis / complexity |
|---|---|---|
| BFS | `src/routing/bfs.py`; reachability and minimum-edge path in Track Explorer | FIFO frontier discovers vertices by nondecreasing edge count; `O(V+E)` |
| DFS | `src/routing/dfs.py`; traversal, cycle/components analysis and bounded alternative paths | Marks each vertex/edge for traversal; `O(V+E)` for traversal; enumerating simple alternatives is bounded because it can be exponential |
| Dijkstra | `src/routing/dijkstra.py`; non-negative scalar route comparison | Extract-min and relaxations give shortest costs for non-negative edges; `O((V+E) log V)` with a binary heap |
| A* | `src/routing/astar.py`; human autopilot and preset planner | Admissible geometric lower bound; reopens nodes when needed; optimal when assumptions hold; worst case comparable to Dijkstra |
| Dynamic programming | `src/planning/knapsack.py`, `refuel.py`; pickup and refuelling advice | Knapsack state `dp[i][b]` considers exclusion/inclusion; base `dp[0][b]=0`; reconstruction traces the table; `O(mB)` time/space. Refuel DP checks capacity and station rules |
| Greedy | `src/planning/knapsack.py`, `recommend.py`; pickup recommendation by benefit/cost | Zero-cost positive-benefit items first, then descending ratio with deterministic ties; feasible heuristic, not guaranteed optimal; sorting-based `O(m log m)` |
| Backtracking | `src/generation/track.py`; constraint-based placement of checkpoints/services/obstacles | Rejects placements that violate spacing, degree or reachability constraints; exponential worst case, with pruning and bounded retries |
| Kruskal MST | `src/generation/mst.py`; connected undirected backbone before extra roads | Union-find accepts only cycle-free edges and rejects disconnected candidates; `O(E log E)`; extra edges add cycles and alternatives |
| Heap / priority queue | `src/events/queue.py`, `manager.py`; deterministic race events, cancellation and expiry; `src/ranking/live.py` for live top-k | Binary heap push/pop `O(log n)`, peek `O(1)`; lazy cancellation; indexed heaps maintain top-k |
| Merge Sort | `src/ranking/sorts.py`; primary championship ranking | Stable `O(n log n)` with `O(n)` auxiliary storage |
| Quick Sort | `src/ranking/sorts.py`; alternative ranking comparison | Seeded median-of-three pivot, three-way partition; average `O(n log n)`, worst `O(n^2)` |
| Heap Sort | `src/ranking/sorts.py`; third ranking comparison | In-place `O(n log n)` |

All ranking implementations call the same total comparator: higher points, more wins, lower sum of finish positions, lower best fastest lap, then lower racer ID. The dashboard's heap top-k returns the same leading entries as the full sort. The Algorithm Lab calls these shared implementations rather than display-only copies.

## 5. Tests and integration results

The existing Python suite ran with `python -m unittest discover tests`: **256 tests, 1 skipped, OK**. The first sandboxed attempt could not create temporary folders; rerunning with the required temporary directory succeeded. A headless Pygame integration check drew the menu, route planner, race screen, Algorithm Lab (including ranking/top-k), instructions and dashboard, and verified that the selected route preset reaches the race engine. The application started as a Pygame process.

A full default two-lap race ran on each of the three circuits. All four racers finished on every circuit; the championship recorded all three results, reached its complete state, declared racer 2 champion, and returned top three racer IDs [2, 1, 0]. Circuit 2 initially had checkpoint numbers inconsistent with the first visits in its deterministic route. Its ten checkpoint orders were corrected to match that route; no roads or algorithms were changed.

## 6. Experimental studies

All raw data and per-study reports are in `experiments/results/`. Timings exclude generation, rendering and file I/O where the harness permits. They are measurements from one Windows laptop and should not be treated as proofs of asymptotic complexity.

### Experiment 1 - BFS and DFS

Jittered grid graphs used sparse, medium and dense families with 100 to 3,136 vertices. Two warmups and seven timed calls were used. All 504 correctness checks passed. Traversals visited every reachable vertex and examined `2E` arcs on the undirected connected graphs. At 3,136 vertices, BFS averaged 9.59 ms, DFS 19.52 ms and full DFS analysis 56.38 ms. The per-`(V+E)` work stayed broadly stable with noisy outliers, consistent with `O(V+E)` but not proof of it. See `exp1_report.md`, `exp1_raw.csv`, `exp1_verification.csv` and `exp1_runtime.png`.

### Experiment 2 - Dijkstra and A*

Dijkstra and A* were run on identical queries for multiple graph sizes, densities and cost presets. They returned equal optimal costs on every geometry-valid query. A* often expanded fewer vertices, especially on dense grids, but not always faster: a sparse 100-vertex case had fewer expansions but 0.722 ms A* time vs 0.704 ms for Dijkstra. In the deliberate inadmissibility stress test, 15 of 40 A* queries were more expensive, with a worst ratio of 1.069. See `exp2_report.md`, `exp2_raw.csv`, `exp2_admissibility.csv` and `exp2_expanded.png`.

### Experiment 3 - DP and Greedy

The C++17 `-O2` harness used five seeds, five item-count/budget pairs and five-call mean timings. DP matched exhaustive search on all 5,000 small eight-item cases; greedy was worse in 1,475. Across seeds, DP time increased from 0.40 us at 5 items/20 budget to 89.82 us at 80 items/500 budget. The included report lists the assignment example and generated greedy-suboptimal cases. See `exp3_report.md` and `exp3_raw.txt`.

### Experiment 4 - Event priority queue

Five seeds used 100 to 10,000 events with timestamps drawn from `[0,10)` to produce ties, six priorities, cancellations and expirations. Every one of 25 heap drains matched `(time, priority, insertion sequence)`. At 10,000 events, mean insertion/extraction times were 0.593/2.353 ms and the event manager pass averaged 18.067 ms. See `exp4_report.md` and `exp4_raw.txt`.

### Experiment 5 - Sorting and top-k

Random, sorted, reversed and duplicate-heavy rankings were tested from 100 to 20,000 entries. All sorts matched the common comparator and every top-k matched the full-sort prefix. At 20,000 entries, Merge Sort had lower time and comparison count than the alternatives in the recorded distributions. At 10,000 entries, a size-k heap was faster than full sorting for `k/n < 0.5`; full sorting was faster when k approached n. See `exp5_report.md`, `exp5_raw.csv`, `exp5_summary.csv` and the top-k chart.

## 7. Advanced challenges

The generation pipeline builds a connected Kruskal backbone, adds extra roads for cycles/alternatives/shortcuts, uses backtracking for placements and validates generated circuits. Challenge 2 compares Balanced, Speed, Economy and Safety scalar-cost presets; the stored weight sweep and Pareto study show that weighted sums can miss Pareto-optimal routes. Challenge 3 uses indexed heaps for live top-k, with experiment data comparing it against full sorting.

## 8. Limitations and future work

The GUI uses simple graph and racer drawings; it is an educational simulator rather than a physics-heavy arcade game. Weighted scalar route cost hides tradeoffs, so distance, time, fuel and safety remain visible separately. Experiment timing is machine- and interpreter-dependent; synthetic graphs do not represent every road network. The live top-k index adds bookkeeping and has `O(n)` memory. Group identity fields and final ZIP filename must be completed by the students. The visual demo recording and instructor submission remain manual steps.

## 9. Conclusion

Smart Racing Championship connects graph search, dynamic programming, greedy planning, backtracking, MST construction, event heaps and ranking algorithms to actual gameplay or supporting game features. Tests verify core edge cases and integration; raw experiments show measured behavior with explicit limits. The corrected Circuit 2 data now satisfies the fixed-route opponent's checkpoint-order validation. Before submission, fill the group fields, run the final three-race championship on the target machine, inspect the executable, record the demo, and create the ZIP under the official registration-number naming convention.

## References and acknowledgements

The assignment brief `Project (2).md` defines the requirements. Algorithm descriptions and implementation details are documented in this repository's source and experiment reports. Circuits are project JSON data; graphics are drawn with Pygame primitives. Python, pygame-ce and matplotlib are third-party software dependencies declared in `requirements.txt`; no external art assets are included.