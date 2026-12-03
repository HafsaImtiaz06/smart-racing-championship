# Challenge 3 - Live championship analytics

## Objective
Keep the top-k racers up to date while results arrive one racer at a time, using heaps, and compare with re-sorting.

## Environment
Date: 2026-12-02 16:47 | Python 3.13.9 (CPython) | OS: Windows-11-10.0.26200-SP0 | CPU: Intel64 Family 6 Model 142 Stepping 12, GenuineIntel, AMD64, 8 logical cores

## Method
Same update stream (100 updates, seed 1) for the three methods; n = [100, 1000, 5000]; k in {1, 3, 10, n/20, n/2, n}. Timed runs are separate from counted runs and from verification, and only the UPDATE LOOP is timed/counted: creating the initial entries and building the live structure (a one-time cost, column live_build_comparisons_once) are excluded. The live structure is `LiveTopK` (src/ranking/live.py): a heap of the k best (root = worst of them) and a heap of the rest (root = best of them), both indexed by racer id, ordered by the ONE championship comparator.

## Results
Table: challenge3_live_topk.csv; chart: challenge3_live_topk.png.

| n | k | k/n | full ms | heap ms | live ms | full cmp | heap cmp | live cmp | live build cmp (once) |
|---|---|---|---|---|---|---|---|---|---|
| 100 | 1 | 0.01 | 1.0444 | 0.1519 | 0.0288 | 536.2 | 99.0 | 7.1 | 323 |
| 100 | 3 | 0.03 | 1.1718 | 0.1432 | 0.0284 | 536.2 | 118.8 | 10.2 | 394 |
| 100 | 5 | 0.05 | 0.776 | 0.2405 | 0.0508 | 536.2 | 149.8 | 17.4 | 514 |
| 100 | 10 | 0.1 | 1.1679 | 0.2573 | 0.0767 | 536.2 | 233.8 | 43.1 | 716 |
| 100 | 50 | 0.5 | 0.9138 | 0.7532 | 0.427 | 536.2 | 816.7 | 385.3 | 1006 |
| 100 | 100 | 1.0 | 0.9993 | 1.5028 | 1.4602 | 536.2 | 1162.6 | 952.3 | 210 |
| 1000 | 1 | 0.001 | 9.1404 | 1.0878 | 0.019 | 8728.3 | 999.0 | 7.2 | 3418 |
| 1000 | 3 | 0.003 | 12.4043 | 1.7399 | 0.0301 | 8728.3 | 1038.2 | 11.6 | 3643 |
| 1000 | 10 | 0.01 | 11.3675 | 1.0805 | 0.065 | 8728.3 | 1266.3 | 42.8 | 4508 |
| 1000 | 50 | 0.05 | 9.9781 | 1.9252 | 0.4541 | 8728.3 | 2759.7 | 388.1 | 8425 |
| 1000 | 500 | 0.5 | 9.1275 | 10.527 | 6.2431 | 8728.3 | 13910.0 | 7001.2 | 17391 |
| 1000 | 1000 | 1.0 | 8.1463 | 13.0794 | 13.5129 | 8728.3 | 18221.0 | 16012.6 | 2199 |
| 5000 | 1 | 0.0002 | 49.629 | 3.375 | 0.0167 | 55256.8 | 4999.0 | 7.4 | 16648 |
| 5000 | 3 | 0.0006 | 54.9939 | 3.8295 | 0.0228 | 55256.8 | 5067.5 | 11.4 | 17164 |
| 5000 | 10 | 0.002 | 55.1901 | 3.5349 | 0.0486 | 55256.8 | 5404.6 | 43.9 | 19009 |
| 5000 | 250 | 0.05 | 50.8438 | 12.8105 | 2.3814 | 55256.8 | 18335.0 | 3004.6 | 52821 |
| 5000 | 2500 | 0.5 | 55.6516 | 72.0528 | 48.0947 | 55256.8 | 88319.8 | 46656.3 | 106973 |
| 5000 | 5000 | 1.0 | 50.6505 | 89.869 | 94.5178 | 55256.8 | 114515.5 | 103313.4 | 11221 |

Generated highlights at n=5000: with k=1 the live structure needed 7.4 comparisons per update vs 55257 for a full re-sort (0.02 vs 49.63 ms); with k=n it needed 103313 vs 55257 (94.52 vs 50.65 ms).

## Verification
Live top-k and recomputed top-k equal the first k entries of the full ranking after every update, for every (n, k) tested: **YES**.

