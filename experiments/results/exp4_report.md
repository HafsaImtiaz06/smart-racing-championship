# Experiment 4 - Event Priority Queue

## Objective
Measure insertion, extraction and event-manager cost as event count grows. Verify deterministic order by `(trigger time, priority, insertion sequence)` and observe cancellation/expiration behavior under simultaneous trigger times.

## Environment
Run on Windows 11 using TDM-GCC 10.3.0 with C++17 and `-O2`, on the same machine used for the other project experiments (Intel Family 6 Model 142, 8 logical processors). The harness reports heap insertion and extraction separately, plus an end-to-end event-manager pass.

## Input generation and procedure
The existing `experiments/exp4.cpp` harness ran with fixed seeds 1-5. Each seed used event counts 100, 500, 1,000, 5,000 and 10,000. Trigger times were sampled from `[0,10)`, priorities from 1-6, and insertion sequence from input order, deliberately creating timestamp and priority ties. The heap was drained and its output checked against the tuple comparator. The manager scheduled randomized events with durations 1-30, cancelled about 10%, then advanced past all expirations. Per-seed raw rows are in `exp4_raw.txt`.

## Metrics and results
Times are means across five seeds, in milliseconds. Heap comparisons/swaps are mean operation counts. The `ordered` field was `yes` in all 25 heap runs; rejected events were zero in this generated workload.

| Events | Insert ms | Extract ms | Heap comparisons | Swaps | Manager ms | Applied | Lazy drops |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 0.003 | 0.013 | 1,044 | 513 | 0.039 | 90.4 | 9.6 |
| 500 | 0.029 | 0.067 | 7,567 | 3,751 | 0.251 | 452.0 | 48.0 |
| 1,000 | 0.057 | 0.146 | 17,163 | 8,530 | 0.574 | 904.0 | 96.0 |
| 5,000 | 0.261 | 0.879 | 109,277 | 54,374 | 4.873 | 4,523.6 | 476.4 |
| 10,000 | 0.593 | 2.353 | 238,664 | 118,873 | 18.067 | 9,050.6 | 949.4 |

## Interpretation
Insertion and extraction times increase with event count while the heap operation counts are consistent with logarithmic work per operation. Extraction is slower than insertion because each pop restores the heap from its root. The manager's total is higher than raw heap insertion/extraction because it applies effects, schedules expiration events and processes lazy-cancelled entries. All seeds preserved deterministic tuple order despite frequent equal timestamps.

## Limitations
The timer resolution and small heaps make absolute times noisy. One compiler and machine were used. The benchmark's event mix and graph are synthetic; it does not model rendering or a player's event actions. The Python `EventQueue` used by gameplay is separately covered by the Python event tests; this C++ harness measures the companion heap implementation.

## Conclusion
The measured queue handled up to 10,000 scheduled events with correct deterministic ordering. Heap operation counts grew in line with `O(log n)` insertion/extraction, while cancellations were safely deferred and dropped lazily. Correctness is supported by the ordering checks and event tests, not by timing alone.