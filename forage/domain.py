"""Domain types and dependency injection aliases."""

from collections.abc import Callable
from dataclasses import dataclass


# ── Configuration ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Config:
    model: str  # resolved by resolve_model() before construction
    max_iterations: int = 5
    queries_per_round: int = 3
    results_per_query: int = 5
    pages_per_query: int = 2
    page_char_limit: int = 3000
    search_delay: float = 1.0
    findings_limit: int = 12000


# ── Dependency type aliases ──────────────────────────────────────────────────

LlmFn = Callable[[str, str], str]  # (prompt, system_msg) -> response
SearchFn = Callable[[str, int], list[dict]]  # (query, max_results) -> results
FetchFn = Callable[[str], str | None]  # (url) -> page_text | None
