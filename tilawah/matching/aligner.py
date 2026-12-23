"""Word-level alignment (SDS 4.5, algorithm 3).

Edit distance over words with two changes:
  * expected words that are already confirmed (the first `start` words of the
    slice) may be skipped at no cost, so old audio in the window is harmless;
  * expected words after the last matched word cost nothing (not yet spoken).
Expected words skipped at or after `start` are charged, so they show up as
missing words.

Costs are scaled by 1000 and every exact match earns a bonus of 1, so the
number of edits always decides first and, between alignments with the same
number of edits, the one with more exact matches wins. (Example: recognised
"alpha charlie" against expected "alpha bravo charlie" is read as "bravo was
skipped", not as "alpha was said in place of bravo".)
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Sequence

from ..models import AlignOp, OpKind, RecognisedWord, Word


@lru_cache(maxsize=65536)
def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def similarity(a: str, b: str) -> float:
    """1.0 for identical words, falling with the number of letter edits."""
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    return 1.0 - levenshtein(a, b) / longest


_SCALE = 1000
_MATCH_BONUS = -1


class WordAligner:
    def __init__(self, sim_threshold: float = 0.85, cost_sub: int = 1, cost_ins: int = 1, cost_del: int = 1):
        self.sim_threshold = sim_threshold
        self.cost_sub = cost_sub
        self.cost_ins = cost_ins
        self.cost_del = cost_del

    def similarity(self, a: str, b: str) -> float:
        return similarity(a, b)

    def is_same(self, a: str, b: str) -> bool:
        # small epsilon: 1 - 1/20 must count as 0.95 even after float rounding
        return similarity(a, b) + 1e-9 >= self.sim_threshold

    def align(
        self,
        expected: Sequence[Word],
        recognised: Sequence[RecognisedWord],
        start: int = 0,
    ) -> List[AlignOp]:
        n, m = len(expected), len(recognised)
        start = max(0, min(start, n))
        INF = 10**12
        c_sub, c_del, c_ins = self.cost_sub * _SCALE, self.cost_del * _SCALE, self.cost_ins * _SCALE
        D = [[INF] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1):
            D[i][0] = 0 if i <= start else D[i - 1][0] + c_del
        for j in range(1, m + 1):
            D[0][j] = j * c_ins
        same = [[False] * m for _ in range(n)]
        for i in range(n):
            for j in range(m):
                same[i][j] = self.is_same(expected[i].text_norm, recognised[j].text_norm)

        def diag(i: int, j: int) -> int:
            return _MATCH_BONUS if same[i - 1][j - 1] else c_sub

        for i in range(1, n + 1):
            for j in range(1, m + 1):
                D[i][j] = min(D[i - 1][j - 1] + diag(i, j), D[i - 1][j] + c_del, D[i][j - 1] + c_ins)

        # trailing expected words are free; on ties take the larger i
        i_end = 0
        best = INF
        for i in range(n + 1):
            if D[i][m] <= best:
                best = D[i][m]
                i_end = i

        # Trace back from the end. When two readings cost the same, put the gap (extra or
        # skipped word) as LATE as possible, so that as many words as possible are confirmed
        # before the difference is reported.
        ops: List[AlignOp] = []
        i, j = i_end, m
        while j > 0 or i > start:
            if j > 0 and D[i][j] == D[i][j - 1] + c_ins:
                ops.append(AlignOp(OpKind.INS, i, j - 1))
                j -= 1
            elif i > 0 and (j > 0 or i > start) and D[i][j] == D[i - 1][j] + c_del:
                ops.append(AlignOp(OpKind.DEL, i - 1, None))
                i -= 1
            elif i > 0 and j > 0 and D[i][j] == D[i - 1][j - 1] + diag(i, j):
                kind = OpKind.MATCH if same[i - 1][j - 1] else OpKind.SUB
                ops.append(AlignOp(kind, i - 1, j - 1))
                i, j = i - 1, j - 1
            else:  # cannot happen for a consistent table
                raise AssertionError("alignment trace-back failed")
        ops.reverse()
        return ops

    def align_full(
        self,
        expected: Sequence[Word],
        recognised: Sequence[RecognisedWord],
    ) -> List[AlignOp]:
        """Full-sequence alignment of an entire verse (trailing skipped words are charged)."""
        n, m = len(expected), len(recognised)
        c_sub, c_del, c_ins = self.cost_sub * _SCALE, self.cost_del * _SCALE, self.cost_ins * _SCALE
        D = [[0] * (m + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            D[i][0] = i * c_del
        for j in range(1, m + 1):
            D[0][j] = j * c_ins
        same = [[self.is_same(expected[i].text_norm, recognised[j].text_norm) for j in range(m)] for i in range(n)]

        def diag(i: int, j: int) -> int:
            return _MATCH_BONUS if same[i - 1][j - 1] else c_sub

        for i in range(1, n + 1):
            for j in range(1, m + 1):
                D[i][j] = min(D[i - 1][j - 1] + diag(i, j), D[i - 1][j] + c_del, D[i][j - 1] + c_ins)

        ops: List[AlignOp] = []
        i, j = n, m
        while i > 0 or j > 0:
            if i > 0 and j > 0 and D[i][j] == D[i - 1][j - 1] + diag(i, j):
                kind = OpKind.MATCH if same[i - 1][j - 1] else OpKind.SUB
                ops.append(AlignOp(kind, i - 1, j - 1))
                i, j = i - 1, j - 1
            elif i > 0 and D[i][j] == D[i - 1][j] + c_del:
                ops.append(AlignOp(OpKind.DEL, i - 1, None))
                i -= 1
            elif j > 0 and D[i][j] == D[i][j - 1] + c_ins:
                ops.append(AlignOp(OpKind.INS, i, j - 1))
                j -= 1
            else:
                raise AssertionError("full alignment trace-back failed")
        ops.reverse()
        return ops
