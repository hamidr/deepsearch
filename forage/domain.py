"""Domain types and dependency injection aliases."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar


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


# ── Result type ──────────────────────────────────────────────────────────────

T = TypeVar("T")


@dataclass(frozen=True)
class Ok(Generic[T]):
    value: T


@dataclass(frozen=True)
class Err:
    error: str
    context: str = ""


Result = Ok[T] | Err


# ── Value Objects ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Finding:
    source_url: str
    title: str
    content: str
    kind: str  # "snippet" | "page_content"

    def render(self) -> str:
        if self.kind == "page_content":
            return f"[Content from {self.source_url}]\n{self.content}"
        return f"[{self.title}]({self.source_url})\n{self.content}"


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str

    @classmethod
    def from_ddg(cls, raw: dict) -> SearchResult:
        return cls(
            title=raw.get("title", ""),
            url=raw.get("href", ""),
            snippet=raw.get("body", ""),
        )


@dataclass(frozen=True)
class ContinueSearching:
    gaps: str
    suggested_queries: list[str]


@dataclass(frozen=True)
class ReadyToSynthesize:
    confidence: str


SearchDecision = ContinueSearching | ReadyToSynthesize


@dataclass(frozen=True)
class LogEvent:
    icon: str
    message: str
    color: str = ""
    kind: str = "log"  # "log" | "banner"


# ── Step result types ────────────────────────────────────────────────────────


@dataclass(frozen=True)
class PlanResult:
    queries: list[str]
    logs: list[LogEvent]


@dataclass(frozen=True)
class SearchRoundResult:
    findings: list[Finding]
    newly_visited: set[str]
    logs: list[LogEvent]


@dataclass(frozen=True)
class EvalResult:
    decision: SearchDecision
    logs: list[LogEvent]


# ── Immutable research state ────────────────────────────────────────────────


@dataclass(frozen=True)
class ResearchState:
    question: str
    findings: tuple[Finding, ...] = ()
    visited_urls: frozenset[str] = frozenset()
    iteration: int = 0

    def add_findings(self, new_findings: list[Finding], new_urls: set[str]) -> ResearchState:
        return ResearchState(
            question=self.question,
            findings=self.findings + tuple(new_findings),
            visited_urls=self.visited_urls | frozenset(new_urls),
            iteration=self.iteration,
        )

    def next_iteration(self) -> ResearchState:
        return ResearchState(
            question=self.question,
            findings=self.findings,
            visited_urls=self.visited_urls,
            iteration=self.iteration + 1,
        )

    def render_findings(self, limit: int) -> str:
        rendered = [f.render() for f in self.findings]
        joined = "\n\n---\n\n".join(rendered)
        if len(joined) <= limit:
            return joined
        return joined[:limit] + "\n\n[... truncated ...]"


# ── Dependency type aliases ──────────────────────────────────────────────────

LlmFn = Callable[[str, str], str]  # (prompt, system_msg) -> response
SearchFn = Callable[[str, int], list[dict]]  # (query, max_results) -> results
FetchFn = Callable[[str], str | None]  # (url) -> page_text | None
