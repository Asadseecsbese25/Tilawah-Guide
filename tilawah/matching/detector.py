"""Mistake evaluation (SDS 4.5, algorithm 4).

`evaluate` turns the words recognised in the current audio window into one
decision: ADVANCE (the next n expected words were recited correctly), MISTAKE
(a confirmed mistake) or NONE (nothing to report yet). A difference becomes a
mistake only if the heard word is confident and the same difference is seen in
`persist_k` consecutive evaluations, so noise and unfinished words do not lock
the session.
"""

from __future__ import annotations

from typing import Optional, Sequence, Tuple

from ..models import (
    AlignOp,
    Decision,
    DecisionKind,
    Mistake,
    MistakeKind,
    NO_DECISION,
    OpKind,
    RecognisedWord,
    Word,
    segment_span,
)
from .aligner import WordAligner, levenshtein, similarity
from .opening import strip_opening


class MistakeDetector:
    def __init__(
        self,
        aligner: Optional[WordAligner] = None,
        conf_min: float = 0.5,
        persist_k: int = 2,
        lookahead: int = 6,
        lookback: int = 12,
        stable_gap_s: float = 0.3,
    ):
        self.aligner = aligner or WordAligner()
        self.conf_min = conf_min
        self.persist_k = persist_k
        self.lookahead = lookahead
        self.lookback = lookback
        self.stable_gap_s = stable_gap_s
        self.candidate: Optional[Tuple[MistakeKind, int]] = None
        self.count = 0
        self.last_consumed_end_s: Optional[float] = None
        self.last_consumed_inclusive: bool = False

    # ------------------------------------------------------------- bookkeeping
    @property
    def has_candidate(self) -> bool:
        return self.candidate is not None

    def reset(self) -> None:
        self.candidate = None
        self.count = 0
        self.last_consumed_end_s = None
        self.last_consumed_inclusive = False

    # ---------------------------------------------------------------- evaluate
    def evaluate(
        self,
        state,
        recognised: Sequence[RecognisedWord],
        window_s: Optional[float] = None,
        trailing_silence_s: float = 0.0,
    ) -> Decision:
        """`state` needs `.words`, `.position` and optionally `.opening_seq`, `.opening_starts`."""
        self.last_consumed_end_s = None
        self.last_consumed_inclusive = False
        words: Sequence[Word] = state.words
        pos: int = state.position
        n = len(words)
        if pos >= n:
            return NO_DECISION

        r, tail = self._split_stable(recognised, window_s, trailing_silence_s)
        if pos == 0:
            r = strip_opening(
                r,
                getattr(state, "opening_seq", ()),
                getattr(state, "opening_starts", ()),
                self.aligner.is_same,
            )
        if not r:
            return NO_DECISION

        if getattr(state, "locked", False):
            return self._evaluate_locked(words, pos, r, tail)

        a = max(0, pos - self.lookback)
        b = min(n, pos + max(self.lookahead, len(r) + 2))
        exp = words[a:b]
        start = pos - a
        ops = self.aligner.align(exp, r, start)

        advance = 0
        diff: Optional[AlignOp] = None
        diff_index = -1
        for k, op in enumerate(ops):
            if op.e_idx < start:
                continue  # inside the already confirmed region
            if op.kind == OpKind.MATCH and op.e_idx == start + advance:
                advance += 1
                continue
            diff, diff_index = op, k
            break

        if diff is None:
            self.reset()
            return self._advance(advance)

        mistake = self._classify(diff, diff_index, ops, exp, r, a)
        if mistake is None:
            self.reset()
            return self._advance(advance)

        key = (mistake.kind, mistake.e_idx)
        if key == self.candidate:
            self.count += 1
        else:
            self.candidate = key
            self.count = 1
        if advance > 0:
            return self._advance(advance)  # the mistake is reported on a later cycle
        if self.count >= self.persist_k:
            self.reset()
            return Decision(DecisionKind.MISTAKE, 0, mistake)
        return NO_DECISION

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _advance(n: int) -> Decision:
        return Decision(DecisionKind.ADVANCE, n) if n > 0 else NO_DECISION

    def _split_stable(
        self, recognised: Sequence[RecognisedWord], window_s: Optional[float], trailing_silence_s: float
    ) -> Tuple[list, list]:
        if window_s is None or trailing_silence_s >= self.stable_gap_s:
            return list(recognised), []
        limit = window_s - self.stable_gap_s
        stable = [w for w in recognised if w.end <= limit]
        tail = [w for w in recognised if w.end > limit]
        return stable, tail

    def _evaluate_locked(
        self,
        words: Sequence[Word],
        pos: int,
        r: Sequence[RecognisedWord],
        tail: Sequence[RecognisedWord],
    ) -> Decision:
        """While LOCKED, ignore stray words before the correction and unlock as
        soon as the marked word (and any following expected words) is heard."""
        same = self.aligner.is_same
        target = words[pos].text_norm
        n = len(words)
        lookback_start = max(0, pos - self.lookback)
        earlier_same = [
            idx for idx in range(lookback_start, pos)
            if same(words[idx].text_norm, target)
        ]

        best_end = -1
        best_adv = 0
        for j, rw in enumerate(r):
            if not same(target, rw.text_norm):
                continue
            if j > 0 and earlier_same:
                prev_norm = r[j - 1].text_norm
                matches_prev_expected = pos > 0 and same(words[pos - 1].text_norm, prev_norm)
                if not matches_prev_expected and any(
                    idx > 0 and same(words[idx - 1].text_norm, prev_norm)
                    for idx in earlier_same
                ):
                    continue
            adv = 1
            while (
                pos + adv < n
                and j + adv < len(r)
                and same(words[pos + adv].text_norm, r[j + adv].text_norm)
            ):
                adv += 1
            end_idx = j + adv - 1
            if end_idx > best_end or (end_idx == best_end and adv > best_adv):
                best_end = end_idx
                best_adv = adv

        if best_adv <= 0:
            return NO_DECISION

        consumed = r[best_end].end
        if tail:
            self.last_consumed_end_s = min(consumed, tail[0].start)
            self.last_consumed_inclusive = False
        else:
            self.last_consumed_end_s = consumed
            self.last_consumed_inclusive = True
        return Decision(DecisionKind.ADVANCE, best_adv)

    def _classify(
        self,
        diff: AlignOp,
        diff_index: int,
        ops: Sequence[AlignOp],
        exp: Sequence[Word],
        r: Sequence[RecognisedWord],
        a: int,
    ) -> Optional[Mistake]:
        same = self.aligner.is_same
        ok = lambda w: w.conf >= self.conf_min  # noqa: E731
        e = diff.e_idx
        gi = a + e  # index into the session words

        # recognised index of the first word involved in the difference
        r0 = diff.r_idx
        if r0 is None:
            for op in ops[diff_index + 1:]:
                if op.r_idx is not None:
                    r0 = op.r_idx
                    break

        # two words said in the wrong order. If the reciter has said a word after the pair, it must
        # be the expected word after the pair, otherwise the pair is better explained as a skipped
        # or extra word (for example "min marij min nar": skipping the first "min" is not a swap).
        if r0 is not None and r0 + 1 < len(r) and e + 1 < len(exp):
            in_sync_after = not (r0 + 2 < len(r) and e + 2 < len(exp)) or same(
                r[r0 + 2].text_norm, exp[e + 2].text_norm
            )
            if (
                not same(exp[e].text_norm, exp[e + 1].text_norm)
                and same(r[r0].text_norm, exp[e + 1].text_norm)
                and same(r[r0 + 1].text_norm, exp[e].text_norm)
                and ok(r[r0])
                and ok(r[r0 + 1])
                and in_sync_after
            ):
                return Mistake(MistakeKind.ORDER, gi, exp[e].text, r[r0].text)

        if diff.kind == OpKind.SUB:
            heard = r[diff.r_idx]
            if not ok(heard):
                return None
            return Mistake(MistakeKind.WRONG, gi, exp[e].text, heard.text)

        if diff.kind == OpKind.DEL:
            # "missing" only if the reciter has clearly moved on past the word
            for op in ops[diff_index + 1:]:
                if op.kind == OpKind.MATCH and ok(r[op.r_idx]):
                    return Mistake(MistakeKind.MISSING, gi, exp[e].text, None)
            return None  # simply not spoken yet

        if diff.kind == OpKind.INS:
            heard = r[diff.r_idx]
            if not ok(heard):
                return None
            expected = exp[e].text if e < len(exp) else ""
            return Mistake(MistakeKind.EXTRA, gi, expected, heard.text)

        return None


