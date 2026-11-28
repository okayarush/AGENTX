"""Search-triggering and risk-gated early commit policy.

Why the gates are intentionally asymmetric:
    Scoring awards +0.6 * earliness for a safe early commit, but penalizes
    EACH wrong commit by -1.0 (while voiding earliness on that request).
    Consequently, one wrong commit erases the gain of ~10-15 successful early
    commits. We therefore only commit early when:
      1. The candidate set from a non-truncated search is narrowed to a single
         unambiguous product (or clear margin in balanced mode),
      2. No correction, negation, unfinished modifier, or pending price phrase
         is active,
      3. All core distinguishing slots (category, colour, and size if required)
         are filled, AND
      4. Either the shopper has entered a closing/occasion/politeness tail OR
         (in ``balanced`` mode) a non-clause-ending redundant constraint confirms
         stability without risking a trap reversal.
"""

from __future__ import annotations

from typing import Any

from .catalog_priors import CatalogPriors
from .search_client import SearchClient
from .state_machine import SlotStateMachine


class CommitPolicy:
    """Decides when to spend a remote search and when to commit early."""

    def __init__(self, mode: str = "conservative") -> None:
        if mode not in ("conservative", "balanced"):
            raise ValueError(f"Unknown commit mode: {mode!r}")
        self.mode = mode

    def should_search(
        self,
        state: SlotStateMachine,
        client: SearchClient,
        priors: CatalogPriors,
    ) -> bool:
        """Return True when a counted remote search should run on this word."""
        # Never search while mid-correction, mid-modifier, or mid-price.
        if (
            state.in_correction
            or state.pending_negation
            or state.in_unfinished_modifier
            or state.price_pending
        ):
            return False

        # If cached non-truncated results already cover current slots, stay local.
        if client.cache_covers(state.slots):
            return False

        # When max_wasted_searches == 0 (total budget = 1), spend that single
        # search early ONLY if we're in the closing tail (ready to commit now);
        # otherwise save the 1 search for finish().
        if client.max_total_searches == 1:
            if not state.in_closing_tail:
                return False
            return client.can_search(reserve_for_finish=False)

        if not client.can_search(reserve_for_finish=True):
            return False

        if not priors.is_selective_enough(
            state.slots, in_closing_tail=state.in_closing_tail, page_size=client.page_size
        ):
            return False

        # For sized items, wait for either closing tail OR a 4th constraint
        # (brand or max_price) if we haven't searched yet, unless we're in
        # balanced mode where searching as soon as (cat+col+size) is ready
        # populates the local pool early.
        if state.in_closing_tail:
            return True

        has_brand = state.slots.get("brand") is not None
        has_price = state.slots.get("max_price") is not None
        if self.mode == "balanced":
            return True
        return has_brand or has_price

    @staticmethod
    def compute_confidence(
        state: SlotStateMachine,
        candidates: list[dict[str, Any]],
        truncated: bool,
        priors: CatalogPriors,
    ) -> float:
        """Compute a calibrated [0.0, 1.0] belief confidence for telemetry."""
        if not candidates or state.in_correction or state.pending_negation:
            return 0.0
        if truncated:
            return min(0.45, 1.0 / max(2, len(candidates)))
        if len(candidates) == 1:
            base = 0.85 if state.in_closing_tail else 0.72
            if not priors.requires_size(state.slots.get("category")) or state.slots.get("size"):
                base += 0.10
            if state.in_unfinished_modifier or state.price_pending:
                base -= 0.30
            return round(max(0.0, min(0.99, base)), 3)
        return round(min(0.65, 1.0 / len(candidates)), 3)

    def should_commit(
        self,
        state: SlotStateMachine,
        candidates: list[dict[str, Any]],
        truncated: bool,
        priors: CatalogPriors,
    ) -> bool:
        """Return True only when committing ``candidates[0]`` now is safe."""
        if truncated or len(candidates) != 1:
            return False

        if (
            state.in_correction
            or state.pending_negation
            or state.in_unfinished_modifier
            or state.price_pending
        ):
            return False

        cat = state.slots.get("category")
        if not cat or state.slots.get("colour") is None:
            return False
        if priors.requires_size(cat) and state.slots.get("size") is None:
            return False

        # Primary safety gate: shopper entered an occasion / recipient / polite
        # closing tail (empirically zero reversals follow closing phrases).
        if state.in_closing_tail:
            return True

        # Secondary trigger (balanced mode only): require a 2-word stability
        # lag after the last slot change (and no trailing sentence-ending
        # period) so immediate "no wait / sorry / actually" corrections don't
        # cause wrong commits, while redundant non-closing phrases still earn
        # extra earliness.
        if (
            self.mode == "balanced"
            and not state.ended_with_sentence_punct
            and state.words_since_slot_change >= 2
        ):
            filled = sum(1 for v in state.slots.values() if v is not None)
            if filled >= 4:
                return True

        return False
