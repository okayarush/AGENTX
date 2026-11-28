"""Adversarial Trap-Stream Stress Tester for Anticipatory Commerce.

Generates 5 verified trap suites by mutating ``DATA/dev.jsonl`` requests and
verifying against ``catalogue.csv`` (offline test harness only) that every
mutated target product exists uniquely in the catalogue:
    1. ``mid_reversal``      — mid-sentence "no wait / actually / nahi" overrides
    2. ``end_reversal``      — end-of-request reversals right before/after closing
    3. ``negation_override`` — "not <wrong>, <right>" and "<right> instead of <wrong>"
    4. ``late_constraint``   — strips a key filter and adds it late via connector
    5. ``hinglish_stress``   — unseen Hinglish colours, prices (dedh/saadhe), sizes

Also verifies that the configurable ``--max-wasted-searches`` cap holds on
every single request across all trap suites.
"""

from __future__ import annotations

import argparse
import copy
import json
import random
import re
import sys
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "DATA"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(DATA_DIR))

import evaluate  # noqa: E402
from agent import Agent  # noqa: E402
from search import load_catalogue, search  # noqa: E402


def _unique_target(filters: dict[str, Any]) -> Optional[str]:
    """Return product_id if ``filters`` pinpoint exactly 1 product in catalogue."""
    clean = {k: v for k, v in filters.items() if v is not None}
    hits = search("", clean, k=5)
    if len(hits) == 1:
        return hits[0]["product_id"]
    return None


def _alt_values_by_category(catalogue: list[dict[str, Any]]) -> dict[str, dict[str, list[str]]]:
    """Collect valid alternative colours, sizes, and brands per category."""
    out: dict[str, dict[str, set[str]]] = {}
    for row in catalogue:
        cat = row["category"]
        slot_map = out.setdefault(
            cat, {"colour": set(), "size": set(), "brand": set()}
        )
        if row["colour"]:
            slot_map["colour"].add(row["colour"])
        if row["size"]:
            slot_map["size"].add(row["size"])
        if row["brand"]:
            slot_map["brand"].add(row["brand"])
    return {
        cat: {k: sorted(v) for k, v in m.items()}
        for cat, m in out.items()
    }