class VerseEvaluator:
    """Evaluates one completed verse utterance against the current expected verse.

    Unlike streaming word-by-word checking, the full audio of the verse is
    transcribed once after a brief pause (or manual Check), avoiding chopped
    window edges and giving Whisper full-verse context.
    """

    def __init__(
        self,
        aligner: Optional[WordAligner] = None,
        conf_min: float = 0.5,
        verse_sim_threshold: float = 0.88,
    ):
        self.aligner = aligner or WordAligner()
        self.conf_min = conf_min
        self.verse_sim_threshold = verse_sim_threshold

    def _matches_span(self, exp: Sequence[Word], r: Sequence[RecognisedWord]) -> Tuple[bool, list]:
        ops = self.aligner.align_full(exp, r)
        if ops and all(op.kind == OpKind.MATCH for op in ops):
            return True, ops
        joined_exp = "".join(w.text_norm for w in exp)
        joined_r = "".join(w.text_norm for w in r)
        if len(joined_exp) < 6:
            return False, ops
        joined_sim = similarity(joined_exp, joined_r)
        # 1) Space split/merge (e.g. "بسم الله" -> "بسملله"): require very high joined similarity
        if len(r) != len(exp) and joined_sim + 1e-9 >= max(0.90, self.verse_sim_threshold):
            return True, ops
        # 2) Same word count with at most one 1-letter mic slip on a short word (e.g. رَبِّ / صِرٰطَ)
        if len(r) == len(exp) and joined_sim + 1e-9 >= self.verse_sim_threshold:
            non_match = [op for op in ops if op.kind != OpKind.MATCH]
            if len(non_match) == 1 and non_match[0].kind == OpKind.SUB:
                op = non_match[0]
                ew = exp[op.e_idx].text_norm
                rw = r[op.r_idx].text_norm
                if levenshtein(ew, rw) <= 1 and similarity(ew, rw) + 1e-9 >= 0.5:
                    return True, ops
        return False, ops

    def evaluate_verse(self, state, recognised: Sequence[RecognisedWord]) -> Decision:
        words: Sequence[Word] = state.words
        pos: int = state.position
        n = len(words)
        if pos >= n or not recognised:
            return NO_DECISION

        r = list(recognised)
        if pos == 0:
            r = strip_opening(
                r,
                getattr(state, "opening_seq", ()),
                getattr(state, "opening_starts", ()),
                self.aligner.is_same,
            )
        if not r:
            return NO_DECISION

        # Ignore pure noise where every word has very low confidence
        noise_floor = min(self.conf_min, 0.35)
        if all(w.conf < noise_floor for w in r):
            return NO_DECISION

        # Find current verse/waqf segment span [v_start, v_end)
        span = segment_span(words, pos)
        if span is None:
            return NO_DECISION
        v_start, v_end = span
        exp = words[v_start:v_end]

        ok, ops = self._matches_span(exp, r)
        if ok:
            return Decision(DecisionKind.ADVANCE, len(exp))

        # Allow reciting 2–3 consecutive short segments/verses in a single breath
        if len(r) > len(exp):
            multi_end = v_end
            for _ in range(2):
                nxt_span = segment_span(words, multi_end)
                if nxt_span is None:
                    break
                multi_end = nxt_span[1]
                multi_exp = words[v_start:multi_end]
                m_ok, _ = self._matches_span(multi_exp, r)
                if m_ok:
                    return Decision(DecisionKind.ADVANCE, len(multi_exp))

        # Verse did not match: collect all faulty word indices and classify the first deviation
        bad_list = []
        first_diff = None
        first_diff_idx = -1
        for k, op in enumerate(ops):
            if op.kind == OpKind.MATCH:
                continue
            if first_diff is None:
                first_diff, first_diff_idx = op, k
            if op.kind in (OpKind.SUB, OpKind.DEL):
                gi = v_start + op.e_idx
            else:  # INS
                gi = v_start + min(op.e_idx, len(exp) - 1)
            if gi not in bad_list:
                bad_list.append(gi)

        if first_diff is None:
            return Decision(DecisionKind.ADVANCE, len(exp))

        mistake = self._classify_verse_mistake(
            first_diff, first_diff_idx, ops, exp, r, v_start, tuple(bad_list)
        )
        return Decision(DecisionKind.MISTAKE, 0, mistake)

    def _classify_verse_mistake(
        self,
        diff: AlignOp,
        diff_index: int,
        ops: Sequence[AlignOp],
        exp: Sequence[Word],
        r: Sequence[RecognisedWord],
        v_start: int,
        bad_indices: Tuple[int, ...],
    ) -> Mistake:
        same = self.aligner.is_same
        e = min(diff.e_idx, len(exp) - 1)
        gi = v_start + e

        r0 = diff.r_idx
        if r0 is None:
            for op in ops[diff_index + 1:]:
                if op.r_idx is not None:
                    r0 = op.r_idx
                    break

        if (
            r0 is not None
            and r0 + 1 < len(r)
            and e + 1 < len(exp)
            and not same(exp[e].text_norm, exp[e + 1].text_norm)
            and same(r[r0].text_norm, exp[e + 1].text_norm)
            and same(r[r0 + 1].text_norm, exp[e].text_norm)
        ):
            pair = tuple(dict.fromkeys((gi, gi + 1, *bad_indices)))
            return Mistake(MistakeKind.ORDER, gi, exp[e].text, r[r0].text, bad_indices=pair)

        if diff.kind == OpKind.SUB:
            heard = r[diff.r_idx].text
            return Mistake(MistakeKind.WRONG, gi, exp[e].text, heard, bad_indices=bad_indices)

        if diff.kind == OpKind.DEL:
            return Mistake(MistakeKind.MISSING, gi, exp[e].text, None, bad_indices=bad_indices)

        heard = r[diff.r_idx].text
        return Mistake(MistakeKind.EXTRA, gi, exp[e].text, heard, bad_indices=bad_indices)