## Effect of k relative to n (theory)
- update(): removes the racer from one heap and inserts it into one heap, then repairs the invariant with a constant number of swaps: O(log n) comparisons, independent of k. Re-sorting costs O(n log n); recomputing with a size-k heap costs O(n log k).
- top() orders the k entries of the top heap with Heap Sort: O(k log k). So the cost of showing the table grows with k; for k << n it is small, for k = n it is a full sort again (the live structure then only saves the update work, not the display work).
- cutoff() (the k-th entry) is O(1): if the dashboard only needs the qualifying line, k does not matter at all.
- Memory: O(n) for the live structure (it must remember everybody, because any racer can climb into the top-k later); the size-k top-k recomputation needs only O(k) extra but must scan all n entries every time.
- Crossover: when k is close to n, a size-k heap does more work than Merge Sort (see Experiment 5); the live structure is worth it when updates are frequent and k is small relative to n.

## Interpretation

**Effect of k relative to n.** The live structure's cost per update was set by k, not by n. At k = 1 it needed 7.1, 7.2 and 7.4 comparisons per update for n = 100, 1,000 and 5,000 (a 50-fold growth in n), while a full re-sort grew from 536 to 8,728 to 55,257. At k = 10 the cost was about 43 comparisons for all three n (43.1, 42.8, 43.9); at k = 50 it was 385 for n = 100 and 388 for n = 1,000. This matches the theory: update() removes one entry from one heap and inserts it into one heap, O(log n) in the worst case, and top() orders the k entries of the top heap with Heap Sort in O(k log k), which dominates in these runs. Re-sorting costs O(n log n) per update and recomputing with a size-k heap O(n log k).

**Gain over a full re-sort (n = 5,000).** k = 1: 7.4 against 55,257 comparisons (about 7,500 times fewer; 675 times fewer than recomputing with the size-k heap, 4,999). k = 10: 43.9 against 55,257 (about 1,260 times fewer). k = 250 (5% of n): 3,005 against 55,257 (18 times fewer). k = 2,500 (50% of n): 46,656 against 55,257, only 1.18 times fewer. k = 5,000 (k = n): 103,313 against 55,257, so the live structure made 1.87 times MORE comparisons than simply re-sorting, because top() has to order all n entries with Heap Sort on every update. The advantage disappears as k approaches n. In comparisons the live structure also beat recomputing with the size-k heap at every k tested (1.1 times fewer at k = n, 1.9 times fewer at k = n/2, 6 times fewer at k = 5% of n), because it avoids scanning all n entries.

**Runtime.** For n = 5,000 and k = 1, the live structure took 0.017 ms per update, recomputing with the size-k heap took 3.38 ms and a full re-sort took 49.6 ms (the live structure was about 3,000 times faster than re-sorting and about 200 times faster than the size-k recomputation). For k = 250 (5% of n) they took 2.38 ms, 12.8 ms and 50.8 ms (live about 21 times faster than a full re-sort). For k = n they took 94.5 ms, 89.9 ms and 50.7 ms: the live structure was then about 1.9 times SLOWER than a full re-sort and about 5% slower than recomputing with the size-k heap, even though it used slightly fewer comparisons (103,313 against 114,516). The extra time is bookkeeping that comparison counts do not include (the position index of the indexed heaps). The full-sort time stayed between 49.6 and 55.7 ms for every k at n = 5,000, as expected since it sorts everything regardless of k, so the timings are consistent. The comparison counts remain the main evidence because they are deterministic.

**Cost of the structure.** Building the live structure from n entries is a one-time cost (for n = 5,000: 16,648 comparisons at k = 1, up to 106,973 at k = 2,500), excluded from the per-update figures. It needs O(n) memory because any racer can climb into the top-k later, while recomputing the top-k needs only O(k) extra space but must scan all n entries on every update. If the dashboard only needs the cut-off entry (the k-th racer), cutoff() is O(1) and k does not matter.

## Limitations
- Single-racer updates only; a whole race (all racers change at once) is better handled by one re-sort.
- One machine and interpreter; random update stream (see update_stream).
- The live structure always counts comparisons internally (a few integer increments), so its timed runs include that small overhead.
- Timings are noisy on a shared machine (the full-sort time should not depend on k, so differences between rows with the same n show the noise); comparison counts are deterministic and are the more reliable evidence.

## Conclusion
Live top-k with two indexed heaps is the right design for a championship dashboard that shows only the leading racers while results arrive one at a time: the cost per update was almost independent of n and grew with k (7 comparisons at k = 1, 44 at k = 10, against 55,257 for re-sorting at n = 5,000). The advantage depends on k/n: large for k up to a few percent of n, small at k = n/2, and negative at k = n, where a plain re-sort is cheaper in both comparisons and time. All three methods produced identical top-k lists after every one of the updates tested.