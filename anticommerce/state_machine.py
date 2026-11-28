"""Streaming word-by-word Slot State Machine for anticipatory commerce.

Tracks evolving filter beliefs across five slots:
    ``category``, ``colour``, ``size``, ``brand``, ``max_price``

Key design goals:
1. **Non-destructive corrections:** Cues like ``"no wait"``, ``"actually"``,
   ``"sorry, I meant"``, ``"change that to"``, ``"nahi"``, ``"matlab"``,
   ``"not X, Y"``, and ``"Y instead of X"`` update ONLY the targeted slot
   without wiping unrelated slots.
2. **Safe modifier buffering:** Multi-word categories (``"running sneakers"``,
   ``"hooded sweatshirt"``, ``"t shirt"``), compound colours (``"navy blue"``,
   ``"olive green"``), sizes (``"extra large"``, ``"das number"``), and word
   prices (``"one thousand five hundred"``, ``"saadhe teen hazaar"``) are
   buffered cleanly so premature partial values never trigger bad commits.
3. **Trap-awareness flags:** Exposes ``in_correction``, ``pending_negation``,
   ``in_unfinished_modifier``, ``price_pending``, ``ended_with_sentence_punct``,
   and ``in_closing_tail`` to gate both search calls and early commits.
"""

from __future__ import annotations

from typing import Any, Optional

from .catalog_priors import CatalogPriors
from .lexicon import (
    APPAREL_SIZE_WORDS,
    BUDGET_INTRO_SINGLE,
    BUDGET_INTRO_THREE,
    BUDGET_INTRO_TWO,
    BUDGET_SUFFIX_SINGLE,
    BUDGET_SUFFIX_TWO,
    CATEGORY_PREFIX_WORDS,
    CLOSING_SINGLE_CUES,
    CLOSING_TWO_CUES,
    CORRECTION_SINGLE_CUES,
    CORRECTION_TWO_CUES,
    FILLER_WORDS,
    FRACTION_OFFSET_WORDS,
    FRACTION_PREFIX_WORDS,
    NUMBER_WORDS,
    SCALE_WORDS,
    SINGLE_LETTER_SIZES,
    SINGLE_WORD_CATEGORIES,
    SINGLE_WORD_COLOURS,
    SIZE_PREFIX_MARKERS,
    SIZE_SUFFIX_MARKERS,
    SLOT_ORDER,
    THREE_WORD_CATEGORIES,
    THREE_WORD_SIZES,
    TWO_WORD_CATEGORIES,
    TWO_WORD_COLOURS,
    TWO_WORD_SIZES,
    VALID_NUMERIC_SIZES,
    clean_word,
    evaluate_number_phrase,
    is_number_like_token,
    parse_numeric_token,
)

# Phrases that introduce a late constraint after a request sounded finished.
LATE_CONNECTOR_WORDS: set[str] = {
    "also",
    "oh",
    "aur",
    "haan",
}

# Prepositions / keywords that strongly imply a slot value is coming next.
SLOT_INTRO_PREPOSITIONS: set[str] = {
    "size",
    "uk",
    "waist",
    "from",
    "by",
    "only",
    "in",
}


