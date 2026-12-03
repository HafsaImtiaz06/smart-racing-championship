# Experiments and reproducibility

Run from the project root using the Python environment from `requirements.txt`. Python studies use fixed seeds and keep graph/item generation outside timed calls; correctness checks are reported separately. Each report records its environment, input sizes, method, metrics, interpretation and limitations.

| Study | Run | Main outputs |
|---|---|---|
| 1 - BFS/DFS | `python experiments/exp1_bfs_dfs.py` | `exp1_raw.csv`, summary, verification, chart and report |
| 2 - Dijkstra/A* | `python experiments/exp2_dijkstra_astar.py` | `exp2_raw.csv`, summary, admissibility stress data, chart and report |
| 3 - DP/Greedy | Existing C++ harness `experiments/exp3.cpp`, C++17 `-O2` | `exp3_raw.txt`, `exp3_report.md` |
| 4 - Event heap | Existing C++ harness `experiments/exp4.cpp`, C++17 `-O2` | `exp4_raw.txt`, `exp4_report.md` |
| 5 - Sorting/top-k | `python experiments/exp5_sorting.py` | `exp5_raw.csv`, summary, top-k data, charts and report |

Add `--quick` to the Python experiments for a brief smoke run. The recorded Experiment 3/4 raw files include five fixed seeds. Experiment 3 averages five DP/greedy calls per item set and verifies 1,000 small cases per seed against exhaustive search. Experiment 4 uses timestamps from `[0,10)` to create ties, verifies heap order and reports cancellation/expiration counts.

Challenge studies are in `challenge2_presets.py` and `challenge3_live_topk.py`. Their raw tables, charts and reports are also in `results/`.