"""Challenge 3: live top-k analytics (Person C).  Run from the project root:
    python experiments/challenge3_live_topk.py            full run (about a minute)
    python experiments/challenge3_live_topk.py --quick    tiny run to check that everything works
    python experiments/challenge3_live_topk.py --demo     print a small live leaderboard, no files written
Scenario: n racers; results arrive ONE RACER AT A TIME (U updates, each changes one racer's championship entry) and the
dashboard must show the current top-k after every update. Three ways to do it:
    full sort : re-sort all n entries with Merge Sort, take the first k       O(n log n) per update
    heap top-k: recompute the top-k from scratch with the size-k heap          O(n log k) per update
    live heap : LiveTopK.update + top()  (two indexed heaps, src/ranking/live.py)   O(log n + k log k) per update
Outputs in experiments/results/: challenge3_live_topk.csv, challenge3_live_topk.png, challenge3_report.md"""
import argparse, math, os, random, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from common import *
from src.core.models import ChampionshipEntry
from src.core.results import SortStats
from src.ranking.api import merge_sort, top_k, championship_key
from src.ranking.live import LiveTopK

POINTS_GAINED = [0, 0, 1, 2, 4, 6, 8, 10, 12, 15, 18, 25]


def initial(n, rnd):
    return {i: ChampionshipEntry(i, rnd.randint(0, 120), rnd.randint(0, 4), rnd.randint(8, 40),
                                 round(rnd.uniform(20, 40), 2)) for i in range(n)}


def update_stream(n, count, seed):
    """Reproducible stream of (racerId, points gained, finishing position, lap time) tuples."""
    rnd = random.Random("c3|%d|%d" % (n, seed))
    return [(rnd.randrange(n), rnd.choice(POINTS_GAINED), rnd.randint(1, 10), round(rnd.uniform(20, 40), 2))
            for _ in range(count)]


def apply(entry, gained, pos, lap):
    return ChampionshipEntry(entry.racerId, entry.totalPoints + gained, entry.wins + (1 if gained == 25 else 0),
                             entry.sumOfFinishPositions + pos, min(entry.bestFastestLap, lap))


def run_method(method, base, k, stream, stats=None):
    """Run the whole stream with one method. Returns (top-k list after every update, milliseconds spent in the update
    loop only, comparisons spent building the live structure). Building LiveTopK from the n initial entries is a ONE-TIME
    O(n log n) cost, so it is excluded from the timed loop and from the per-update comparison count and reported apart."""
    cur = dict(base)
    build = 0
    if method == "live":
        live = LiveTopK(k, cur.values(), stats=stats)
        if stats is not None:
            build, stats.comparisons = stats.comparisons, 0
    out = []
    t0 = time.perf_counter()
    for rid, gained, pos, lap in stream:
        cur[rid] = apply(cur[rid], gained, pos, lap)
        if method == "full":
            out.append(merge_sort(list(cur.values()), stats=stats)[:k])
        elif method == "heap":
            out.append(top_k(list(cur.values()), k, stats=stats))
        else:
            live.update(cur[rid])
            out.append(live.top())
    return out, (time.perf_counter() - t0) * 1000.0, build


