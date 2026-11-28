"""Search client with Rezolve Labs integration, budget cap, and local pool cache.

Rule compliance:
    - Never reads ``catalogue.csv`` for products at runtime.
    - Every remote lookup goes through ``tools.search(...)`` (local backend) or
      Rezolve Labs ``POST /api/v1/product-discovery/search`` accompanied by
      ``tools.record_search(1)``.
    - Caches the candidate pool returned by a non-truncated counted search so
      subsequent narrowing filters can be evaluated locally with zero extra
      searches, strictly obeying ``max_wasted_searches``.

Safety rules for the Rezolve path:
    - One logical search is counted exactly once (see ``_call_rezolve``).
    - A page is an "exhaustive pool" (``truncated=False``) ONLY if Rezolve
      proves it: ``hasMore`` present and ``False``, every item well formed, the
      page not full, and every hit satisfying the filters we sent. Otherwise
      the page is treated as truncated, so ``CommitPolicy`` can never treat a
      fuzzy / unfiltered / partial response as a unique-product match.
    - ``query_remote`` never raises; failures degrade to a local search or an
      empty non-exhaustive result.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from typing import Any, Optional

from .lexicon import SLOT_ORDER

REZOLVE_SEARCH_URL = "https://api.rezolvelabs.com/api/v1/product-discovery/search"


class _RezolveTransportError(Exception):
    """Rezolve request failed before any response arrived (not counted)."""


def _clean_filters(filters: Optional[dict[str, Any]]) -> dict[str, Any]:
    """Strip ``None`` entries and normalize valid search filter keys."""
    if not filters:
        return {}
    cleaned: dict[str, Any] = {}
    for k, v in filters.items():
        if v is None:
            continue
        if k in SLOT_ORDER or k == "min_price":
            cleaned[k] = v
        elif k == "price_lte":
            cleaned["max_price"] = v
        elif k == "price_gte":
            cleaned["min_price"] = v
    return cleaned


def _tokens(text: str) -> set[str]:
    """Simple alphanumeric tokenizer matching DATA/search.py."""
    return set(re.findall(r"[a-z0-9]+", text.lower()))


class SearchClient:
    """Budgeted remote search client with superset candidate-pool caching."""

    def __init__(
        self,
        tools: Any,
        max_wasted_searches: int = 2,
        backend: str = "auto",
        rezolve_api_key: Optional[str] = None,
        rezolve_kb_id: Optional[str] = None,
        page_size: int = 25,
        rezolve_timeout: float = 5.0,
        rezolve_max_failures: int = 3,
    ) -> None:
        self.tools = tools
        self.max_wasted_searches = max(0, int(max_wasted_searches))
        self.max_total_searches = 1 + self.max_wasted_searches
        self.page_size = page_size
        self.rezolve_timeout = rezolve_timeout
        self.rezolve_max_failures = max(1, int(rezolve_max_failures))
        self.rezolve_failures = 0

        self.rezolve_api_key = rezolve_api_key or os.environ.get("REZOLVE_API_KEY")
        self.rezolve_kb_id = rezolve_kb_id or os.environ.get("REZOLVE_KB_ID")

        if backend == "auto":
            self.use_rezolve = bool(self.rezolve_api_key and self.rezolve_kb_id)
        else:
            self.use_rezolve = backend == "rezolve" and bool(
                self.rezolve_api_key and self.rezolve_kb_id
            )

        self.reset()

    def reset(self) -> None:
        """Reset per-request search counter and candidate cache."""
        self.searches_used: int = 0
        self.cached_filters: Optional[dict[str, Any]] = None
        self.cached_hits: list[dict[str, Any]] = []
        self.cached_truncated: bool = True
        self.last_non_empty_hits: list[dict[str, Any]] = []

    def can_search(self, reserve_for_finish: bool = False) -> bool:
        """Return True if search budget allows another remote call.

        When ``reserve_for_finish=True`` and budget > 1, holds 1 search in reserve
        so ``finish()`` can always recover cleanly if a late reversal arrives.
        """
        reserve = 1 if (reserve_for_finish and self.max_total_searches > 1) else 0
        return self.searches_used < (self.max_total_searches - reserve)

    # ------------------------------------------------------------------
    # Rezolve Labs path
    # ------------------------------------------------------------------
    @staticmethod
    def _to_int(value: Any) -> Optional[int]:
        """Best-effort price coercion (``"1,499"``, ``1499.0``, ``"1499"``)."""
        if isinstance(value, bool) or value is None:
            return None
        try:
            if isinstance(value, str):
                value = value.replace(",", "").replace("₹", "").strip()
            return int(float(value))
        except (TypeError, ValueError, OverflowError):
            return None

    @classmethod
    def _parse_rezolve_body(
        cls, body: Any, k: int
    ) -> tuple[list[dict[str, Any]], bool]:
        """Defensively parse a Rezolve response into ``(hits, truncated)``.

        ``truncated`` is True unless the response PROVES the page is exhaustive:
        ``hasMore`` must be present and exactly ``False``, every item must be
        well formed, and the page must not be full.
        """
        if not isinstance(body, dict):
            return [], True
        data = body.get("data", body)
        if not isinstance(data, dict):
            return [], True
        raw_hits = data.get("results")
        if not isinstance(raw_hits, list):
            raw_hits = data.get("hits")
        if not isinstance(raw_hits, list):
            return [], True

        well_formed = True
        hits: list[dict[str, Any]] = []
        for item in raw_hits:
            if not isinstance(item, dict):
                well_formed = False
                continue
            meta = item.get("metadata")
            if not isinstance(meta, dict):
                meta = item
            pid = item.get("id") or meta.get("product_id") or meta.get("id")
            price = cls._to_int(meta.get("price"))
            if price is None:
                price = cls._to_int(item.get("price"))
            if not pid or price is None:
                well_formed = False
                continue
            hits.append(
                {
                    "product_id": str(pid),
                    "title": str(meta.get("title") or item.get("title") or ""),
                    "brand": str(meta.get("brand") or item.get("brand") or ""),
                    "category": str(meta.get("category") or item.get("category") or ""),
                    "colour": str(meta.get("colour") or item.get("colour") or ""),
                    "size": str(meta.get("size") if meta.get("size") is not None else (item.get("size") or "")),
                    "price": price,
                    "description": str(meta.get("description") or item.get("description") or ""),
                }
            )

        # hitCount is NEVER used to assume total matches per README and spec:
        # "hitCount is the number of results returned, not the number that matched:
        # use hasMore to tell one match from several."
        has_more = data.get("hasMore") if "hasMore" in data else body.get("hasMore")
        exhaustive = has_more is False and well_formed and len(raw_hits) < k
        return hits, not exhaustive

    @staticmethod
    def _hits_honor_filters(
        hits: list[dict[str, Any]], clean_filters: dict[str, Any]
    ) -> bool:
        """True iff every returned hit satisfies the filters we asked for."""
        for item in hits:
            item_price = int(item.get("price", 0))
            for key, val in clean_filters.items():
                if key == "max_price":
                    if item_price > int(val):
                        return False
                elif key == "min_price":
                    if item_price < int(val):
                        return False
                elif str(item.get(key, "")).strip().lower() != str(val).strip().lower():
                    return False
        return True

    def _call_rezolve(
        self, query: str, clean_filters: dict[str, Any], k: int
    ) -> tuple[list[dict[str, Any]], bool]:
        """Query Rezolve Labs Semantic Product Search.

        Counting rule (one count per logical search, never two):
          * transport failure / HTTP error (no response body delivered):
            raises ``_RezolveTransportError`` WITHOUT counting; the caller falls
            back to ``tools.search``, which counts exactly once.
          * a response was received: ``tools.record_search(1)`` is called once;
            an unusable body yields ``([], True)`` with no further search.
        """
        rez_filters: dict[str, Any] = {}
        for key, val in clean_filters.items():
            if key in ("max_price", "price_lte"):
                rez_filters["price_lte"] = int(val)
            elif key in ("min_price", "price_gte"):
                rez_filters["price_gte"] = int(val)
            else:
                rez_filters[key] = str(val)

        payload = json.dumps(
            {
                "knowledgeBaseId": self.rezolve_kb_id,
                "query": query or " ",
                "filters": rez_filters,
                "limit": k,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            REZOLVE_SEARCH_URL,
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-API-KEY": self.rezolve_api_key or "",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.rezolve_timeout) as resp:
                raw = resp.read()
        except Exception as exc:  # URLError, HTTPError, timeout, socket errors
            raise _RezolveTransportError(str(exc)) from exc

        # A response arrived: the call was made, count it exactly once.
        self.tools.record_search(1)
        try:
            hits, truncated = self._parse_rezolve_body(
                json.loads(raw.decode("utf-8")), k
            )
        except Exception:
            return [], True
        if not self._hits_honor_filters(hits, clean_filters):
            # Server ignored/fuzzed a filter: not an exhaustive pool for these
            # filters, so it can never justify a "unique product" commit.
            truncated = True
        return hits, truncated

    def _local_search(
        self, query: str, clean_filters: dict[str, Any], k: int
    ) -> tuple[list[dict[str, Any]], bool]:
        """Counted local ``tools.search``; never raises."""
        try:
            hits = list(self.tools.search(query=query, filters=clean_filters, k=k))
        except Exception:
            return [], True
        return hits, len(hits) >= k

    def query_remote(
        self,
        filters: dict[str, Any],
        query: str = "",
        k: Optional[int] = None,
        update_cache: bool = True,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Run exactly one counted search (Rezolve, else local ``tools.search``).

        Never raises: failures degrade to a local search or an empty,
        non-exhaustive result.
        """
        limit = k or self.page_size
        clean = _clean_filters(filters)

        hits: list[dict[str, Any]]
        truncated: bool

        if self.use_rezolve:
            try:
                hits, truncated = self._call_rezolve(query, clean, limit)
                self.rezolve_failures = 0
            except _RezolveTransportError:
                self.rezolve_failures += 1
                if self.rezolve_failures >= self.rezolve_max_failures:
                    # Circuit breaker: stop paying the timeout on every word.
                    self.use_rezolve = False
                hits, truncated = self._local_search(query, clean, limit)
            except Exception:
                hits, truncated = [], True
        else:
            hits, truncated = self._local_search(query, clean, limit)

        self.searches_used += 1
        if hits:
            self.last_non_empty_hits = hits

        if update_cache:
            self.cached_filters = dict(clean)
            self.cached_hits = list(hits)
            self.cached_truncated = truncated

        return hits, truncated

    def cache_covers(self, current_filters: dict[str, Any]) -> bool:
        """True if cached search was non-truncated and is a superset of ``current_filters``."""
        if self.cached_filters is None or self.cached_truncated:
            return False

        clean_cur = _clean_filters(current_filters)
        for key, cached_val in self.cached_filters.items():
            if key not in clean_cur:
                # A slot that was previously filtered was cleared/dropped.
                return False
            if key == "max_price":
                # Tighter (<=) budget is still a subset of cached results.
                if clean_cur["max_price"] > cached_val:
                    return False
            else:
                if str(clean_cur[key]).lower() != str(cached_val).lower():
                    return False
        return True

    def filter_cached_candidates(
        self,
        current_filters: dict[str, Any],
        negated: dict[str, set[Any]],
        query_tokens: list[str],
    ) -> tuple[bool, list[dict[str, Any]]]:
        """Filter and rank the cached candidate pool locally without searching.

        Returns:
            ``(cache_valid, scored_matching_hits)``
        """
        if not self.cache_covers(current_filters):
            return False, []

        clean = _clean_filters(current_filters)
        scored = self.score_candidates(self.cached_hits, clean, negated, query_tokens)
        return True, scored

    @staticmethod
    def score_candidates(
        candidates: list[dict[str, Any]],
        filters: dict[str, Any],
        negated: dict[str, set[Any]],
        query_tokens: list[str],
    ) -> list[dict[str, Any]]:
        """Filter ``candidates`` strictly by active + negated slots and rank."""
        clean = _clean_filters(filters)
        q_set = set(t.lower() for t in query_tokens)
        matched: list[tuple[int, int, dict[str, Any]]] = []

        for item in candidates:
            ok = True
            for field in ("category", "colour", "size", "brand"):
                item_val = str(item.get(field, "")).lower()
                if field in clean and item_val != str(clean[field]).lower():
                    ok = False
                    break
                neg_vals = {str(v).lower() for v in negated.get(field, ())}
                if item_val in neg_vals:
                    ok = False
                    break
            if not ok:
                continue

            price = int(item.get("price", 0))
            if "max_price" in clean and price > int(clean["max_price"]):
                continue

            item_words = _tokens(
                " ".join(
                    str(item.get(k, ""))
                    for k in ("title", "brand", "category", "colour", "size", "description")
                )
            )
            overlap = len(q_set & item_words)
            matched.append((-overlap, price, item))

        matched.sort(key=lambda row: (row[0], row[1]))
        return [row[2] for row in matched]
