"""Read-only telemetry, scenario loader, and session orchestrator for demo_ui.

Strict compliance:
    - Does NOT modify ``agent.py``, ``anticommerce/``, or ``DATA/``.
    - Forces ``backend="local"`` on every ``Agent`` instance so every search runs
      100% locally through ``tools.search()`` (``DATA/search.py``) with zero
      external Rezolve API calls.
    - Reads ``DATA/catalogue.csv`` strictly inside ``demo_ui`` to generate
      visual radar coordinates for the 1,074-node Constellation Canvas and to
      display final SKU metadata; ``Agent`` never sees this data.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "DATA"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(DATA_DIR) not in sys.path:
    sys.path.insert(0, str(DATA_DIR))

import evaluate  # noqa: E402
import search as local_search  # noqa: E402
import trap_test  # noqa: E402
from agent import Agent  # noqa: E402
from anticommerce.lexicon import SLOT_ORDER  # noqa: E402

REVERSAL_LEXICAL_WORDS = {
    "oops",
    "sorry",
    "actually",
    "wait",
    "nahi",
    "nahin",
    "matlab",
    "instead",
    "rather",
    "no",
}
REVERSAL_LEXICAL_PAIRS = {
    ("no", "wait"),
    ("hold", "on"),
    ("my", "bad"),
    ("make", "that"),
    ("make", "it"),
    ("change", "that"),
    ("change", "it"),
    ("i", "mean"),
    ("i", "meant"),
    ("or", "rather"),
}


def _stable_unit(seed_text: str) -> float:
    """Return a deterministic float in [0.0, 1.0) from a string."""
    digest = hashlib.md5(seed_text.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") / 2**32


def load_catalogue_topology() -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Load the 1,074 catalog rows for the visual Constellation Map only."""
    cat_path = DATA_DIR / "catalogue.csv"
    with cat_path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    for row in rows:
        row["price"] = int(row["price"])

    categories = sorted({r["category"] for r in rows})
    cat_to_idx = {cat: idx for idx, cat in enumerate(categories)}
    num_sectors = max(1, len(categories))
    sector_span = (2.0 * math.pi) / num_sectors

    min_price = min(r["price"] for r in rows)
    max_price = max(r["price"] for r in rows)
    price_span = max(1, max_price - min_price)

    sectors: list[dict[str, Any]] = []
    counts_by_cat = {cat: 0 for cat in categories}
    for r in rows:
        counts_by_cat[r["category"]] += 1

    for idx, cat in enumerate(categories):
        start_a = -math.pi / 2.0 + idx * sector_span
        end_a = start_a + sector_span
        sectors.append(
            {
                "category": cat,
                "index": idx,
                "start_angle": round(start_a, 5),
                "end_angle": round(end_a, 5),
                "mid_angle": round(start_a + sector_span * 0.5, 5),
                "count": counts_by_cat[cat],
            }
        )

    items: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}

    for row in rows:
        pid = row["product_id"]
        s_idx = cat_to_idx[row["category"]]
        start_a = -math.pi / 2.0 + s_idx * sector_span

        # Distribute deterministically within the category wedge using brand,
        # colour, and product_id hash for angle and price for radial distance.
        u_ang = _stable_unit(f"{pid}:{row['brand']}:{row['colour']}")
        u_rad = _stable_unit(f"{pid}:{row['size']}:rad")
        angle = start_a + sector_span * (0.14 + 0.72 * u_ang)

        norm_price = (row["price"] - min_price) / price_span
        radius = 0.23 + 0.62 * (0.78 * norm_price + 0.22 * u_rad)

        x = round(radius * math.cos(angle), 5)
        y = round(radius * math.sin(angle), 5)

        item = {
            "id": pid,
            "product_id": pid,
            "title": row["title"],
            "brand": row["brand"],
            "category": row["category"],
            "colour": row["colour"],
            "size": row["size"],
            "price": row["price"],
            "description": row["description"],
            "x": x,
            "y": y,
            "sector_idx": s_idx,
        }
        items.append(item)
        by_id[pid] = item

    topology = {
        "count": len(items),
        "sectors": sectors,
        "items": items,
    }
    return topology, by_id


