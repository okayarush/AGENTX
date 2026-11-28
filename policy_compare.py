"""Compare commit-policy variants WITHOUT touching commit_policy.py / state_machine.py.

    python policy_compare.py                 # dev + all trap suites, all variants
    python policy_compare.py --variants tail_gated lag1_refined --seed 42

Variants (all use max_wasted_searches=2):
    tail_gated    stock CommitPolicy("conservative")           -- current behaviour
    no_tail       commit as soon as the candidate is unique & clean (balanced search timing)
    lag1_raw      tail OR (state.words_since_slot_change >= 1 and no sentence punct)
    lag1_wide     lag1_refined + a broad correction-starter blocklist (in-sample on unseen suite)
    lag1_refined  tail OR (own "real-word" lag >= 1, no sentence punct, last token != "i");
                  lag ignores slot-label words (size/uk/waist/brand/...) and the 2nd word
                  of a compound colour ("navy" "blue")
    tail_lag1     tail AND real-word lag >= 1   (lag1 restricted to when a tail is present)
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "DATA"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(DATA_DIR))

import evaluate  # noqa: E402
import trap_test  # noqa: E402
from agent import Agent  # noqa: E402
from anticommerce.commit_policy import CommitPolicy  # noqa: E402
from anticommerce.lexicon import TWO_WORD_COLOURS  # noqa: E402
from search import load_catalogue  # noqa: E402

NON_LAG_TOKENS = {"size", "uk", "waist", "brand", "rupees", "rupaye", "tak"}
# Broad "a correction might be starting" first-words. NOTE: this list overlaps the words
# used by the unseen-cue suite, so results for lag1_wide on that suite are IN-SAMPLE.
WIDE_STARTERS = {
    "i", "hold", "my", "ruko", "galti", "hang", "ek", "scratch", "oh", "no", "nope",
    "wait", "sorry", "actually", "oops", "matlab", "nahi", "rather", "make", "change",
    "forget", "correction", "um", "uh",
}


class VariantPolicy(CommitPolicy):
    """Experimental commit rules layered on the stock safety gates."""

    def __init__(self, rule: str) -> None:
        search_mode = "conservative" if rule == "tail_gated" else "balanced"
        super().__init__(mode=search_mode)
        self.rule = rule
        self._reset_lag()

    def _reset_lag(self) -> None:
        self._ver = -1
        self._wc = 0
        self._lag = 0

    def _update_real_lag(self, state: Any) -> None:
        if state.word_count < self._wc:  # new request
            self._reset_lag()
        if state.slot_version != self._ver:
            self._ver = state.slot_version
            self._lag = 0
        elif state.word_count != self._wc and state.tokens_seen:
            tok = state.tokens_seen[-1]
            prev = state.tokens_seen[-2] if len(state.tokens_seen) > 1 else ""
            if tok not in NON_LAG_TOKENS and (prev, tok) not in TWO_WORD_COLOURS:
                self._lag += 1
        self._wc = state.word_count

    def should_commit(self, state, candidates, truncated, priors) -> bool:  # type: ignore[override]
        self._update_real_lag(state)
        if self.rule == "tail_gated":
            return CommitPolicy.should_commit(self, state, candidates, truncated, priors)

        # Same hard safety gates as the stock policy.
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

        tail = state.in_closing_tail
        if self.rule == "no_tail":
            return True
        if self.rule == "lag1_raw":
            return tail or (
                state.words_since_slot_change >= 1 and not state.ended_with_sentence_punct
            )
        last = state.tokens_seen[-1] if state.tokens_seen else ""
        if self.rule == "lag1_refined":
            return tail or (
                self._lag >= 1 and not state.ended_with_sentence_punct and last != "i"
            )
        if self.rule == "lag1_wide":
            return tail or (
                self._lag >= 1 and not state.ended_with_sentence_punct and last not in WIDE_STARTERS
            )
        if self.rule == "tail_lag1":
            return tail and self._lag >= 1 and last != "i"
        raise ValueError(self.rule)


def make_agent_class(rule: str, max_wasted: int = 2):
    class VariantAgent(Agent):
        def __init__(self, tools):
            super().__init__(tools, max_wasted_searches=max_wasted)
            if rule == "tail_gated":
                self.policy = CommitPolicy("conservative")
            else:
                self.policy = VariantPolicy(rule)

        def start(self, request_id):
            super().start(request_id)
            if hasattr(self.policy, "_reset_lag"):
                self.policy._reset_lag()

    return VariantAgent


def row(label: str, res: list[dict[str, Any]]) -> str:
    s = evaluate.summarise(res)
    return (
        f"  {label:14} acc={s['accuracy']:.3f}  wrong={s['wrong_commits']:3d} "
        f"({s['requests_with_wrong_commit']:2d} req)  early={s['early_share']:6.1%} "
        f"({s['early_words']:.2f}w)  searches={s['searches']:.2f} (wasted {s['wasted']:.2f})  "
        f"score={s['score']:5.1f}"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--variants",
        nargs="+",
        default=["tail_gated", "no_tail", "lag1_raw", "lag1_refined", "tail_lag1"],
    )
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--verbose-wrong", action="store_true", help="print wrong-commit requests")
    ap.add_argument("--json", help="write per-suite/per-variant summary here")
    args = ap.parse_args()

    catalogue = load_catalogue()
    with (DATA_DIR / "dev.jsonl").open(encoding="utf-8") as fh:
        dev = [json.loads(l) for l in fh if l.strip()]
    suites = {"DEV (300)": dev}
    suites.update(trap_test.build_all_suites(dev, catalogue, random.Random(args.seed)))

    summary: dict[str, dict[str, Any]] = {}
    pooled: dict[str, list[dict[str, Any]]] = {v: [] for v in args.variants}
    for name, reqs in suites.items():
        print(f"\n== {name}  n={len(reqs)}")
        summary[name] = {}
        for v in args.variants:
            res, _ = evaluate.run(make_agent_class(v), reqs)
            print(row(v, res))
            summary[name][v] = evaluate.summarise(res)
            if name != "DEV (300)":
                pooled[v].extend(res)
            if args.verbose_wrong:
                for r, q in zip(res, reqs):
                    if r["wrong_commits"]:
                        print(f"      WRONG {r['id']} commits={r['commits']} target={r['target']} :: {q['text']}")
            # per-tag breakdown for the mixed unseen suite
            if name == "unseen_cues_and_vocab":
                for tag in sorted({t for q in reqs for t in q["tags"]}):
                    sub = [r for r in res if tag in r["tags"]]
                    print("     " + row(f"[{tag}]", sub).strip())
    print("\n== ALL TRAP SUITES POOLED (excluding dev)")
    for v in args.variants:
        print(row(v, pooled[v]))
    if args.json:
        Path(args.json).write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
