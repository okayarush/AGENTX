"""Offline catalogue schema, vocabularies, and aggregate selectivity priors.

Competition-rule compliance:
    Per DATA/README.md, ``catalogue.csv`` may be read offline to build
    vocabularies and priors, while runtime product lookups MUST happen only
    through counted searches (``tools.search`` or ``tools.record_search``).
    Accordingly, ``CatalogPriors`` reads ``catalogue.csv`` transiently in
    ``__init__``, extracts ONLY field vocabularies, valid sizes per category,
    and aggregate group counts, and discards every row without storing any
    ``product_id``, title, price table, or product lookup index.
"""

from __future__ import annotations

import collections
import csv
from pathlib import Path
from typing import Any, Optional


def find_catalogue_path(explicit_path: Optional[str | Path] = None) -> Path:
    """Locate ``catalogue.csv`` in the project workspace."""
    if explicit_path is not None:
        path = Path(explicit_path)
        if path.exists():
            return path
        raise FileNotFoundError(f"Catalogue file not found: {path}")

    root = Path(__file__).resolve().parent.parent
    candidates = [
        root / "DATA" / "catalogue.csv",
        root / "catalogue.csv",
        Path(__file__).resolve().parent / "catalogue.csv",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "Could not locate catalogue.csv in DATA/catalogue.csv or workspace root."
    )


class CatalogPriors:
    """Vocabularies, category->size constraints, and group-selectivity priors."""

    def __init__(self, catalogue_path: Optional[str | Path] = None) -> None:
        """Read ``catalogue.csv`` once to extract schema and aggregate priors."""
        path = find_catalogue_path(catalogue_path)
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))

        # Field vocabularies (canonical strings as stored in the catalogue).
        self.categories: set[str] = set()
        self.colours: set[str] = set()
        self.brands: dict[str, str] = {}
        self.sizes: dict[str, str] = {}
        self.valid_sizes_by_category: dict[str, set[str]] = collections.defaultdict(set)

        for row in rows:
            cat = row["category"].strip().lower()
            col = row["colour"].strip().lower()
            brand = row["brand"].strip()
            size = row["size"].strip()

            if cat:
                self.categories.add(cat)
            if col:
                self.colours.add(col)
            if brand:
                self.brands[brand.lower()] = brand
            if size:
                self.sizes[size.lower()] = size
                if cat:
                    self.valid_sizes_by_category[cat].add(size)

        self.sized_categories: set[str] = {
            cat for cat in self.categories if self.valid_sizes_by_category.get(cat)
        }
        self.unsized_categories: set[str] = self.categories - self.sized_categories

        # Aggregate selectivity priors keyed by
        # (is_sized_category, has_category, has_colour, has_size, has_brand).
        # No product IDs or per-item rows are retained.
        self.selectivity_priors: dict[
            tuple[bool, bool, bool, bool, bool], dict[str, float]
        ] = {}
        self._build_selectivity_priors(rows)

        # Explicitly drop transient catalogue rows so nothing per-item remains.
        del rows

    def _build_selectivity_priors(self, rows: list[dict[str, str]]) -> None:
        """Compute expected hit counts for filter subsets (aggregate stats only)."""
        for sized_flag in (True, False):
            subset_rows = [
                r
                for r in rows
                if (r["category"].strip().lower() in self.sized_categories) == sized_flag
            ]
            if not subset_rows:
                continue

            for has_cat in (False, True):
                for has_col in (False, True):
                    for has_size in (False, True):
                        if not sized_flag and has_size:
                            continue
                        for has_brand in (False, True):
                            cols: list[str] = []
                            if has_cat:
                                cols.append("category")
                            if has_col:
                                cols.append("colour")
                            if has_size:
                                cols.append("size")
                            if has_brand:
                                cols.append("brand")
                            if not cols:
                                continue

                            groups = collections.Counter(
                                tuple(r[c].strip().lower() for c in cols)
                                for r in subset_rows
                            )
                            num_groups = len(groups)
                            max_hits = max(groups.values())
                            avg_hits = len(subset_rows) / num_groups
                            uniq_frac = (
                                sum(1 for v in groups.values() if v == 1) / num_groups
                            )
                            self.selectivity_priors[
                                (sized_flag, has_cat, has_col, has_size, has_brand)
                            ] = {
                                "avg_hits": avg_hits,
                                "max_hits": float(max_hits),
                                "unique_group_frac": uniq_frac,
                            }

    def requires_size(self, category: Optional[str]) -> bool:
        """Return True when ``category`` carries distinct sizes in the catalogue."""
        if not category:
            return False
        return category.lower() in self.sized_categories

    def is_size_valid_for_category(
        self, size: Optional[str], category: Optional[str]
    ) -> bool:
        """Check whether ``size`` can belong to ``category`` (True if category unknown)."""
        if size is None:
            return True
        if not category:
            return size.lower() in self.sizes
        cat_l = category.lower()
        if cat_l in self.unsized_categories:
            return False
        valid = self.valid_sizes_by_category.get(cat_l, set())
        return size in valid or size.lower() in {s.lower() for s in valid}

    def expected_max_hits(self, slots: dict[str, Any]) -> float:
        """Return worst-case catalogue group size for the currently filled slots."""
        cat = slots.get("category")
        if not cat:
            return 1000.0
        sized_flag = self.requires_size(cat)
        key = (
            sized_flag,
            True,
            slots.get("colour") is not None,
            bool(sized_flag and slots.get("size") is not None),
            slots.get("brand") is not None,
        )
        prior = self.selectivity_priors.get(key)
        if prior is None:
            return 1000.0
        return prior["max_hits"]

    def is_selective_enough(
        self,
        slots: dict[str, Any],
        in_closing_tail: bool = False,
        page_size: int = 25,
    ) -> bool:
        """Decide if current slots are narrow enough to run a counted remote search.

        Waiting until ``max_hits < page_size`` ensures a single search page captures
        all matching candidates without truncation, allowing subsequent constraints
        to filter the cached pool locally at zero extra search cost.
        """
        cat = slots.get("category")
        if not cat:
            return False

        has_col = slots.get("colour") is not None
        has_size = slots.get("size") is not None
        has_brand = slots.get("brand") is not None
        has_price = slots.get("max_price") is not None

        if self.requires_size(cat):
            # For sized categories, (cat + col + size) has max <= 12 hits (< 25).
            # (cat + brand + size) or (cat + col + brand) are also very tight.
            if has_size and (has_col or has_brand):
                return True
            if has_col and has_brand and (has_price or in_closing_tail):
                return True
            # If the request is already ending without all slots, allow search.
            if in_closing_tail and (has_col or has_size or has_brand):
                return True
            return False

        # Unsized categories (backpacks, caps, headphones, wallets, watches):
        # Wait for category + colour + (brand or max_price), or closing tail.
        if has_col and (has_brand or has_price or in_closing_tail):
            return True
        if has_brand and (has_price or in_closing_tail):
            return True
        return False
