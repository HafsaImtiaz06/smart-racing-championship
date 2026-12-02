import random
import unittest
from src.core.models import ChampionshipEntry as E
from src.core.results import SortStats
from src.ranking.comparator import championship_key
from src.ranking.live import LiveTopK


def entry(rng, i, dup=False):
    if dup:
        return E(i, rng.choice([0, 10, 25]), rng.choice([0, 1]), 6, 30.0)
    return E(i, rng.choice([0, 10, 18, 25, 43]), rng.randint(0, 3), rng.randint(3, 12),
             rng.choice([28.0, 30.0, 31.5, 29.2]))


def reference(cur, k):
    return sorted(cur.values(), key=championship_key)[:k]


class TestLiveTopK(unittest.TestCase):
    def stream(self, n, k, updates, seed, dup=False):
        rng = random.Random(seed)
        cur = {i: entry(rng, i, dup) for i in range(n)}
        live = LiveTopK(k, cur.values())
        self.assertEqual(live.top(), reference(cur, k))
        for _ in range(updates):
            i = rng.randrange(n)
            cur[i] = entry(rng, i, dup)                  # keys may get better OR worse
            live.update(cur[i])
            self.assertEqual(live.top(), reference(cur, k))
        return live, cur

    def test_matches_full_sort_after_every_update(self):
        for seed in range(15):
            self.stream(n=30, k=5, updates=80, seed=seed)

    def test_k_edge_cases(self):
        self.stream(n=12, k=1, updates=60, seed=1)
        self.stream(n=12, k=12, updates=60, seed=2)       # k == n
        self.stream(n=12, k=50, updates=60, seed=3)       # k > n
        self.stream(n=1, k=3, updates=20, seed=4)

    def test_duplicate_heavy(self):
        self.stream(n=60, k=7, updates=150, seed=5, dup=True)

    def test_improving_and_worsening_a_top_racer(self):
        live = LiveTopK(2, [E(0, 50), E(1, 40), E(2, 30), E(3, 20)])
        self.assertEqual([e.racerId for e in live.top()], [0, 1])
        live.update(E(0, 10))                              # leader collapses: racer 2 enters the top-2
        self.assertEqual([e.racerId for e in live.top()], [1, 2])
        live.update(E(3, 99))                              # outsider jumps to first place
        self.assertEqual([e.racerId for e in live.top()], [3, 1])

    def test_ties_use_the_full_comparator(self):
        live = LiveTopK(2, [E(5, 10), E(3, 10), E(9, 10), E(1, 10)])
        self.assertEqual([e.racerId for e in live.top()], [1, 3])     # racer id decides

    def test_cutoff_rank_and_remove(self):
        live = LiveTopK(3, [E(i, 100 - i * 10) for i in range(6)])
        self.assertEqual(live.cutoff().racerId, 2)
        self.assertEqual(live.rank_of(1), 2)
        self.assertIsNone(live.rank_of(5))
        live.remove(0)
        self.assertEqual([e.racerId for e in live.top()], [1, 2, 3])
        self.assertEqual(len(live), 5)

    def test_copies_entries(self):
        e = E(0, 10)
        live = LiveTopK(1, [e])
        e.totalPoints = 999                                 # caller mutates its own object: no effect inside
        self.assertEqual(live.top()[0].totalPoints, 10)

    def test_validation_and_counters(self):
        with self.assertRaises(ValueError):
            LiveTopK(0)
        st = SortStats()
        live = LiveTopK(3, stats=st)
        for i in range(20):
            live.update(E(i, i))
        self.assertGreater(st.comparisons, 0)

    def test_update_cost_is_logarithmic_not_linear(self):
        rng = random.Random(7)
        costs = {}
        for n in (200, 3200):
            st = SortStats()
            live = LiveTopK(10, [entry(rng, i) for i in range(n)], stats=st)
            before = st.comparisons
            for _ in range(200):
                live.update(entry(rng, rng.randrange(n)))
            costs[n] = (st.comparisons - before) / 200
        self.assertLess(costs[3200] / costs[200], 4.0)      # n grew 16x; per-update cost grew far less


if __name__ == "__main__":
    unittest.main()