class SlotStateMachine:
    """Word-by-word parser and belief state machine over the 5 shopping slots."""

    def __init__(self, priors: CatalogPriors) -> None:
        self.priors = priors
        self.reset()

    def reset(self) -> None:
        """Reset all state for a brand-new streaming request."""
        self.slots: dict[str, Any] = {k: None for k in SLOT_ORDER}
        self.negated: dict[str, set[Any]] = {k: set() for k in SLOT_ORDER}

        self.word_count: int = 0
        self.tokens_seen: list[str] = []
        self.query_tokens: list[str] = []

        # Revision and override tracking.
        self.slot_version: int = 0
        self.correction_count: int = 0
        self.last_slot_updated: Optional[str] = None
        self.slots_changed_this_step: bool = False
        self.slot_overridden_this_step: bool = False
        self._just_set_slot: Optional[str] = None
        self._price_in_progress: bool = False
        self.words_since_slot_change: int = 0

        # Control flags exposed to SearchClient / CommitPolicy.
        self.in_correction: bool = False
        self.correction_age: int = 0
        self.pending_negation: bool = False
        self.in_closing_tail: bool = False
        self.ended_with_sentence_punct: bool = False

        # Multi-word & ambiguous lookahead buffers.
        self.slot_hint: Optional[str] = None
        self.pending_budget_intro: bool = False
        self.price_tokens: list[str] = []
        self.ambig_num_tokens: list[str] = []

        # Small lookahead flags for multi-word cues ("not more than",
        # "instead of", "no wait", "make sure", "one more thing", "for under").
        self._pending_not: bool = False
        self._pending_no: bool = False
        self._pending_not_more: bool = False
        self._pending_instead: bool = False
        self._pending_make: bool = False
        self._pending_for: bool = False
        self._pending_budget_starter: bool = False
        self._pending_connector: bool = False
        self._pending_brand_prefix: Optional[str] = None
        self._pending_cat_prefix: list[str] = []
        self._pending_colour_prefix: Optional[str] = None
        self._pending_size_prefix: list[str] = []

        # Non-filler recent cleaned tokens for 2-word / 3-word phrase matching.
        self._recent_tokens: list[str] = []

    @property
    def price_pending(self) -> bool:
        """True while inside an active budget phrase waiting for completion."""
        return self.pending_budget_intro or bool(self.price_tokens)

    @property
    def in_unfinished_modifier(self) -> bool:
        """True if the latest word started an incomplete modifier, cue, or connector."""
        return bool(
            self.slot_hint
            or self.price_pending
            or self.ambig_num_tokens
            or self._pending_not
            or self._pending_no
            or self._pending_not_more
            or self._pending_instead
            or self._pending_make
            or self._pending_for
            or self._pending_budget_starter
            or self._pending_connector
            or self._pending_brand_prefix
            or self._pending_cat_prefix
            or self._pending_size_prefix
        )

    def reported_filters(self) -> dict[str, Any]:
        """Return a shallow copy of the 5-key filter dict for evaluation logging."""
        return dict(self.slots)

    def _set_slot(
        self, slot: str, value: Any, *, allow_override: bool = True
    ) -> None:
        """Assign ``value`` to ``slot``, preserving unrelated slots cleanly."""
        if value is None:
            return
        # Never commit a negated value unless explicitly re-asserted during
        # an active correction (handled by clearing negation on correction).
        if value in self.negated[slot]:
            if not self.in_correction:
                return
            self.negated[slot].discard(value)

        prev = self.slots[slot]
        if prev == value:
            self.last_slot_updated = slot
            self._just_set_slot = slot
            if self.in_correction:
                self.in_correction = False
                self.correction_age = 0
            return

        if prev is not None and not allow_override:
            return

        # Extending an unfinished spoken price (e.g. "one thousand" -> "one
        # thousand five hundred") refines the same price phrase rather than
        # counting as a user reversal/override.
        extending_price = slot == "max_price" and self._price_in_progress
        if prev is not None and not extending_price:
            self.slot_overridden_this_step = True
            self.correction_count += 1

        self.slots[slot] = value
        self.last_slot_updated = slot
        self._just_set_slot = slot
        self.slot_version += 1
        self.slots_changed_this_step = True
        self.words_since_slot_change = 0

        # Only clear size on category change if the existing size is incompatible
        # with the new category (e.g., shirt->dress preserves size="M").
        if slot == "category" and self.slots["size"] is not None:
            if not self.priors.is_size_valid_for_category(self.slots["size"], value):
                self.slots["size"] = None

        if self.in_correction:
            self.in_correction = False
            self.correction_age = 0

    def _apply_negation(self, slot: str, value: Any) -> None:
        """Record ``value`` as excluded for ``slot``; clear it if currently active."""
        if value is None:
            return
        self.negated[slot].add(value)
        if self.slots[slot] == value:
            self.slots[slot] = None
            self.slot_version += 1
            self.slots_changed_this_step = True
            self.slot_overridden_this_step = True
            # Keep correction window open until replacement arrives.
            self.in_correction = True
            self.correction_age = 0
        self.pending_negation = False

    def _assign_or_negate(self, slot: str, value: Any) -> None:
        """Route a parsed slot value through negation if ``pending_negation`` is set."""
        if self.pending_negation:
            self._apply_negation(slot, value)
        else:
            self._set_slot(slot, value)

    def _flush_price_tokens(self) -> None:
        """Commit buffered budget tokens to ``max_price`` if they form a valid price."""
        if not self.price_tokens:
            self.pending_budget_intro = False
            self._price_in_progress = False
            return
        val = evaluate_number_phrase(self.price_tokens)
        self.price_tokens.clear()
        self.pending_budget_intro = False
        if val is not None and val >= 100:
            self._assign_or_negate("max_price", val)
        self._price_in_progress = False

    def _speculative_price_update(self, tok: str, ended_clause: bool) -> None:
        """Expose valid live ``max_price`` immediately, keeping pending only if extendable."""
        val = evaluate_number_phrase(self.price_tokens)
        if val is not None and val >= 100:
            self._assign_or_negate("max_price", val)
            self._price_in_progress = True

        num_tok = parse_numeric_token(tok)
        is_terminal_price_tok = (
            ended_clause
            or tok in ("hundred", "sau", "so")
            or tok.endswith("k")
            or (num_tok is not None and num_tok >= 100)
        )
        if is_terminal_price_tok and val is not None and val >= 100:
            # Complete immediately so price_pending doesn't block next token/commit.
            self.price_tokens.clear()
            self.pending_budget_intro = False
            self._price_in_progress = False

    def _flush_ambig_num(self, *, next_token: Optional[str] = None) -> None:
        """Resolve buffered standalone number tokens when a non-number arrives."""
        if not self.ambig_num_tokens:
            return
        toks = list(self.ambig_num_tokens)
        self.ambig_num_tokens.clear()

        val = evaluate_number_phrase(toks)
        if val is None:
            return

        # Size context from trailing marker or correction of size slot.
        if next_token in SIZE_SUFFIX_MARKERS:
            if val in VALID_NUMERIC_SIZES:
                self._assign_or_negate("size", str(val))
            return

        if self.in_correction and self.last_slot_updated == "size":
            if val in VALID_NUMERIC_SIZES:
                self._assign_or_negate("size", str(val))
                return

        if self.slot_hint == "size" and val in VALID_NUMERIC_SIZES:
            self._assign_or_negate("size", str(val))
            self.slot_hint = None
            return

        # Bare number >= 200 without prefix: only treat as price if accompanied
        # by budget suffix (handled in update) or explicit currency/k marker.
        if val >= 100 and any(
            t.startswith(("₹", "rs")) or t.endswith("k") for t in toks
        ):
            self._assign_or_negate("max_price", val)

    def _clear_pending_prefixes(self) -> None:
        """Clear incomplete multi-word slot prefixes that didn't complete."""
        self._pending_brand_prefix = None
        self._pending_cat_prefix.clear()
        self._pending_colour_prefix = None
        self._pending_size_prefix.clear()

    def _has_core_slots(self) -> bool:
        """Return True once the shopper has named at least a category or 2+ slots."""
        if self.slots["category"] is not None:
            return True
        filled = sum(1 for v in self.slots.values() if v is not None)
        return filled >= 2

    def update(self, raw_word: str) -> None:
        """Consume the next word from the stream and update slot state."""
        self.word_count += 1
        self.slots_changed_this_step = False
        self.slot_overridden_this_step = False
        prev_just_set_slot = self._just_set_slot
        self._just_set_slot = None

        tok, raw_stripped, ended_clause, ended_sentence = clean_word(raw_word)
        self.ended_with_sentence_punct = ended_sentence

        if not tok:
            return

        self.tokens_seen.append(tok)
        if tok not in FILLER_WORDS and len(tok) > 1:
            self.query_tokens.append(tok)

        # Ignore pure disfluency fillers ("uh", "um", "hmm") without breaking
        # ongoing multi-word phrases, unless they end with sentence punctuation.
        if tok in FILLER_WORDS:
            if ended_clause:
                self._flush_price_tokens()
                self._flush_ambig_num()
            return

        if tok not in ("size", "uk", "waist", "brand", "rupees", "rupaye", "tak"):
            self.words_since_slot_change += 1

        # Auto-expire stale correction flag after several unrelated words so a
        # filler or standalone apology cannot freeze commits indefinitely.
        if self.in_correction:
            self.correction_age += 1
            if self.correction_age > 6:
                self.in_correction = False
                self.correction_age = 0

        # "like" is a filler except in "I'd like" / "would like".
        prev_tok = self._recent_tokens[-1] if self._recent_tokens else ""
        if tok == "like" and prev_tok not in ("i'd", "would", "looks"):
            return

        # ------------------------------------------------------------------
        # 1. Resolve lookahead cues from the previous token first.
        # ------------------------------------------------------------------
        if self._pending_not_more:
            self._pending_not_more = False
            if tok == "than":
                self.pending_budget_intro = True
                self.price_tokens.clear()
                self.in_closing_tail = False
                self._recent_tokens.append(tok)
                return
            # Otherwise fall through; treat earlier "not" as negation.
            self.pending_negation = True

        if self._pending_not:
            self._pending_not = False
            if tok == "more":
                self._pending_not_more = True
                self._recent_tokens.append(tok)
                return
            # True negation ("not black", "not Pacevo").
            self.pending_negation = True
            self.in_closing_tail = False

        if self._pending_no:
            self._pending_no = False
            if tok == "more":
                self._pending_not_more = True
                self._recent_tokens.append(tok)
                return
            # "no," / "no no," / "no wait," / "no change" -> correction.
            self.in_correction = True
            self.correction_age = 0
            self.in_closing_tail = False
            if tok == "no":
                self._recent_tokens.append(tok)
                return

        if self._pending_instead:
            self._pending_instead = False
            if tok == "of":
                # "<NEW> instead of <OLD>": <OLD> is negated without wiping <NEW>.
                self.pending_negation = True
                self._recent_tokens.append(tok)
                return
            # "<OLD>, instead <NEW>": treat as correction before <NEW>.
            self.in_correction = True
            self.correction_age = 0
            self.in_closing_tail = False

        if self._pending_make:
            self._pending_make = False
            if tok in ("that", "it"):
                self.in_correction = True
                self.correction_age = 0
                self.in_closing_tail = False
                self._recent_tokens.append(tok)
                return
            if tok == "sure":
                # "make sure it's ..." introduces a late constraint.
                self._pending_connector = True
                self.in_closing_tail = False
                self._recent_tokens.append(tok)
                return

        if self._pending_for:
            self._pending_for = False
            if tok in ("under", "below"):
                self.pending_budget_intro = True
                self.price_tokens.clear()
                self.in_closing_tail = False
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return
            if self._has_core_slots() and tok in (
                "a",
                "my",
                "the",
                "office",
                "work",
                "college",
                "travel",
            ):
                self.in_closing_tail = True
                self.slot_hint = None

        # Check multi-word "se kam" / "ke andar" if previous word was "se"/"ke"
        # right after an ambiguous number or completed number.
        if prev_tok in ("se", "ke") and (prev_tok, tok) in BUDGET_SUFFIX_TWO:
            if self.ambig_num_tokens:
                val = evaluate_number_phrase(self.ambig_num_tokens)
                self.ambig_num_tokens.clear()
                if val is not None and val >= 100:
                    self._assign_or_negate("max_price", val)
            self._flush_price_tokens()
            self._recent_tokens.append(tok)
            return

        # ------------------------------------------------------------------
        # 2. Check if an active ambiguous number or price phrase continues.
        # ------------------------------------------------------------------
        if self.ambig_num_tokens:
            if tok in SIZE_SUFFIX_MARKERS:
                self._flush_ambig_num(next_token=tok)
                self._recent_tokens.append(tok)
                return
            if tok in BUDGET_SUFFIX_SINGLE:
                val = evaluate_number_phrase(self.ambig_num_tokens)
                self.ambig_num_tokens.clear()
                if val is not None and val >= 100:
                    self._assign_or_negate("max_price", val)
                self._recent_tokens.append(tok)
                return
            if tok in ("se", "ke"):
                # Hold ambig_num_tokens one more word for "se kam" / "ke andar".
                self._recent_tokens.append(tok)
                return
            if tok in SCALE_WORDS:
                # e.g., "pandrah" + "sau", "saadhe teen" + "hazaar" -> price!
                self.price_tokens = list(self.ambig_num_tokens) + [tok]
                self.ambig_num_tokens.clear()
                self.pending_budget_intro = True
                self._speculative_price_update(tok, ended_clause)
                self._recent_tokens.append(tok)
                return
            if is_number_like_token(tok):
                self.ambig_num_tokens.append(tok)
                if ended_clause:
                    self._flush_ambig_num()
                self._recent_tokens.append(tok)
                return
            # Non-number arrived: flush pending ambiguous number before parsing tok.
            self._flush_ambig_num(next_token=tok)

        if self.price_pending:
            if tok in ("se", "ke"):
                self._recent_tokens.append(tok)
                return
            if tok in BUDGET_SUFFIX_SINGLE:
                self._flush_price_tokens()
                self._recent_tokens.append(tok)
                return
            if tok in ("rs", "inr", "₹") and not self.price_tokens:
                self._recent_tokens.append(tok)
                return
            if is_number_like_token(tok):
                self.price_tokens.append(tok)
                self._speculative_price_update(tok, ended_clause)
                self._recent_tokens.append(tok)
                return
            # Non-number token arrived: commit accumulated budget (if any) and
            # continue processing `tok`!
            if self.price_tokens:
                self._flush_price_tokens()
            elif tok not in ("than", "to", "more"):
                self.pending_budget_intro = False
                self._price_in_progress = False

        # ------------------------------------------------------------------
        # 3. Check if a multi-word brand / category / size prefix completes.
        # ------------------------------------------------------------------
        if self._pending_brand_prefix:
            pair_brand = f"{self._pending_brand_prefix} {tok}"
            self._pending_brand_prefix = None
            if pair_brand in self.priors.brands:
                self._assign_or_negate("brand", self.priors.brands[pair_brand])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return

        if self._pending_cat_prefix:
            seq = tuple(self._pending_cat_prefix + [tok])
            self._pending_cat_prefix.clear()
            if len(seq) == 2 and seq in TWO_WORD_CATEGORIES:
                self._assign_or_negate("category", TWO_WORD_CATEGORIES[seq])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return
            if seq == ("pair", "of"):
                self._pending_cat_prefix = ["pair", "of"]
                self._recent_tokens.append(tok)
                return
            if len(seq) == 3 and seq in THREE_WORD_CATEGORIES:
                self._assign_or_negate("category", THREE_WORD_CATEGORIES[seq])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return

        if self._pending_size_prefix:
            seq = tuple(self._pending_size_prefix + [tok])
            self._pending_size_prefix.clear()
            if len(seq) == 2 and seq in TWO_WORD_SIZES:
                self._assign_or_negate("size", TWO_WORD_SIZES[seq])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return
            if seq == ("double", "extra"):
                self._pending_size_prefix = ["double", "extra"]
                self._recent_tokens.append(tok)
                return
            if len(seq) == 3 and seq in THREE_WORD_SIZES:
                self._assign_or_negate("size", THREE_WORD_SIZES[seq])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return
            if len(seq) == 2 and all(w in NUMBER_WORDS for w in seq):
                val = NUMBER_WORDS[seq[0]] + NUMBER_WORDS[seq[1]]
                if val in VALID_NUMERIC_SIZES:
                    self._assign_or_negate("size", str(val))
                    self.slot_hint = None
                    self._recent_tokens.append(tok)
                    return

        # ------------------------------------------------------------------
        # 4. Handle cue words (correction, negation, budget intro, closing).
        # ------------------------------------------------------------------
        self._pending_connector = False
        self._pending_budget_starter = False

        if tok == "not":
            self._pending_not = True
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        if tok == "no":
            self._pending_no = True
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        if tok == "instead":
            self._pending_instead = True
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        if tok == "make":
            self._pending_make = True
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        if tok == "for":
            self.slot_hint = None
            # If max_price is already specified and core slots are filled (and
            # not "looking for"), "for" cannot be "for under <price>" and
            # cleanly marks the start of an occasion/recipient closing tail.
            if (
                self._has_core_slots()
                and self.slots.get("max_price") is not None
                and prev_tok != "looking"
                and not self.in_correction
                and not self.pending_negation
            ):
                self.in_closing_tail = True
            else:
                self._pending_for = True
            self._recent_tokens.append(tok)
            return

        if tok in CORRECTION_SINGLE_CUES or (prev_tok, tok) in CORRECTION_TWO_CUES:
            self.in_correction = True
            self.correction_age = 0
            self.in_closing_tail = False
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # Three-word / two-word / single-word budget introducers.
        if (
            len(self._recent_tokens) >= 2
            and (self._recent_tokens[-2], prev_tok, tok) in BUDGET_INTRO_THREE
        ) or (prev_tok, tok) in BUDGET_INTRO_TWO or tok in BUDGET_INTRO_SINGLE:
            self.pending_budget_intro = True
            self.price_tokens.clear()
            self.in_closing_tail = False
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # Budget introducer lookahead starters ("up", "less", "at").
        if tok in ("up", "less", "at"):
            self._pending_budget_starter = True
            self._recent_tokens.append(tok)
            return

        # Late-constraint connectors cancel any premature closing state.
        if tok in LATE_CONNECTOR_WORDS or (prev_tok, tok) in (
            ("one", "more"),
            ("more", "thing"),
            ("ek", "aur"),
            ("aur", "baat"),
        ):
            self._pending_connector = True
            self.in_closing_tail = False
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # Slot-introducing prepositions ("size", "uk", "waist", "from", "by", ...).
        # If `size` was ALREADY just set on the immediately preceding token
        # (e.g. "M size", "9 UK", "32 waist"), this token is a postfix label,
        # NOT a prefix expecting another size token.
        if tok in SIZE_PREFIX_MARKERS:
            if prev_just_set_slot == "size":
                self._just_set_slot = "size"
            else:
                self.slot_hint = "size"
                self.in_closing_tail = False
            self._recent_tokens.append(tok)
            return

        if tok in ("from", "by", "only"):
            self.slot_hint = "brand"
            self._recent_tokens.append(tok)
            return

        if tok == "in":
            self.slot_hint = "colour"
            self._recent_tokens.append(tok)
            return

        # Closing / occasion / politeness tail detection.
        if self._has_core_slots():
            if (
                tok in CLOSING_SINGLE_CUES
                or tok == "thank"
                or (prev_tok, tok) in CLOSING_TWO_CUES
            ):
                if not self.in_correction and not self.pending_negation:
                    self.in_closing_tail = True
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return

        # ------------------------------------------------------------------
        # 5. Match brands, categories, colours, sizes, and numbers.
        # ------------------------------------------------------------------
        # 5a. Multi-word brand prefix ("Kesar" -> "Kesar Loom").
        if any(b.startswith(tok + " ") for b in self.priors.brands):
            self._pending_brand_prefix = tok
            self._recent_tokens.append(tok)
            return

        # Single-word brand.
        if tok in self.priors.brands:
            self._assign_or_negate("brand", self.priors.brands[tok])
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # 5b. Multi-word category prefix ("running", "casual", "hooded", ...).
        if tok in CATEGORY_PREFIX_WORDS:
            self._pending_cat_prefix = [tok]
            self._recent_tokens.append(tok)
            return

        # Single-word category.
        if tok in SINGLE_WORD_CATEGORIES:
            self._assign_or_negate("category", SINGLE_WORD_CATEGORIES[tok])
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # 5c. Compound colour protection ("navy blue" -> navy, "olive green" -> olive).
        if (prev_tok, tok) in TWO_WORD_COLOURS and not self.in_correction:
            # Keep the compound colour rather than overwriting with the 2nd word.
            compound = TWO_WORD_COLOURS[(prev_tok, tok)]
            self._assign_or_negate("colour", compound)
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        if tok in SINGLE_WORD_COLOURS:
            self._assign_or_negate("colour", SINGLE_WORD_COLOURS[tok])
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # 5d. Multi-word size prefixes ("extra small", "extra large", "double XL").
        if tok in ("extra", "double"):
            self._pending_size_prefix = [tok]
            self._recent_tokens.append(tok)
            return

        # Unambiguous apparel sizes ("XS", "XL", "XXL", "2XL", "small", "medium", "large").
        if tok in APPAREL_SIZE_WORDS:
            self._assign_or_negate("size", APPAREL_SIZE_WORDS[tok])
            self.slot_hint = None
            self._recent_tokens.append(tok)
            return

        # Single-letter apparel sizes ("S", "M", "L"): require uppercase raw token
        # OR an active size hint / size correction so words like "s" don't misfire.
        if tok in SINGLE_LETTER_SIZES:
            if (
                raw_stripped.isupper()
                or self.slot_hint == "size"
                or (self.in_correction and self.last_slot_updated == "size")
            ):
                self._assign_or_negate("size", SINGLE_LETTER_SIZES[tok])
                self.slot_hint = None
                self._recent_tokens.append(tok)
                return

        # 5e. Numbers: resolve immediately if in explicit size context, else buffer
        # briefly in `ambig_num_tokens` so "das number", "32 waist", "pandrah sau",
        # or "actually six" disambiguate cleanly on the very next token.
        num_val = parse_numeric_token(tok)
        if num_val is not None:
            if num_val == int(num_val) and int(num_val) in VALID_NUMERIC_SIZES:
                if self.slot_hint == "size":
                    self._assign_or_negate("size", str(int(num_val)))
                    self.slot_hint = None
                    self._recent_tokens.append(tok)
                    return
            # Buffer so "32 waist", "1500 tak", "Rs.1500" resolve accurately.
            self.ambig_num_tokens = [tok]
            if ended_clause:
                self._flush_ambig_num()
            self._recent_tokens.append(tok)
            return

        if tok in NUMBER_WORDS or tok in FRACTION_PREFIX_WORDS or tok in FRACTION_OFFSET_WORDS:
            if self.slot_hint == "size":
                if tok in ("twenty", "thirty"):
                    self._pending_size_prefix = [tok]
                    self._recent_tokens.append(tok)
                    return
                if tok in NUMBER_WORDS and NUMBER_WORDS[tok] in VALID_NUMERIC_SIZES:
                    self._assign_or_negate("size", str(NUMBER_WORDS[tok]))
                    self.slot_hint = None
                    self._recent_tokens.append(tok)
                    return
            self.ambig_num_tokens = [tok]
            if ended_clause:
                self._flush_ambig_num()
            self._recent_tokens.append(tok)
            return

        # Clear dangling slot hint if an unrelated content word appeared.
        if tok not in ("change", "that", "to", "it", "is", "it's", "has", "be"):
            self.slot_hint = None

        self._recent_tokens.append(tok)

    def finalize(self) -> None:
        """Flush any buffered end-of-stream price or ambiguous-number tokens."""
        self._flush_price_tokens()
        self._flush_ambig_num()
        self._clear_pending_prefixes()
        self.slot_hint = None
