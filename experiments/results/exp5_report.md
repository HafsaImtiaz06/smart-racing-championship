# Experiment 5 - Sorting and top-k (draft sheet, auto-generated)

## Objective
Compare Merge, Quick and Heap Sort on random, sorted, reverse-sorted and duplicate-heavy inputs (runtime and comparison counts as n grows), compare full sorting with size-k heap retrieval for small k and k close to n, and verify every ranking and top-k output against the common comparator.

## Environment
Date: 2026-12-01 12:09 | Python 3.13.9 (CPython) | OS: Windows-11-10.0.26200-SP0 | CPU: Intel64 Family 6 Model 142 Stepping 12, GenuineIntel, AMD64, 8 logical cores

Timing excludes input generation, comparison counting and verification (counted and verified calls are separate).

## Input generation
`make_entries` in this script (distributions in its docstring), seed 1. Families: random, sorted (random input in championship order), reverse (worst first), duplicates (points from {0,10,25}, wins from {0,1}, everything else equal, so only the racer id breaks ties).

## Dataset sizes
Sorts: n = [100, 500, 1000, 2000, 5000, 10000, 20000]. Top-k: n = [1000, 10000], k in {1, 3, 10, 100, n/10, n/2, 99% of n, n}.

## Procedure
Each (family, n, algorithm): 1 warm-up call(s), 3 timed calls (mean, median, stdev reported); one separate call with a SortStats object gives the comparison count (it is deterministic for a given input). Quick Sort: median-of-three pivot, three-way partition. Top-k: size-k heap, then the k survivors are ordered with Heap Sort. The full-sort baseline is Merge Sort followed by taking the first k entries.

## Metrics
runtime (ms); comparisons counted by `comparator.compare` (one per call); comparisons / (n log2 n) to compare against the theoretical growth.

## Results
Per-input tables: exp5_summary.csv (all runs: exp5_raw.csv). Charts: exp5_runtime.png, exp5_comparisons.png, exp5_topk.png. Top-k table: exp5_topk.csv.

Measured highlights at the largest size (generated):
- random, n=20000: comparisons merge 261053, quick 336548, heap 510774; mean runtime merge 264.9 ms, quick 290.1 ms, heap 359.3 ms.
- sorted, n=20000: comparisons merge 139216, quick 329520, heap 529074; mean runtime merge 137.9 ms, quick 249.7 ms, heap 314.9 ms.
- reverse, n=20000: comparisons merge 148016, quick 331364, heap 493307; mean runtime merge 206.3 ms, quick 314.3 ms, heap 344.1 ms.
- duplicates, n=20000: comparisons merge 260832, quick 331502, heap 510531; mean runtime merge 542.9 ms, quick 687.7 ms, heap 1011.1 ms.
- top-k vs full sort at n=10000: size-k heap used fewer comparisons than Merge Sort for every k tested with k/n < 0.5; its runtime was below Merge Sort's for every k tested with k/n < 0.5 (None = for every k tested).

| n | k | k/n | top-k ms | full ms | top-k comparisons | full comparisons | ratio |
|---|---|---|---|---|---|---|---|
| 1000 | 1 | 0.001 | 1.377 | 23.075 | 999 | 8702 | 0.115 |
| 1000 | 3 | 0.003 | 2.781 | 26.951 | 1036 | 8702 | 0.119 |
| 1000 | 10 | 0.01 | 2.1 | 22.082 | 1243 | 8702 | 0.143 |
| 1000 | 100 | 0.1 | 6.905 | 23.332 | 4471 | 8702 | 0.514 |
| 1000 | 500 | 0.5 | 21.895 | 19.757 | 13650 | 8702 | 1.569 |
| 1000 | 990 | 0.99 | 38.312 | 33.259 | 18258 | 8702 | 2.098 |
| 1000 | 1000 | 1.0 | 38.994 | 18.463 | 18262 | 8702 | 2.099 |
| 10000 | 1 | 0.0001 | 20.953 | 323.376 | 9999 | 120487 | 0.083 |
| 10000 | 3 | 0.0003 | 22.212 | 276.992 | 10056 | 120487 | 0.083 |
| 10000 | 10 | 0.001 | 15.485 | 244.453 | 10375 | 120487 | 0.086 |
| 10000 | 100 | 0.01 | 24.392 | 237.48 | 15820 | 120487 | 0.131 |
| 10000 | 1000 | 0.1 | 106.201 | 254.961 | 66043 | 120487 | 0.548 |
| 10000 | 5000 | 0.5 | 361.306 | 241.106 | 195404 | 120487 | 1.622 |
| 10000 | 9900 | 0.99 | 455.837 | 261.159 | 248845 | 120487 | 2.065 |
| 10000 | 10000 | 1.0 | 410.031 | 248.86 | 249300 | 120487 | 2.069 |

## Verification
Sorting results equal the independent reference ranking (`sorted` on the common key) and are permutations of the input for every family, size and algorithm: **YES**.
Top-k outputs equal the first k entries of the full ranking for every k tested: **YES**.
Edge cases (empty, single element, two entries needing the racer-id tie-break): **YES**.

## Interpretation

At n=20,000, Merge Sort used fewer comparisons and less mean time than Quick Sort and Heap Sort in all four recorded distributions. Quick Sort stayed below the tested comparison threshold on sorted and reversed input because it uses a seeded randomized median-of-three pivot; these finite measurements do not prove its average-case complexity. The duplicate-heavy input stresses comparator tie-breaks because racer IDs make keys unique. At n=10,000, size-k heap retrieval was faster and used fewer comparisons for k/n below 0.5; at k/n >= 0.5, full Merge Sort was faster in these runs. Timing variation and Python overhead explain some deviations between comparison counts and runtime.

## Limitations
- One machine and one interpreter (CPython); absolute times will differ elsewhere.
- Comparison counts depend on the comparator being the only source of comparisons; Python's list operations are not counted.
- Random inputs use one seed; other seeds shift the numbers slightly (use --seed).
- The racer id makes every comparator key unique, so the 'equal' bucket of Quick Sort's three-way partition only ever holds the pivot itself: the duplicate-heavy family stresses the comparator's tie-break chain, not equal-key partitioning.
- Theoretical complexity is NOT inferred from these timings; it comes from the analysis of the algorithms.

## Conclusion

All three ranking sorts produced the same complete order under the shared comparator, and top-k exactly matched the first k full-sort entries. The size-k heap is effective for small k; when k approaches n, the work to retain and order nearly every entry removes its advantage.