def demo():
    rnd = random.Random(7)
    cur = initial(10, rnd)
    live = LiveTopK(3, cur.values())
    print("live top-3 of 10 racers; one race result arrives at a time\n")
    for rid, gained, pos, lap in update_stream(10, 6, 3):
        cur[rid] = apply(cur[rid], gained, pos, lap)
        live.update(cur[rid])
        cut = live.cutoff()
        print("racer %d gains %2d pts -> top-3: %s | cut-off: racer %d with %d pts" % (
            rid, gained, ", ".join("R%d(%d)" % (e.racerId, e.totalPoints) for e in live.top()), cut.racerId, cut.totalPoints))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    if args.demo:
        return demo()
    ns = [50, 200] if args.quick else [100, 1000, 5000]
    updates = 15 if args.quick else 100
    rows, all_ok = [], True
    for n in ns:
        stream = update_stream(n, updates, args.seed)
        base = initial(n, random.Random("c3init|%d|%d" % (n, args.seed)))
        ks = sorted({1, 3, 10, max(1, n // 20), n // 2, n} & set(range(1, n + 1)))
        for k in ks:
            cell, build_cmp = {}, 0
            for method in ("full", "heap", "live"):
                _, ms, _ = run_method(method, base, k, stream)                  # timed: no counting, no checks
                st = SortStats()
                _, _, build = run_method(method, base, k, stream, stats=st)     # counted separately
                build_cmp = build if method == "live" else build_cmp
                cell[method] = (ms / updates, st.comparisons / updates)
            # verification (separate): live top-k equals the full ranking after EVERY update
            ref_runs = run_method("full", base, k, stream)[0]
            ok = (run_method("live", base, k, stream)[0] == ref_runs
                  and run_method("heap", base, k, stream)[0] == ref_runs)
            all_ok &= ok
            rows.append([n, k, round(k / n, 4), updates] + [round(cell[m][0], 4) for m in ("full", "heap", "live")]
                        + [round(cell[m][1], 1) for m in ("full", "heap", "live")] + [build_cmp, int(ok)])
            print("n=%d k=%d done" % (n, k))
    head = ["n", "k", "k_over_n", "updates", "full_sort_ms_per_update", "heap_topk_ms_per_update", "live_ms_per_update",
            "full_sort_comparisons_per_update", "heap_topk_comparisons_per_update", "live_comparisons_per_update", "live_build_comparisons_once", "verified"]
    write_csv(os.path.join(RESULTS, "challenge3_live_topk.csv"), head, rows)

    plt = pyplot()
    if plt:
        fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
        for ax, (idx, label) in zip(axes, ((4, "ms per update"), (7, "comparisons per update"))):
            for n, mk in zip(ns, ("o", "s", "^")):
                pts = [r for r in rows if r[0] == n]
                for off, name, col in ((0, "full sort", "#1f77b4"), (1, "heap top-k", "#2ca02c"), (2, "live heap", "#d62728")):
                    ax.plot([r[2] for r in pts], [r[idx + off] for r in pts], mk + "-", color=col, alpha=0.55 + 0.15 * ns.index(n),
                            label="%s, n=%d" % (name, n))
            ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("k / n"); ax.set_ylabel(label)
            ax.set_title("Live top-k: " + label)
        axes[0].legend(fontsize=6, ncol=2)
        fig.tight_layout(); fig.savefig(os.path.join(RESULTS, "challenge3_live_topk.png"), dpi=130); plt.close(fig)

    nb = max(ns)
    small = next(r for r in rows if r[0] == nb and r[1] == min(r2[1] for r2 in rows if r2[0] == nb))
    big = next(r for r in rows if r[0] == nb and r[1] == nb)
    md = ["# Challenge 3 - Live championship analytics (draft sheet, auto-generated)", "",
          "## Objective", "Keep the top-k racers up to date while results arrive one racer at a time, using heaps, and compare with re-sorting.", "",
          "## Environment", env_text(), "",
          "## Method", "Same update stream (%d updates, seed %d) for the three methods; n = %s; k in {1, 3, 10, n/20, n/2, n}. "
          "Timed runs are separate from counted runs and from verification, and only the UPDATE LOOP is timed/counted: creating the "
          "initial entries and building the live structure (a one-time cost, column live_build_comparisons_once) are excluded. The live structure is `LiveTopK` (src/ranking/live.py): "
          "a heap of the k best (root = worst of them) and a heap of the rest (root = best of them), both indexed by racer id, "
          "ordered by the ONE championship comparator." % (updates, args.seed, ns), "",
          "## Results", "Table: challenge3_live_topk.csv; chart: challenge3_live_topk.png.", "",
          md_table(["n", "k", "k/n", "full ms", "heap ms", "live ms", "full cmp", "heap cmp", "live cmp", "live build cmp (once)"],
                   [[r[0], r[1], r[2], r[4], r[5], r[6], r[7], r[8], r[9], r[10]] for r in rows]), "",
          "Generated highlights at n=%d: with k=%d the live structure needed %.1f comparisons per update vs %.0f for a full re-sort "
          "(%.2f vs %.2f ms); with k=n it needed %.0f vs %.0f (%.2f vs %.2f ms)."
          % (nb, small[1], small[9], small[7], small[6], small[4], big[9], big[7], big[6], big[4]), "",
          "## Verification", "Live top-k and recomputed top-k equal the first k entries of the full ranking after every update, "
          "for every (n, k) tested: **%s**." % ("YES" if all_ok else "NO - investigate"), "",
          "## Effect of k relative to n (theory; check it against your table)",
          "- update(): removes the racer from one heap and inserts it into one heap, then repairs the invariant with a constant number of "
          "swaps: O(log n) comparisons, independent of k. Re-sorting costs O(n log n); recomputing with a size-k heap costs O(n log k).",
          "- top() orders the k entries of the top heap with Heap Sort: O(k log k). So the cost of showing the table grows with k; for "
          "k << n it is small, for k = n it is a full sort again (the live structure then only saves the update work, not the display work).",
          "- cutoff() (the k-th entry) is O(1): if the dashboard only needs the qualifying line, k does not matter at all.",
          "- Memory: O(n) for the live structure (it must remember everybody, because any racer can climb into the top-k later); the "
          "size-k top-k recomputation needs only O(k) extra but must scan all n entries every time.",
          "- Crossover: when k is close to n, a size-k heap does more work than Merge Sort (see Experiment 5); the live structure is "
          "worth it when updates are frequent and k is small relative to n.", "",
          "## Interpretation (WRITE THIS YOURSELF)", "- Where does the live structure win by the largest factor, and why? Where does the advantage disappear?",
          "- How do runtime and comparison counts compare? (Python overhead, index bookkeeping in the indexed heaps.)", "",
          "## Limitations", "- Single-racer updates only; a whole race (all racers change at once) is better handled by one re-sort.",
          "- One machine and interpreter; random update stream (see update_stream).",
          "- The live structure always counts comparisons internally (a few integer increments), so its timed runs include that small overhead.",
          "- Timings are noisy on a shared machine (the full-sort time should not depend on k, so differences between rows with the same n show the noise); "
          "comparison counts are deterministic and are the more reliable evidence.", "",
          "## Conclusion (write after the interpretation)", ""]
    with open(os.path.join(RESULTS, "challenge3_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print("all verified:", all_ok)
    print("results written to", RESULTS)


if __name__ == "__main__":
    main()