def compute_scoreboard_summary() -> dict[str, Any]:
    """Compute live dev.jsonl summary metrics for Our Agent vs BaselineAgent."""
    dev_path = DATA_DIR / "dev.jsonl"
    with dev_path.open(encoding="utf-8") as fh:
        dev_reqs = [json.loads(line) for line in fh if line.strip()]

    log_path = ROOT / "outputs" / "dev_results.jsonl"
    if log_path.exists():
        with log_path.open(encoding="utf-8") as fh:
            ours_results = [json.loads(line) for line in fh if line.strip()]
    else:
        ours_results, _ = evaluate.run(
            lambda t: Agent(t, max_wasted_searches=2, commit_mode="conservative", backend="local"),
            dev_reqs,
        )

    base_results, _ = evaluate.run(evaluate.BaselineAgent, dev_reqs)
    ours = evaluate.summarise(ours_results)
    base = evaluate.summarise(base_results)
    return {"ours": ours, "baseline": base}


def load_scenarios() -> dict[str, Any]:
    """Load 4 curated hero presets plus browsable dev.jsonl & trap_test.py suites."""
    dev_path = DATA_DIR / "dev.jsonl"
    with dev_path.open(encoding="utf-8") as fh:
        dev_reqs = [json.loads(line) for line in fh if line.strip()]

    by_id = {r["id"]: r for r in dev_reqs}
    hero_specs = [
        ("plain", "Plain", "dev-0001", "Clean stream commits 2 words early in 1 search."),
        (
            "mid_reversal",
            "Mid-Sentence Reversal",
            "dev-0134",
            "Reversal cue 'actually' trips fuse and overrides black -> navy with 0 wrong commits.",
        ),
        (
            "late_price",
            "Late Price Trap",
            "dev-0171",
            "Holds Commit Gate across late 'for under twenty three hundred' before committing early.",
        ),
        (
            "hinglish",
            "Hinglish Code-Mixed",
            "dev-0199",
            "Resolves 'matlab' brand override, Hindi colour 'bhura', and 'paanch hazaar tak'.",
        ),
    ]

    heroes: list[dict[str, Any]] = []
    for key, label, req_id, subtitle in hero_specs:
        req = by_id[req_id]
        heroes.append(
            {
                "key": key,
                "label": label,
                "subtitle": subtitle,
                "source": "dev.jsonl",
                "id": req["id"],
                "tags": req.get("tags", []),
                "text": req["text"],
                "words": req["words"],
                "filters": req["filters"],
                "target": req["target"],
                "earliest": req.get("earliest"),
            }
        )

    groups: list[dict[str, Any]] = []
    dev_groups = [
        ("dev_plain", "dev.jsonl · Plain", lambda r: not r.get("tags")),
        ("dev_correction", "dev.jsonl · Correction", lambda r: "correction" in r.get("tags", [])),
        ("dev_late_constraint", "dev.jsonl · Late Constraint", lambda r: "late_constraint" in r.get("tags", [])),
        ("dev_code_mixed", "dev.jsonl · Hinglish Code-Mixed", lambda r: "code_mixed" in r.get("tags", [])),
    ]
    for gkey, glabel, pred in dev_groups:
        items = [
            {
                "id": r["id"],
                "label": f"{r['id']} — {r['text'][:64]}",
                "source": "dev.jsonl",
                "tags": r.get("tags", []),
                "text": r["text"],
                "words": r["words"],
                "filters": r["filters"],
                "target": r["target"],
                "earliest": r.get("earliest"),
            }
            for r in dev_reqs
            if pred(r)
        ][:20]
        groups.append({"key": gkey, "label": glabel, "scenarios": items})

    catalogue = local_search.load_catalogue()
    suites = trap_test.build_all_suites(dev_reqs, catalogue, random.Random(42))
    suite_labels = {
        "mid_reversal": "trap_test.py · Mid Reversal",
        "end_reversal": "trap_test.py · End Reversal",
        "negation_override": "trap_test.py · Negation Override",
        "late_constraint": "trap_test.py · Late Constraint",
        "hinglish_stress": "trap_test.py · Hinglish Stress",
        "corrections_after_tail": "trap_test.py · Post-Tail Reversal",
        "unseen_cues_and_vocab": "trap_test.py · Unseen Cues & Vocab",
    }
    for s_key, s_label in suite_labels.items():
        s_reqs = suites.get(s_key, [])[:20]
        groups.append(
            {
                "key": f"trap_{s_key}",
                "label": s_label,
                "scenarios": [
                    {
                        "id": r["id"],
                        "label": f"{r['id']} — {r['text'][:64]}",
                        "source": "trap_test.py",
                        "tags": r.get("tags", []),
                        "text": r["text"],
                        "words": r["words"],
                        "filters": r["filters"],
                        "target": r["target"],
                        "earliest": None,
                    }
                    for r in s_reqs
                ],
            }
        )

    return {"heroes": heroes, "groups": groups}


