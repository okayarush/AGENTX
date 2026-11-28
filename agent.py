"""Main Agent entrypoint for Challenge 1 (Anticipatory Commerce).

Compatible directly with ``DATA/evaluate.py``:
    python DATA/evaluate.py --agent agent.py --log outputs/dev_results.jsonl
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from anticommerce.catalog_priors import CatalogPriors
from anticommerce.commit_policy import CommitPolicy
from anticommerce.search_client import SearchClient
from anticommerce.state_machine import SlotStateMachine


class Agent:
    """Word-by-word anticipatory shopping agent with budgeted search & gated commits."""

    def __init__(
        self,
        tools: Any,
        max_wasted_searches: Optional[int] = None,
        commit_mode: Optional[str] = None,
        backend: Optional[str] = None,
        catalogue_path: Optional[str | Path] = None,
    ) -> None:
        self.tools = tools

        if max_wasted_searches is None:
            max_wasted_searches = int(
                os.environ.get("AGENT_MAX_WASTED_SEARCHES", "2")
            )
        if commit_mode is None:
            commit_mode = os.environ.get("AGENT_COMMIT_MODE", "conservative")
        if backend is None:
            backend = os.environ.get("AGENT_SEARCH_BACKEND", "auto")

        self.priors = CatalogPriors(catalogue_path=catalogue_path)
        self.state = SlotStateMachine(self.priors)
        self.client = SearchClient(
            tools=tools,
            max_wasted_searches=max_wasted_searches,
            backend=backend,
        )
        self.policy = CommitPolicy(mode=commit_mode)

        self.committed_id: Optional[str] = None
        self.current_candidates: list[dict[str, Any]] = []
        self.current_truncated: bool = True

    def start(self, request_id: str) -> None:
        """Reset all per-request state when a new shopping request begins."""
        self.request_id = request_id
        self.state.reset()
        self.client.reset()
        self.committed_id = None
        self.current_candidates = []
        self.current_truncated = True

    def observe(self, word: str) -> dict[str, Any]:
        """Process one incoming word, optionally search, and commit if safe."""
        self.state.update(word)

        # 1. Check local candidate pool first (zero remote search cost).
        cache_hit, candidates = self.client.filter_cached_candidates(
            self.state.slots,
            self.state.negated,
            self.state.query_tokens,
        )
        truncated = self.client.cached_truncated if cache_hit else True

        # 2. Only spend a counted search when the policy approves and budget permits.
        if not cache_hit and self.policy.should_search(
            self.state, self.client, self.priors
        ):
            raw_hits, truncated = self.client.query_remote(
                filters=self.state.slots,
                query=" ".join(self.state.query_tokens),
            )
            candidates = self.client.score_candidates(
                raw_hits,
                self.state.slots,
                self.state.negated,
                self.state.query_tokens,
            )

        self.current_candidates = candidates
        self.current_truncated = truncated

        confidence = self.policy.compute_confidence(
            self.state, candidates, truncated, self.priors
        )
        result: dict[str, Any] = {
            "filters": self.state.reported_filters(),
            "confidence": confidence,
        }

        # 3. Risk-gated early commit check.
        if self.policy.should_commit(
            self.state, candidates, truncated, self.priors
        ):
            top_id = candidates[0]["product_id"]
            if top_id != self.committed_id:
                self.committed_id = top_id
                result["commit"] = top_id

        return result

    def finish(self) -> Optional[str]:
        """Finalize the full request and return the best matching ``product_id``."""
        self.state.finalize()
        final_filters = self.state.slots
        query_str = " ".join(self.state.query_tokens)

        # 1. Reuse cached pool locally if it already covers the final filters.
        cache_hit, candidates = self.client.filter_cached_candidates(
            final_filters, self.state.negated, self.state.query_tokens
        )
        if cache_hit and candidates:
            return candidates[0]["product_id"]

        # 2. Otherwise spend remaining search budget on exact final filters.
        if self.client.can_search(reserve_for_finish=False):
            raw_hits, _ = self.client.query_remote(
                filters=final_filters, query=query_str
            )
            scored = self.client.score_candidates(
                raw_hits, final_filters, self.state.negated, self.state.query_tokens
            )
            if scored:
                return scored[0]["product_id"]

        # 3. Graceful filter backoff if exact filters yielded 0 hits and budget allows.
        relaxed = dict(final_filters)
        for drop_key in ("max_price", "brand", "size", "colour", "category"):
            if relaxed.get(drop_key) is None:
                continue
            relaxed[drop_key] = None
            if self.client.filter_cached_candidates(
                relaxed, self.state.negated, self.state.query_tokens
            )[1]:
                hits = self.client.filter_cached_candidates(
                    relaxed, self.state.negated, self.state.query_tokens
                )[1]
                return hits[0]["product_id"]
            if self.client.can_search(reserve_for_finish=False):
                raw_hits, _ = self.client.query_remote(
                    filters=relaxed, query=query_str, update_cache=False
                )
                scored = self.client.score_candidates(
                    raw_hits, relaxed, self.state.negated, self.state.query_tokens
                )
                if scored:
                    return scored[0]["product_id"]

        # 4. Last-resort fallback: best match from any prior search or last commit.
        if self.client.last_non_empty_hits:
            scored = self.client.score_candidates(
                self.client.last_non_empty_hits,
                {},
                self.state.negated,
                self.state.query_tokens,
            )
            if scored:
                return scored[0]["product_id"]

        return self.committed_id
