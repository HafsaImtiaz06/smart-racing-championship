# Experiment 3 - Dynamic Programming vs Greedy

## Objective
Compare the implemented 0/1 Knapsack dynamic program with the benefit-to-cost greedy heuristic. Measure value, state count and runtime; verify the DP against exhaustive search; record cases where greedy is suboptimal.

## Environment
Run on Windows 11 using TDM-GCC 10.3.0 with C++17 and `-O2`, on the same machine used for the project experiments (Intel Family 6 Model 142, 8 logical processors). Timings exclude process startup and console/file handling; each displayed DP and greedy timing is the mean of five calls on the same item list.

## Input generation and procedure
The existing `experiments/exp3.cpp` harness creates positive integer item costs and benefits using a seeded linear congruential generator. Five seeds (1-5) were run. The size/budget cases were `(m,B) = (5,20), (10,50), (20,100), (40,200), (80,500)`. DP state count is `m*(B+1)`. For each seed, a separate 1,000-case sweep generated 8 items with budget 40; DP was compared with exhaustive enumeration of all 256 subsets, and the harness printed two greedy-suboptimal examples.

## Metrics and results
Values and runtimes below are means across the five seeds. Runtime is microseconds. The complete per-seed output is in `exp3_raw.txt`.

| Items | Budget | Mean DP benefit | Mean greedy benefit | DP states | DP us | Greedy us |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 20 | 288.4 | 288.4 | 105 | 0.40 | 0.15 |
| 10 | 50 | 469.4 | 466.8 | 510 | 1.43 | 0.28 |
| 20 | 100 | 636.0 | 634.2 | 2,020 | 5.48 | 0.61 |
| 40 | 200 | 1,046.0 | 1,039.8 | 8,040 | 21.05 | 1.68 |
| 80 | 500 | 1,457.2 | 1,442.6 | 40,080 | 89.82 | 5.35 |

The DP matched exhaustive search on all 5,000 generated small instances (zero mismatches). Greedy returned a lower benefit on 1,475/5,000 instances. Each seed supplied two explicit counterexamples; for example, at budget 40, costs/benefits `(6,20),(17,13),(6,5),(20,21),(12,20),(7,13),(10,2),(20,5)` produced DP 61 vs greedy 58; `(2,18),(3,9),(9,15),(17,15),(7,17),(9,9),(9,2),(2,21)` produced DP 95 vs greedy 89. The assignment's example (items 6/30, 5/24, 5/24; budget 10) is also part of the project test data.

## Interpretation
The DP's measured work rises with its `m*(B+1)` table size, as expected for a pseudo-polynomial algorithm. Greedy is faster on these inputs because it sorts candidates and scans them, but it is only a heuristic: the generated cases show a lower benefit in 29.5% of the exhaustive sweep. Larger budgets increase DP states even when item count stays fixed, which is why the budget must be bounded for practical use.

## Limitations
Only five seeds were measured. The generated cases use integer, positive costs and benefits and a single budget; they do not model several independent physical resources. Microsecond measurements are short and sensitive to timer resolution and CPU load. Timing is illustrative and does not establish complexity; complexity follows from the recurrence and implementation.

## Conclusion
The DP is the exact choice for this bounded 0/1 model, and its result matched exhaustive search on every checked instance. Greedy is a useful quick recommendation but is not optimal. In gameplay, resource feasibility remains governed by the race's separate fuel and nitro rules; the scalar knapsack budget is a pickup-planning abstraction.