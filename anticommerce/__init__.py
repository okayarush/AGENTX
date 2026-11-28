"""Anticipatory Commerce package for AgentX (Challenge 1).

Provides streaming slot extraction with non-destructive corrections, offline
catalogue selectivity priors, a search-budgeted candidate pool compatible with
both local search and Rezolve Labs Semantic Product Search, and a risk-gated
early commit policy.
"""

from .catalog_priors import CatalogPriors
from .commit_policy import CommitPolicy
from .search_client import SearchClient
from .state_machine import SlotStateMachine

__all__ = [
    "CatalogPriors",
    "CommitPolicy",
    "SearchClient",
    "SlotStateMachine",
]
