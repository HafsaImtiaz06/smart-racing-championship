"""PERSON C. Challenge 3: LIVE top-k analytics with heaps.

LiveTopK keeps the k best entries up to date while results arrive one racer at a time, without re-sorting everybody.
Two indexed heaps (both ordered by the ONE championship comparator, comparator.compare):
    top  : the k best entries, root = the WORST of them (the cut-off entry)
    rest : everybody else,     root = the BEST of them (the first entry outside the top-k)
update(entry) removes the racer's old entry from whichever heap holds it, inserts the new one and repairs the
invariant "every entry in top ranks before every entry in rest" with at most a couple of swaps.
Costs (n racers, k = size of the top): update O(log n); top() O(k log k) (orders the k entries with Heap Sort);
kth() / cutoff in O(1); memory O(n). Compare with re-sorting everything on every update: O(n log n) per update.
"""
import dataclasses
from typing import List, Optional
from ..core.models import ChampionshipEntry
from ..core.results import SortStats
from .comparator import compare
from .sorts import heap_sort


class _IndexedHeap:
    """Binary heap with a position index (racerId -> slot), so any entry can be removed or replaced in O(log n)."""

    def __init__(self, root_is_worst, stats):
        self.a: List[ChampionshipEntry] = []
        self.pos = {}
        self.root_is_worst = root_is_worst
        self.stats = stats

    def __len__(self):
        return len(self.a)

    def __contains__(self, racer_id):
        return racer_id in self.pos

    def _above(self, x, y):
        """True if x belongs nearer the root than y."""
        c = compare(x, y, self.stats)
        return c > 0 if self.root_is_worst else c < 0

    def _swap(self, i, j):
        a = self.a
        a[i], a[j] = a[j], a[i]
        self.pos[a[i].racerId], self.pos[a[j].racerId] = i, j

    def _up(self, i):
        while i > 0:
            p = (i - 1) // 2
            if self._above(self.a[i], self.a[p]):
                self._swap(i, p)
                i = p
            else:
                return

    def _down(self, i):
        a, n = self.a, len(self.a)
        while True:
            l, r, m = 2 * i + 1, 2 * i + 2, i
            if l < n and self._above(a[l], a[m]):
                m = l
            if r < n and self._above(a[r], a[m]):
                m = r
            if m == i:
                return
            self._swap(i, m)
            i = m

    def push(self, e):
        self.a.append(e)
        self.pos[e.racerId] = len(self.a) - 1
        self._up(len(self.a) - 1)

    def peek(self):
        return self.a[0]

    def remove(self, racer_id):
        i = self.pos[racer_id]
        last = len(self.a) - 1
        if i != last:
            self._swap(i, last)
        e = self.a.pop()
        del self.pos[racer_id]
        if i < len(self.a):                      # the former last entry now sits in slot i: restore the heap order
            moved = self.a[i].racerId
            self._up(i)
            self._down(self.pos[moved])
        return e

    def pop(self):
        return self.remove(self.a[0].racerId)


class LiveTopK:
    def __init__(self, k: int, entries=None, stats: Optional[SortStats] = None):
        if k < 1:
            raise ValueError("k must be >= 1")
        self.k = k
        self.stats = stats if stats is not None else SortStats()
        self._top = _IndexedHeap(True, self.stats)
        self._rest = _IndexedHeap(False, self.stats)
        for e in entries or []:
            self.update(e)

    def __len__(self):
        return len(self._top) + len(self._rest)

    def update(self, entry: ChampionshipEntry) -> None:
        """Insert a racer or replace its entry with new values (a COPY is stored, so the caller may keep mutating)."""
        rid = entry.racerId
        if rid in self._top:
            self._top.remove(rid)
        elif rid in self._rest:
            self._rest.remove(rid)
        e = dataclasses.replace(entry)
        (self._top if len(self._top) < self.k else self._rest).push(e)
        self._repair()

    def remove(self, racer_id: int) -> None:
        (self._top if racer_id in self._top else self._rest).remove(racer_id)
        self._repair()

    def _repair(self):
        top, rest = self._top, self._rest
        while len(top) < self.k and len(rest):
            top.push(rest.pop())
        while len(rest) and len(top) and compare(rest.peek(), top.peek(), self.stats) < 0:
            a, b = rest.pop(), top.pop()
            top.push(a)
            rest.push(b)

    def top(self) -> List[ChampionshipEntry]:
        """The k best entries, best first (min(k, n) entries)."""
        return heap_sort(list(self._top.a), stats=self.stats)

    def cutoff(self) -> Optional[ChampionshipEntry]:
        """The k-th best entry (the one that must be beaten to enter the top-k), or None if fewer than k racers."""
        return self._top.peek() if len(self._top) == self.k else None

    def rank_of(self, racer_id: int):
        """1-based rank if the racer is inside the top-k, else None (outside racers are not ordered by this structure)."""
        for i, e in enumerate(self.top(), 1):
            if e.racerId == racer_id:
                return i
        return None
