"""Experiment 5: Merge / Quick / Heap Sort and size-k heap top-k (Person C).  Run from the project root:
    python experiments/exp5_sorting.py            full run (about a minute or two)
    python experiments/exp5_sorting.py --quick    tiny run to check that everything works
Outputs in experiments/results/: exp5_raw.csv, exp5_summary.csv, exp5_topk.csv, exp5_runtime.png,
exp5_comparisons.png, exp5_topk.png, exp5_report.md"""
import argparse, math, os, random, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from src.core.models import ChampionshipEntry
from src.core.results import SortStats
from src.ranking.api import merge_sort, quick_sort, heap_sort, top_k, championship_key

FAMILIES = ("random", "sorted", "reverse", "duplicates")
ALGOS = (("merge", merge_sort), ("quick", quick_sort), ("heap", heap_sort))


def make_entries(n, family, seed):
    """Reproducible inputs. Entry i has racerId i. Lists are in the order given to the sorts.
      random     : points U{0..250}, wins U{0..5}, sum of positions U{10..60}, best lap U(20,40) rounded to 0.01,
                   then shuffled
      sorted     : the random input already in championship order (best first)          -> already-sorted input
      reverse    : the same, worst first                                                  -> reverse-sorted input
      duplicates : points from {0,10,25}, wins from {0,1}, sum of positions 6, best lap 30.0 for everybody, shuffled:
                   huge groups of equal keys; only the racer id separates them (exercises the final tie-breaker)"""
    rnd = random.Random("%d|%s|%d" % (n, family, seed))
    out = []
    for i in range(n):
        if family == "duplicates":
            out.append(ChampionshipEntry(i, rnd.choice([0, 10, 25]), rnd.choice([0, 1]), 6, 30.0))
        else:
            out.append(ChampionshipEntry(i, rnd.randint(0, 250), rnd.randint(0, 5), rnd.randint(10, 60),
                                         round(rnd.uniform(20, 40), 2)))
    rnd.shuffle(out)
    if family == "sorted":
        out.sort(key=championship_key)
    elif family == "reverse":
        out.sort(key=championship_key, reverse=True)
    return out


def reference(entries):
    """Independent ranking: Python's built-in sort on the common key (NOT one of the algorithms under test)."""
    return sorted(entries, key=championship_key)


def verified(result, entries):
    """result is a permutation of the input AND strictly increasing in the common key (so it equals the reference)."""
    keys = [championship_key(e) for e in result]
    return (sorted(e.racerId for e in result) == sorted(e.racerId for e in entries)
            and all(a < b for a, b in zip(keys, keys[1:])))