class DemoSession:
    """Runs a single streaming request through our unmodified Agent (local only)."""

    def __init__(
        self,
        session_id: str,
        request_id: str,
        max_wasted_searches: int = 2,
        target_id: Optional[str] = None,
        catalogue_by_id: Optional[dict[str, dict[str, Any]]] = None,
    ) -> None:
        self.session_id = session_id
        self.request_id = request_id
        self.max_wasted_searches = max(0, min(5, int(max_wasted_searches)))
        self.target_id = target_id
        self.catalogue_by_id = catalogue_by_id or {}

        self.tools = evaluate.Tools()
        # Force backend="local" so demo execution is 100% local via tools.search().
        self.agent = Agent(
            self.tools,
            max_wasted_searches=self.max_wasted_searches,
            commit_mode="conservative",
            backend="local",
        )
        self.agent.start(request_id)

        self.step_index: int = 0
        self.words_seen: list[str] = []
        self.prev_slots: dict[str, Any] = {k: None for k in SLOT_ORDER}
        self.slot_overrides: list[dict[str, Any]] = []
        self.commits: list[tuple[int, str]] = []
        self.trace_log: list[dict[str, Any]] = []

    def _detect_lexical_reversal_cue(self, word: str) -> bool:
        """Detect explicit reversal phrasing for transparent Reversal Fuse readout."""
        tok = word.strip(".,?!:;()[]\"'").lower()
        if tok in REVERSAL_LEXICAL_WORDS:
            return True
        if len(self.words_seen) >= 2:
            prev_tok = self.words_seen[-2].strip(".,?!:;()[]\"'").lower()
            if (prev_tok, tok) in REVERSAL_LEXICAL_PAIRS:
                return True
        return False

    def step(self, word: str, injected: bool = False) -> dict[str, Any]:
        """Feed one word into ``agent.observe(word)`` and return rich telemetry."""
        prev_searches = self.tools.searches
        prev_slots = dict(self.agent.state.slots)
        prev_commit = self.agent.committed_id

        t0 = time.perf_counter()
        out = self.agent.observe(word)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        self.step_index += 1
        self.words_seen.append(word)

        new_slots = dict(self.agent.state.slots)
        changed_slots: list[str] = []
        overridden_slots: list[dict[str, Any]] = []
        for k in SLOT_ORDER:
            if new_slots[k] != prev_slots[k]:
                changed_slots.append(k)
                if prev_slots[k] is not None:
                    ov = {
                        "slot": k,
                        "old_val": prev_slots[k],
                        "new_val": new_slots[k],
                        "step": self.step_index,
                        "word": word,
                    }
                    overridden_slots.append(ov)
                    self.slot_overrides.append(ov)
        self.prev_slots = new_slots

        state = self.agent.state
        client = self.agent.client
        searches_used = self.tools.searches
        searched_this_step = searches_used > prev_searches
        cache_hit_this_step = (not searched_this_step) and client.cache_covers(new_slots)
        wasted_searches = max(0, searches_used - 1)

        candidates = list(self.agent.current_candidates)
        candidate_ids = [c["product_id"] for c in candidates]
        truncated = bool(self.agent.current_truncated)
        confidence = float(out.get("confidence", 0.0) if isinstance(out, dict) else 0.0)

        committed_now = None
        if isinstance(out, dict) and out.get("commit") and out["commit"] != prev_commit:
            committed_now = out["commit"]
            self.commits.append((self.step_index, committed_now))

        lexical_cue = self._detect_lexical_reversal_cue(word)
        fuse = {
            "in_correction": bool(state.in_correction),
            "pending_negation": bool(state.pending_negation),
            "in_unfinished_modifier": bool(state.in_unfinished_modifier),
            "price_pending": bool(state.price_pending),
            "in_closing_tail": bool(state.in_closing_tail),
            "ended_with_sentence_punct": bool(state.ended_with_sentence_punct),
            "slot_hint": state.slot_hint,
            "lexical_reversal_cue": lexical_cue,
            "fuse_lit": bool(
                state.in_correction
                or state.pending_negation
                or state.in_unfinished_modifier
                or state.price_pending
                or lexical_cue
            ),
        }

        if committed_now:
            gate_status = "COMMITTED EARLY"
            gate_reason = (
                f"FIRE: Unique non-truncated match ({committed_now}) + closing tail "
                "confirmed — committing early."
            )
        elif self.agent.committed_id is not None:
            if state.in_correction or state.pending_negation or overridden_slots:
                gate_status = "REVISED / HOLDING"
                gate_reason = (
                    "REVERSAL AFTER COMMIT: Revising slot state cleanly before finish()."
                )
            else:
                gate_status = "COMMITTED EARLY"
                gate_reason = (
                    f"LOCKED ({self.agent.committed_id}): Early commit emitted — "
                    "monitoring trailing words."
                )
        elif state.in_correction or state.pending_negation or lexical_cue:
            gate_status = "FUSE TRIPPED"
            gate_reason = (
                "HOLD: Reversal/negation cue active — Commit Gate locked until "
                "override resolves."
            )
        elif state.price_pending:
            gate_status = "HOLDING"
            gate_reason = (
                "HOLD: Budget/price phrase open — waiting for number completion."
            )
        elif state.in_unfinished_modifier:
            gate_status = "HOLDING"
            detail = state.slot_hint or "multi-word modifier"
            gate_reason = (
                f"HOLD: Unfinished modifier ({detail}) — waiting for next token."
            )
        elif not truncated and len(candidates) == 1:
            gate_status = "ARMED"
            gate_reason = (
                f"ARMED ({candidate_ids[0]}): 1 unique candidate — holding Gate until "
                "closing tail confirms no late reversal."
            )
        elif len(candidates) > 1:
            gate_status = "HOLDING"
            gate_reason = (
                f"HOLD: {len(candidates)} candidates match current search pool — "
                "waiting for disambiguating slot."
            )
        else:
            gate_status = "HOLDING"
            gate_reason = (
                "HOLD: Gathering selective core slots before spending a remote search."
            )

        # Group override history per slot for fast channel badge rendering.
        overrides_by_slot: dict[str, list[dict[str, Any]]] = {k: [] for k in SLOT_ORDER}
        for ov in self.slot_overrides:
            overrides_by_slot[ov["slot"]].append(ov)

        negated_out = {k: sorted(str(v) for v in state.negated[k]) for k in SLOT_ORDER}

        # Determine token visual role for the Kinetic Hammer & Ribbon.
        if committed_now:
            word_role = "commit"
        elif injected:
            word_role = "injected"
        elif fuse["in_correction"] or fuse["pending_negation"] or lexical_cue or overridden_slots:
            word_role = "reversal"
        elif fuse["price_pending"] or fuse["in_unfinished_modifier"]:
            word_role = "modifier"
        elif changed_slots:
            word_role = "slot"
        elif state.in_closing_tail:
            word_role = "closing"
        else:
            word_role = "neutral"

        payload = {
            "session_id": self.session_id,
            "step": self.step_index,
            "word": word,
            "injected": injected,
            "word_role": word_role,
            "latency_ms": latency_ms,
            "slots": new_slots,
            "negated": negated_out,
            "changed_slots": changed_slots,
            "overridden_slots": overridden_slots,
            "overrides_by_slot": overrides_by_slot,
            "fuse": fuse,
            "gate_status": gate_status,
            "gate_reason": gate_reason,
            "confidence": confidence,
            "commit": committed_now,
            "committed_id": self.agent.committed_id,
            "searches_used": searches_used,
            "wasted_searches": wasted_searches,
            "max_wasted_searches": self.max_wasted_searches,
            "max_total_searches": 1 + self.max_wasted_searches,
            "searched_this_step": searched_this_step,
            "cache_hit_this_step": cache_hit_this_step,
            "candidate_ids": candidate_ids,
            "candidate_count": len(candidate_ids),
            "truncated": truncated,
        }
        self.trace_log.append(payload)
        return payload

    def finish(
        self,
        full_words: Optional[list[str]] = None,
        target_id: Optional[str] = None,
        mutated: bool = False,
    ) -> dict[str, Any]:
        """Finalize request via ``agent.finish()`` and run side-by-side Baseline."""
        prev_searches = self.tools.searches
        t0 = time.perf_counter()
        final_id = self.agent.finish() or self.agent.committed_id
        finish_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        words = list(full_words) if full_words else list(self.words_seen)
        n_words = max(1, len(words))

        # Run unmodified BaselineAgent side-by-side on the exact same words.
        base_tools = evaluate.Tools()
        base_agent = evaluate.BaselineAgent(base_tools)
        base_agent.start(self.request_id)
        for w in words:
            base_agent.observe(w)
        baseline_final = base_agent.finish()

        effective_target = None if mutated else (target_id or self.target_id)
        final_slots = dict(self.agent.state.slots)

        if effective_target:
            ours_score = evaluate.score_one(
                {"id": self.request_id, "words": words, "target": effective_target},
                self.commits,
                final_id,
                self.tools.searches,
                final_slots,
            )
            base_score = evaluate.score_one(
                {"id": self.request_id, "words": words, "target": effective_target},
                [],
                baseline_final,
                base_tools.searches,
                None,
            )
            correct = bool(ours_score["correct"])
            wrong_commits = int(ours_score["wrong_commits"])
            early_words = int(ours_score["early_words"])
            early_share = float(ours_score["early_share"])
            request_score = round(100.0 * float(ours_score["score"]), 1)
            base_correct = bool(base_score["correct"])
            base_score_val = round(100.0 * float(base_score["score"]), 1)
        else:
            # Custom or mid-stream mutated request: check post-hoc via local search.
            clean_final = {k: v for k, v in final_slots.items() if v is not None}
            matching = local_search.search("", clean_final, k=5) if clean_final else []
            matching_ids = {m["product_id"] for m in matching}
            correct = bool(final_id and final_id in matching_ids)
            wrong_commits = sum(
                1 for _, cid in self.commits if matching_ids and cid not in matching_ids
            )
            first_commit = self.commits[0][0] if self.commits else None
            early_words = (
                max(0, n_words - first_commit)
                if (correct and not wrong_commits and first_commit is not None)
                else 0
            )
            early_share = early_words / n_words
            request_score = round(
                100.0
                * (
                    (0.4 + 0.6 * early_share if correct else 0.0)
                    - 1.0 * wrong_commits
                    - 0.02 * min(max(0, self.tools.searches - 1), 10)
                ),
                1,
            )
            base_correct = bool(baseline_final and baseline_final in matching_ids)
            base_score_val = round(
                100.0 * ((0.4 if base_correct else 0.0) - 0.02 * min(max(0, base_tools.searches - 1), 10)),
                1,
            )

        summary = {
            "session_id": self.session_id,
            "final_id": final_id,
            "product": self.catalogue_by_id.get(final_id) if final_id else None,
            "target_id": effective_target,
            "target_product": self.catalogue_by_id.get(effective_target) if effective_target else None,
            "mutated": mutated,
            "correct": correct,
            "wrong_commits": wrong_commits,
            "early_words": early_words,
            "early_share": round(early_share, 4),
            "words_total": len(words),
            "searches_used": self.tools.searches,
            "wasted_searches": max(0, self.tools.searches - 1),
            "finish_searched": self.tools.searches > prev_searches,
            "finish_ms": finish_ms,
            "score": request_score,
            "final_slots": final_slots,
            "commits": self.commits,
            "baseline": {
                "final_id": baseline_final,
                "product": self.catalogue_by_id.get(baseline_final) if baseline_final else None,
                "correct": base_correct,
                "searches": base_tools.searches,
                "score": base_score_val,
            },
        }
        self.trace_log.append({"event": "finish", **summary})
        return summary


class SessionStore:
    """Thread-safe in-memory store for active demo sessions."""

    def __init__(self, catalogue_by_id: dict[str, dict[str, Any]]) -> None:
        self.catalogue_by_id = catalogue_by_id
        self.sessions: dict[str, DemoSession] = {}

    def create(
        self,
        request_id: str,
        max_wasted_searches: int = 2,
        target_id: Optional[str] = None,
    ) -> DemoSession:
        # Keep memory bounded for long-running demos.
        if len(self.sessions) > 64:
            oldest = next(iter(self.sessions))
            self.sessions.pop(oldest, None)
        sid = uuid.uuid4().hex[:12]
        sess = DemoSession(
            session_id=sid,
            request_id=request_id,
            max_wasted_searches=max_wasted_searches,
            target_id=target_id,
            catalogue_by_id=self.catalogue_by_id,
        )
        self.sessions[sid] = sess
        return sess

    def get(self, session_id: str) -> Optional[DemoSession]:
        return self.sessions.get(session_id)