def _find_valid_alternative(
    gold: dict[str, Any],
    slot: str,
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> Optional[tuple[str, str]]:
    """Pick an alternative value for ``slot`` that still uniquely identifies 1 product."""
    cat = gold.get("category")
    if not cat or cat not in alts:
        return None
    candidates = [v for v in alts[cat][slot] if v != gold.get(slot)]
    rng.shuffle(candidates)
    for val in candidates:
        trial = dict(gold)
        trial[slot] = val
        target = _unique_target(trial)
        if target is not None:
            return val, target
    return None


def build_mid_reversal_suite(
    reqs: list[dict[str, Any]],
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Insert mid-sentence 'no wait / actually / nahi' overrides into plain requests."""
    cues = [
        "no wait,",
        "actually,",
        "sorry, make that",
        "oops, I meant",
        "nahi,",
    ]
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        words = list(req["words"])
        slot = ("colour", "size", "brand")[idx % 3]
        if gold.get(slot) is None:
            continue
        old_val = gold[slot]
        # Locate old_val literally in words without splitting compound colours
        # ("navy blue" / "olive green").
        match_i = None
        span_end = None
        for i, w in enumerate(words):
            clean_w = w.strip(".,?!").lower()
            if clean_w == old_val.lower():
                match_i = i
                span_end = i + 1
                if (
                    slot == "colour"
                    and i + 1 < len(words)
                    and (clean_w, words[i + 1].strip(".,?!").lower())
                    in {("navy", "blue"), ("olive", "green")}
                ):
                    span_end = i + 2
                break
        if match_i is None:
            continue
        alt = _find_valid_alternative(gold, slot, alts, rng)
        if not alt:
            continue
        new_val, target = alt
        cue = cues[idx % len(cues)]
        insert_text = f"{cue} {'size ' + new_val if slot == 'size' else new_val}"
        new_words = (
            words[:span_end] + insert_text.split() + words[span_end:]
        )
        new_gold = dict(gold)
        new_gold[slot] = new_val
        out.append(
            {
                "id": f"trap-mid-{req['id']}",
                "text": " ".join(new_words),
                "words": new_words,
                "filters": new_gold,
                "target": target,
                "tags": ["trap_mid_reversal"],
            }
        )
        if len(out) >= 40:
            break
    return out


def build_end_reversal_suite(
    reqs: list[dict[str, Any]],
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Place end-of-constraint reversals right before closing tails (or at the end)."""
    end_templates = [
        ("colour", ". no wait, actually in {val}"),
        ("size", ", sorry I meant size {val} instead"),
        ("brand", ". wait, change that to {val} brand"),
    ]
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        slot, tmpl = end_templates[idx % len(end_templates)]
        if gold.get(slot) is None:
            continue
        alt = _find_valid_alternative(gold, slot, alts, rng)
        if not alt:
            continue
        new_val, target = alt
        # Insert the reversal right after the core constraints (before any
        # trailing closing tail) so it stress-tests end-of-spec premature commits.
        split_at = len(req["words"])
        for i, w in enumerate(req["words"]):
            sub = " ".join(req["words"][i:]).lower()
            if any(
                sub.startswith(m)
                for m in (
                    "for a ",
                    "for my ",
                    "for the ",
                    "for office",
                    "as a ",
                    "need it",
                    "nothing too",
                    "if you",
                    "please",
                    "thanks",
                    "thank you",
                )
            ):
                split_at = i
                break
        prefix = " ".join(req["words"][:split_at])
        suffix = " ".join(req["words"][split_at:])
        text = prefix + tmpl.format(val=new_val) + ((" " + suffix) if suffix else "")
        new_words = text.split()
        new_gold = dict(gold)
        new_gold[slot] = new_val
        out.append(
            {
                "id": f"trap-end-{req['id']}",
                "text": text,
                "words": new_words,
                "filters": new_gold,
                "target": target,
                "tags": ["trap_end_reversal"],
            }
        )
        if len(out) >= 40:
            break
    return out


def build_negation_suite(
    reqs: list[dict[str, Any]],
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Construct 'not <wrong>, <right>' and '<right> instead of <wrong>' overrides."""
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        words = list(req["words"])
        slot = "colour" if idx % 2 == 0 else "brand"
        if gold.get(slot) is None:
            continue
        right_val = gold[slot]
        # Verify current gold uniquely matches, and pick a distinct wrong value.
        target = _unique_target(gold)
        if not target:
            continue
        wrongs = [v for v in alts.get(gold["category"], {}).get(slot, []) if v != right_val]
        if not wrongs:
            continue
        wrong_val = rng.choice(wrongs)

        match_i = None
        for i, w in enumerate(words):
            if w.strip(".,?!").lower() == right_val.lower():
                match_i = i
                break
        if match_i is None:
            continue

        if idx % 2 == 0:
            rep = f"not {wrong_val}, {right_val}"
        else:
            rep = f"{right_val} instead of {wrong_val}"
        new_words = words[:match_i] + rep.split() + words[match_i + 1 :]
        out.append(
            {
                "id": f"trap-neg-{req['id']}",
                "text": " ".join(new_words),
                "words": new_words,
                "filters": gold,
                "target": target,
                "tags": ["trap_negation"],
            }
        )
        if len(out) >= 40:
            break
    return out


def build_late_constraint_suite(reqs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Move a mid-sentence filter to the end behind late-constraint connectors."""
    connectors = [
        ", oh and",
        ". also make sure it is",
        ". aur haan,",
        ", one more thing,",
    ]
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        col = gold.get("colour")
        brand = gold.get("brand")
        if not col or not brand:
            continue
        # Move single-word brand to the end cleanly when it appears literally.
        if " " in brand:
            continue
        words = list(req["words"])
        b_idx = next(
            (i for i, w in enumerate(words) if w.strip(".,?!").lower() == brand.lower()),
            None,
        )
        if b_idx is None or b_idx >= len(words) - 3:
            continue
        # Remove optional prepositions right before brand ("by Pacevo", "from Pacevo").
        start_rm = b_idx - 1 if b_idx > 0 and words[b_idx - 1].lower() in ("by", "from", "only") else b_idx
        end_rm = b_idx + 2 if b_idx + 1 < len(words) and words[b_idx + 1].strip(".,").lower() == "brand" else b_idx + 1
        base_words = words[:start_rm] + words[end_rm:]
        conn = connectors[idx % len(connectors)]
        late_phrase = f"{conn} from {brand}"
        text = " ".join(base_words) + late_phrase
        target = _unique_target(gold)
        if not target:
            continue
        out.append(
            {
                "id": f"trap-late-{req['id']}",
                "text": text,
                "words": text.split(),
                "filters": gold,
                "target": target,
                "tags": ["trap_late_constraint"],
            }
        )
        if len(out) >= 40:
            break
    return out


def build_hinglish_stress_suite(
    catalogue: list[dict[str, Any]], rng: random.Random
) -> list[dict[str, Any]]:
    """Generate unseen Hinglish requests with varied colours, prices, and sizes."""
    hi_colours = {
        "white": "safed",
        "blue": "neela",
        "green": "hara",
        "yellow": "peela",
        "black": "kaala",
        "red": "laal",
        "pink": "gulabi",
        "brown": "bhura",
    }
    hi_sizes = {"6": "chhe number", "7": "saat number", "8": "aath number", "9": "nau number", "10": "das number"}
    hi_prices = [
        (1500, "dedh hazaar tak"),
        (2000, "do hazaar se kam"),
        (2500, "dhai hazaar ke andar"),
        (3500, "saadhe teen hazaar tak"),
        (4500, "saadhe chaar hazaar ke andar"),
        (500, "paanch sau se kam"),
    ]
    cat_words = {
        "running shoes": "running shoes",
        "sneakers": "casual shoes",
        "sandals": "floaters",
        "t-shirts": "t shirt",
        "shirts": "shirt",
        "hoodies": "hoodie",
        "jackets": "jacket",
        "kurtas": "kurta",
        "dresses": "dress",
        "backpacks": "rucksack",
        "watches": "watch",
    }

    rows = list(catalogue)
    rng.shuffle(rows)
    out: list[dict[str, Any]] = []
    for row in rows:
        cat = row["category"]
        col = row["colour"]
        if cat not in cat_words or col not in hi_colours:
            continue
        size = row["size"] or None
        brand = row["brand"]
        # Pick a Hinglish budget >= row price that uniquely isolates the item.
        matching_budgets = [(mp, phr) for mp, phr in hi_prices if mp >= row["price"]]
        if not matching_budgets:
            continue
        mp, price_phrase = matching_budgets[0]
        gold = {
            "category": cat,
            "colour": col,
            "size": size,
            "brand": brand,
            "max_price": mp,
        }
        target = _unique_target(gold)
        if target != row["product_id"]:
            continue

        size_phrase = (
            hi_sizes[size]
            if size in hi_sizes
            else (f"{size} size" if size else "")
        )
        parts = ["mujhe", hi_colours[col], brand, cat_words[cat]]
        if size_phrase:
            parts.append(size_phrase)
        parts.extend([price_phrase, "chahiye please"])
        text = " ".join(parts)
        out.append(
            {
                "id": f"trap-hi-{len(out)+1:04d}",
                "text": text,
                "words": text.split(),
                "filters": gold,
                "target": target,
                "tags": ["trap_hinglish"],
            }
        )
        if len(out) >= 40:
            break
    return out


TAIL_MARKERS = (
    "for a ", "for my ", "for the ", "for office", "as a ", "need it",
    "nothing too", "if you", "please", "thanks", "thank you",
)
# Closing / occasion tails the agent is expected to treat as "request finished".
CLOSING_TAILS = [
    "for my dad",
    "please",
    "chahiye",
    "dikhao na",
    "thank you",
    "for the gym",
]
# Cues the lexicon already knows (used by corrections_after_tail).
KNOWN_END_CUES = ["actually,", "sorry, I meant", "no wait,", "nahi,", "oops, I meant", "make that"]
# Phrasings that are NOT in dev.jsonl and (mostly) not in lexicon.py.
UNSEEN_CUES = ["hold on,", "ruko,", "my bad,", "wait no,", "I meant", "galti se"]


def _tail_split_index(words: list[str]) -> int:
    """Index where the closing/occasion tail starts (len(words) if none)."""
    for i in range(len(words)):
        sub = " ".join(words[i:]).lower()
        if any(sub.startswith(m) for m in TAIL_MARKERS):
            return i
    return len(words)


def _suffix_carries_filter(suffix: list[str], gold: dict[str, Any]) -> bool:
    """True if a would-be tail still contains a filter value (don't drop it)."""
    toks = set(re.findall(r"[a-z0-9]+", " ".join(suffix).lower()))
    for v in gold.values():
        if v is None:
            continue
        vt = set(re.findall(r"[a-z0-9]+", str(v).lower()))
        if vt and vt <= toks:
            return True
    return False


def _value_phrase(slot: str, val: str) -> str:
    return f"size {val}" if slot == "size" else val


def build_corrections_after_tail_suite(
    reqs: list[dict[str, Any]],
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """``<all constraints> <closing tail> <correction cue> <new value>``.

    The request sounds finished (tail), then the shopper changes a slot. Any
    commit made at/after the tail points at the OLD product and is wrong.
    """
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    slots = ("colour", "size", "brand")
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        slot = slots[idx % 3]
        if gold.get(slot) is None:
            continue
        words = list(req["words"])
        split_at = _tail_split_index(words)
        if _suffix_carries_filter(words[split_at:], gold):
            continue
        alt = _find_valid_alternative(gold, slot, alts, rng)
        if not alt:
            continue
        new_val, target = alt
        tail = CLOSING_TAILS[len(out) % len(CLOSING_TAILS)]
        cue = KNOWN_END_CUES[(len(out) // 2) % len(KNOWN_END_CUES)]
        text = " ".join(words[:split_at]) + f" {tail}. {cue} {_value_phrase(slot, new_val)}"
        new_gold = dict(gold)
        new_gold[slot] = new_val
        out.append(
            {
                "id": f"trap-cat-{req['id']}",
                "text": text,
                "words": text.split(),
                "filters": new_gold,
                "target": target,
                "tags": ["trap_correction_after_tail"],
            }
        )
        if len(out) >= 60:
            break
    return out


def build_unseen_cues_and_vocab_suite(
    reqs: list[dict[str, Any]],
    catalogue: list[dict[str, Any]],
    alts: dict[str, dict[str, list[str]]],
    rng: random.Random,
) -> list[dict[str, Any]]:
    """Unseen correction phrasings (mid + after tail) and unseen vocabulary."""
    out: list[dict[str, Any]] = []
    plain = [r for r in reqs if not r.get("tags")]
    slots = ("colour", "size", "brand")

    # --- A. unseen correction cues, alternating mid-request / after the tail.
    n_cue = 0
    for idx, req in enumerate(plain):
        gold = copy.deepcopy(req["filters"])
        slot = slots[idx % 3]
        if gold.get(slot) is None:
            continue
        words = list(req["words"])
        alt = _find_valid_alternative(gold, slot, alts, rng)
        if not alt:
            continue
        new_val, target = alt
        cue = UNSEEN_CUES[n_cue % len(UNSEEN_CUES)]
        phrase = f"{cue} {_value_phrase(slot, new_val)}"
        if n_cue % 2 == 0:  # mid-request, right after the old value
            old = str(gold[slot]).lower()
            m = next((i for i, w in enumerate(words) if w.strip(".,?!").lower() == old.split()[-1]), None)
            if m is None:
                continue
            new_words = words[: m + 1] + phrase.split() + words[m + 1 :]
            tag = "unseen_cue_mid"
        else:  # after the closing tail
            split_at = _tail_split_index(words)
            if _suffix_carries_filter(words[split_at:], gold):
                continue
            tail = CLOSING_TAILS[n_cue % len(CLOSING_TAILS)]
            new_words = (" ".join(words[:split_at]) + f" {tail}. {phrase}").split()
            tag = "unseen_cue_tail"
        new_gold = dict(gold)
        new_gold[slot] = new_val
        out.append(
            {
                "id": f"trap-unseen-cue-{req['id']}",
                "text": " ".join(new_words),
                "words": new_words,
                "filters": new_gold,
                "target": target,
                "tags": [tag],
            }
        )
        n_cue += 1
        if n_cue >= 36:
            break

    # --- B. unseen category / colour / budget / Hinglish phrasings.
    seen_cat = {
        "running shoes": "running shoes", "sneakers": "casual shoes", "sandals": "sandals",
        "hoodies": "hoodie", "jackets": "jacket", "dresses": "dress", "backpacks": "backpack",
        "watches": "watch", "headphones": "headphones", "caps": "cap", "jeans": "jeans",
    }
    unseen_cat = {
        "running shoes": "trainers", "sneakers": "kicks", "sandals": "flipflops",
        "hoodies": "pullovers", "jackets": "blazer", "dresses": "frock", "backpacks": "knapsack",
        "watches": "timepiece", "headphones": "earbuds", "caps": "hat", "jeans": "dungarees",
    }
    unseen_col = {"red": ["crimson", "scarlet"], "white": ["ivory"]}
    budget_phrases = [
        "not exceeding {n}", "{n} se zyada nahi", "{n} tops", "ceiling of {n}",
        "capped at {n}", "no higher than {n}",
    ]
    intros = ["bhai mujhe", "yaar I need", "kindly show me", "mujhe chahiye"]
    rows = list(catalogue)
    rng.shuffle(rows)
    n_vocab = 0
    for row in rows:
        cat, col = row["category"], row["colour"]
        if cat not in unseen_cat:
            continue
        mp = next((p for p in (500, 1000, 1500, 2000, 2500, 3000, 3500, 4000, 4500, 5000, 6000, 8000) if p >= row["price"]), None)
        if mp is None:
            continue
        size = row["size"] or None
        gold = {"category": cat, "colour": col, "size": size, "brand": row["brand"], "max_price": mp}
        if _unique_target(gold) != row["product_id"]:
            continue
        variant = n_vocab % 4  # 0: cat, 1: colour, 2: budget, 3: all three
        cat_w = unseen_cat[cat] if variant in (0, 3) else seen_cat[cat]
        col_w = rng.choice(unseen_col[col]) if (variant in (1, 3) and col in unseen_col) else col
        if variant == 1 and col not in unseen_col:
            variant = 0
            cat_w = unseen_cat[cat]
        budget = (
            rng.choice(budget_phrases).format(n=mp)
            if variant in (2, 3)
            else f"under {mp}"
        )
        parts = [intros[n_vocab % len(intros)], col_w, row["brand"], cat_w]
        if size:
            parts.append(f"size {size}")
        parts += [budget, CLOSING_TAILS[n_vocab % len(CLOSING_TAILS)]]
        text = " ".join(parts)
        out.append(
            {
                "id": f"trap-unseen-vocab-{len(out)+1:04d}",
                "text": text,
                "words": text.split(),
                "filters": gold,
                "target": row["product_id"],
                "tags": ["unseen_vocab"],
            }
        )
        n_vocab += 1
        if n_vocab >= 36:
            break
    return out


def build_all_suites(
    dev_reqs: list[dict[str, Any]],
    catalogue: list[dict[str, Any]],
    rng: random.Random,
) -> dict[str, list[dict[str, Any]]]:
    """Original 5 suites first (same rng order => unchanged cases), new suites last."""
    alts = _alt_values_by_category(catalogue)
    return {
        "mid_reversal": build_mid_reversal_suite(dev_reqs, alts, rng),
        "end_reversal": build_end_reversal_suite(dev_reqs, alts, rng),
        "negation_override": build_negation_suite(dev_reqs, alts, rng),
        "late_constraint": build_late_constraint_suite(dev_reqs),
        "hinglish_stress": build_hinglish_stress_suite(catalogue, rng),
        "corrections_after_tail": build_corrections_after_tail_suite(dev_reqs, alts, rng),
        "unseen_cues_and_vocab": build_unseen_cues_and_vocab_suite(dev_reqs, catalogue, alts, rng),
    }


def make_agent_class(max_wasted_searches: int, commit_mode: str):
    class ConfiguredAgent(Agent):
        def __init__(self, tools):
            super().__init__(
                tools,
                max_wasted_searches=max_wasted_searches,
                commit_mode=commit_mode,
            )

    return ConfiguredAgent


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Run adversarial trap-stream stress tests."
    )
    ap.add_argument("--max-wasted-searches", type=int, default=2)
    ap.add_argument(
        "--commit-mode",
        choices=("conservative", "balanced"),
        default="conservative",
    )
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    catalogue = load_catalogue()
    with (DATA_DIR / "dev.jsonl").open(encoding="utf-8") as fh:
        dev_reqs = [json.loads(line) for line in fh if line.strip()]

    suites = build_all_suites(dev_reqs, catalogue, rng)

    agent_cls = make_agent_class(args.max_wasted_searches, args.commit_mode)
    print(
        f"Trap-Stream Stress Suite (mode={args.commit_mode}, max_wasted_searches={args.max_wasted_searches})"
    )
    print(
        "suite               n   acc(ours/base)  wrong  earliness  searches  max_wasted  score(ours/base)"
    )

    all_results = []
    for name, reqs in suites.items():
        if not reqs:
            print(f"{name:19} 0   (no cases generated)")
            continue
        res, _ = evaluate.run(agent_cls, reqs)
        base_res, _ = evaluate.run(evaluate.BaselineAgent, reqs)
        s = evaluate.summarise(res)
        bs = evaluate.summarise(base_res)
        max_w = max(r["wasted"] for r in res)
        all_results.extend(res)
        print(
            f"{name:19} {s['requests']:2}   {s['accuracy']:.3f} / {bs['accuracy']:.3f}  "
            f"{s['wrong_commits']:5}    {s['early_share']:6.1%}     {s['searches']:.2f}      "
            f"{max_w:5}       {s['score']:5.1f} / {bs['score']:5.1f}"
        )
        assert max_w <= args.max_wasted_searches, (
            f"Budget exceeded in {name}: observed max wasted={max_w} > {args.max_wasted_searches}"
        )

    overall = evaluate.summarise(all_results)
    print(
        f"\nOVERALL ({overall['requests']} traps): acc={overall['accuracy']:.3f}, "
        f"wrong_commits={overall['wrong_commits']}, earliness={overall['early_share']:.1%}, "
        f"searches={overall['searches']:.2f}, score={overall['score']:.1f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