def counted(fn, *args):
    st = SortStats()
    out = fn(*args, stats=st)
    return out, st.comparisons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    sizes = [20, 100, 400] if args.quick else [100, 500, 1000, 2000, 5000, 10000, 20000]
    warmup, repeats = (0, 2) if args.quick else (1, 3)
    topk_ns = [200, 1000] if args.quick else [1000, 10000]

    # ---------------- part A: three sorts, four input families ----------------
    raw, summary, all_ok = [], [], True
    for family in FAMILIES:
        for n in sizes:
            data = make_entries(n, family, args.seed)
            for name, fn in ALGOS:
                times, last = time_call(lambda: fn(data), warmup, repeats)          # timed: no counting, no checks
                out, comps = counted(fn, data)                                        # counted separately
                ok = verified(out, data) and out == reference(data)
                all_ok &= ok
                for rep, tm in enumerate(times):
                    raw.append([family, n, name, rep + 1, round(tm, 4), comps, int(ok)])
                mean, med, sd = summarize(times)
                unit = n * math.log2(n) if n > 1 else 1.0
                summary.append([family, n, name, round(mean, 3), round(med, 3), round(sd, 3), comps,
                                round(comps / unit, 3), int(ok)])
        print("done family", family)
    write_csv(os.path.join(RESULTS, "exp5_raw.csv"),
              ["family", "n", "algorithm", "repeat", "runtime_ms", "comparisons", "verified"], raw)
    write_csv(os.path.join(RESULTS, "exp5_summary.csv"),
              ["family", "n", "algorithm", "mean_ms", "median_ms", "stdev_ms", "comparisons",
               "comparisons_per_nlog2n", "verified"], summary)

    # ---------------- part B: size-k heap vs full sort ----------------
    topk_rows, topk_ok = [], True
    for n in topk_ns:
        data = make_entries(n, "random", args.seed)
        ref = reference(data)
        ks = sorted({1, 3, 10, 100, n // 10, n // 2, n - max(1, n // 100), n} & set(range(1, n + 1)))
        ks = [k for k in ks if 1 <= k <= n]
        for k in ks:
            t_top, res = time_call(lambda: top_k(data, k), warmup, repeats)
            t_full, full = time_call(lambda: merge_sort(data)[:k], warmup, repeats)
            _, c_top = counted(top_k, data, k)
            _, c_full = counted(merge_sort, data)
            ok = res == ref[:k] and full == ref[:k]
            topk_ok &= ok
            topk_rows.append([n, k, round(k / n, 4), round(summarize(t_top)[0], 3), round(summarize(t_full)[0], 3),
                              c_top, c_full, round(c_top / c_full, 3), int(ok)])
        print("done top-k n =", n)
    write_csv(os.path.join(RESULTS, "exp5_topk.csv"),
              ["n", "k", "k_over_n", "topk_ms", "full_sort_ms", "topk_comparisons", "full_sort_comparisons",
               "comparison_ratio_topk_over_full", "verified"], topk_rows)

    # ---------------- edge cases (verification only) ----------------
    edge = []
    for label, data in (("empty", []), ("single element", make_entries(1, "random", args.seed)),
                        ("two equal-key entries (racer id decides)",
                         [ChampionshipEntry(9, 5, 1, 4, 30.0), ChampionshipEntry(2, 5, 1, 4, 30.0)])):
        edge.append([label] + [int(fn(data) == reference(data)) for _, fn in ALGOS] + [int(top_k(data, 1) == reference(data)[:1])])
    edge_ok = all(all(r[1:]) for r in edge)

    # ---------------- charts ----------------
    plt = pyplot()
    if plt:
        colors = {"merge": "#1f77b4", "quick": "#d62728", "heap": "#2ca02c"}
        for fname, col, title, ylabel in (("exp5_runtime.png", 3, "Runtime", "mean runtime (ms)"),
                                          ("exp5_comparisons.png", 7, "Comparisons / (n log2 n)", "comparisons / (n log2 n)")):
            fig, axes = plt.subplots(2, 2, figsize=(11, 8))
            for ax, family in zip(axes.flat, FAMILIES):
                for name, _ in ALGOS:
                    pts = sorted([r for r in summary if r[0] == family and r[2] == name], key=lambda r: r[1])
                    ax.plot([r[1] for r in pts], [r[col] for r in pts], "o-", color=colors[name], label=name)
                ax.set_xscale("log")
                if col == 3:
                    ax.set_yscale("log")
                ax.set_title("%s - %s" % (title, family)); ax.set_xlabel("n"); ax.set_ylabel(ylabel)
                ax.legend(fontsize=8)
            fig.tight_layout(); fig.savefig(os.path.join(RESULTS, fname), dpi=130); plt.close(fig)
        n_big = max(r[0] for r in topk_rows)
        pts = [r for r in topk_rows if r[0] == n_big]
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
        axes[0].plot([r[2] for r in pts], [r[3] for r in pts], "o-", label="size-k heap top-k", color="#d62728")
        axes[0].plot([r[2] for r in pts], [r[4] for r in pts], "s--", label="Merge Sort + slice", color="#1f77b4")
        axes[0].set_xscale("log"); axes[0].set_xlabel("k / n"); axes[0].set_ylabel("mean runtime (ms)")
        axes[0].set_title("Runtime, n = %d" % n_big); axes[0].legend()
        axes[1].plot([r[2] for r in pts], [r[5] for r in pts], "o-", label="size-k heap top-k", color="#d62728")
        axes[1].plot([r[2] for r in pts], [r[6] for r in pts], "s--", label="Merge Sort + slice", color="#1f77b4")
        axes[1].set_xscale("log"); axes[1].set_xlabel("k / n"); axes[1].set_ylabel("comparisons")
        axes[1].set_title("Comparisons, n = %d" % n_big); axes[1].legend()
        fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "exp5_topk.png"), dpi=130); plt.close(fig)

    # ---------------- report draft ----------------
    big = max(sizes)
    obs = []
    for family in FAMILIES:
        row = {r[2]: r for r in summary if r[0] == family and r[1] == big}
        obs.append("- %s, n=%d: comparisons merge %d, quick %d, heap %d; mean runtime merge %.1f ms, quick %.1f ms, heap %.1f ms."
                   % (family, big, row["merge"][6], row["quick"][6], row["heap"][6],
                      row["merge"][3], row["quick"][3], row["heap"][3]))
    nb = max(r[0] for r in topk_rows)
    cross_c = next((r[2] for r in topk_rows if r[0] == nb and r[7] >= 1.0), None)
    cross_t = next((r[2] for r in topk_rows if r[0] == nb and r[3] >= r[4]), None)
    obs.append("- top-k vs full sort at n=%d: size-k heap used fewer comparisons than Merge Sort for every k tested with k/n < %s; "
               "its runtime was below Merge Sort's for every k tested with k/n < %s (None = for every k tested)."
               % (nb, cross_c, cross_t))
    md = ["# Experiment 5 - Sorting and top-k (draft sheet, auto-generated)", "",
          "## Objective", "Compare Merge, Quick and Heap Sort on random, sorted, reverse-sorted and duplicate-heavy inputs "
          "(runtime and comparison counts as n grows), compare full sorting with size-k heap retrieval for small k and k close to n, "
          "and verify every ranking and top-k output against the common comparator.", "",
          "## Environment", env_text(), "",
          "Timing excludes input generation, comparison counting and verification (counted and verified calls are separate).", "",
          "## Input generation", "`make_entries` in this script (distributions in its docstring), seed %d. Families: random, "
          "sorted (random input in championship order), reverse (worst first), duplicates (points from {0,10,25}, wins from {0,1}, "
          "everything else equal, so only the racer id breaks ties)." % args.seed, "",
          "## Dataset sizes", "Sorts: n = %s. Top-k: n = %s, k in {1, 3, 10, 100, n/10, n/2, 99%% of n, n}." % (sizes, topk_ns), "",
          "## Procedure", "Each (family, n, algorithm): %d warm-up call(s), %d timed calls (mean, median, stdev reported); one separate "
          "call with a SortStats object gives the comparison count (it is deterministic for a given input). Quick Sort: "
          "median-of-three pivot, three-way partition. Top-k: size-k heap, then the k survivors are ordered with Heap Sort. "
          "The full-sort baseline is Merge Sort followed by taking the first k entries." % (warmup, repeats), "",
          "## Metrics", "runtime (ms); comparisons counted by `comparator.compare` (one per call); comparisons / (n log2 n) to compare "
          "against the theoretical growth.", "",
          "## Results", "Per-input tables: exp5_summary.csv (all runs: exp5_raw.csv). Charts: exp5_runtime.png, exp5_comparisons.png, "
          "exp5_topk.png. Top-k table: exp5_topk.csv.", "",
          "Measured highlights at the largest size (generated):", *obs, "",
          md_table(["n", "k", "k/n", "top-k ms", "full ms", "top-k comparisons", "full comparisons", "ratio"],
                   [[r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]] for r in topk_rows]), "",
          "## Verification",
          "Sorting results equal the independent reference ranking (`sorted` on the common key) and are permutations of the input "
          "for every family, size and algorithm: **%s**." % ("YES" if all_ok else "NO - investigate"),
          "Top-k outputs equal the first k entries of the full ranking for every k tested: **%s**." % ("YES" if topk_ok else "NO - investigate"),
          "Edge cases (empty, single element, two entries needing the racer-id tie-break): **%s**." % ("YES" if edge_ok else "NO - investigate"), "",
          "## Interpretation (WRITE THIS YOURSELF after reading your own numbers)",
          "- Theory: Merge Sort and Heap Sort are O(n log n) in every case, Quick Sort is O(n log n) on average and O(n^2) in the worst case. "
          "Does comparisons/(n log2 n) stay roughly constant as n grows? What does that show, and what does it NOT show?",
          "- Which input families change the comparison counts of each algorithm, and why (already sorted, reversed, many equal keys)?",
          "- Do runtime and comparison counts rank the algorithms the same way? Python overhead matters: discuss swaps, list slicing and recursion.",
          "- Top-k: for which k/n is the size-k heap clearly better? What happens as k approaches n (O(n log k) vs O(n log n))?", "",
          "## Limitations", "- One machine and one interpreter (CPython); absolute times will differ elsewhere.",
          "- Comparison counts depend on the comparator being the only source of comparisons; Python's list operations are not counted.",
          "- Random inputs use one seed; other seeds shift the numbers slightly (use --seed).",
          "- The racer id makes every comparator key unique, so the 'equal' bucket of Quick Sort's three-way partition only ever holds the "
          "pivot itself: the duplicate-heavy family stresses the comparator's tie-break chain, not equal-key partitioning.",
          "- Theoretical complexity is NOT inferred from these timings; it comes from the analysis of the algorithms.", "",
          "## Conclusion (write after the interpretation)", ""]
    with open(os.path.join(RESULTS, "exp5_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("all sorts verified:", all_ok, "| top-k verified:", topk_ok, "| edge cases:", edge_ok)
    print("results written to", RESULTS)


if __name__ == "__main__":
    main()
