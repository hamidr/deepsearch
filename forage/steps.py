"""Step functions for the research loop.

Pure functions that return Result types and LogEvent lists instead of
performing I/O directly. The orchestrator handles emitting logs and
interpreting Ok/Err results.
"""

import json
import time

from .domain import (
    Config,
    ContinueSearching,
    Err,
    EvalResult,
    LogEvent,
    Ok,
    PlanResult,
    ReadyToSynthesize,
)
from .parsing import extract_json, strip_think, truncate
from .prompts import DECIDE_PROMPT, PLAN_PROMPT, SYNTHESIZE_PROMPT
from .terminal import C, banner, log


def _join_findings(findings, limit):
    joined = "\n\n---\n\n".join(findings)
    return truncate(joined, limit)


def plan_queries(question, findings, config, llm):
    """Ask LLM for search queries. Returns Result[PlanResult].

    Pure except for the LLM call (injected). Accumulates LogEvents
    instead of printing directly.
    """
    logs = [LogEvent(">>", "Planning search queries ...", C.CYAN)]
    ctx = ""
    if findings:
        ctx = f"Knowledge so far (abbreviated):\n{truncate(_join_findings(findings, config.findings_limit), 4000)}"

    raw = llm(
        PLAN_PROMPT.format(n=config.queries_per_round, context=ctx, question=question),
    )
    try:
        plan = extract_json(raw)
        raw_queries = plan.get("queries", [question])[: config.queries_per_round]
        queries = [q[0] if isinstance(q, list) else q for q in raw_queries]
    except (ValueError, json.JSONDecodeError) as e:
        return Err(error=str(e), context="plan_queries: failed to parse LLM response")

    for q in queries:
        logs.append(LogEvent("  ->", q, C.DIM))
    return Ok(PlanResult(queries=queries, logs=logs))


def execute_searches(queries, visited_urls, config, search, fetch):
    """Run queries, fetch pages, return new findings. Mutates visited_urls."""
    round_findings = []
    for query in queries:
        log("o", f"Searching: {query}", C.YELLOW)
        results = search(query, config.results_per_query)

        if not results:
            log("  !", "No results", C.RED)
            continue

        for r in results:
            title = r.get("title", "")
            url = r.get("href", "")
            snippet = r.get("body", "")
            round_findings.append(f"[{title}]({url})\n{snippet}")
            log("  +", title[:70], C.GREEN)

        urls = [r["href"] for r in results[: config.pages_per_query] if r.get("href") and r["href"] not in visited_urls]
        for url in urls:
            visited_urls.add(url)
            log("  @", f"Fetching {url[:72]} ...", C.DIM)
            content = fetch(url)
            if content:
                round_findings.append(f"[Content from {url}]\n{content}")

        time.sleep(config.search_delay)

    return round_findings


def evaluate_progress(question, findings, iteration, config, llm):
    """Ask LLM whether to continue searching or synthesize. Returns Result[EvalResult]."""
    logs = [LogEvent("?", "Evaluating progress ...", C.CYAN)]
    raw = llm(
        DECIDE_PROMPT.format(
            question=question,
            iteration=iteration,
            max_iter=config.max_iterations,
            findings=_join_findings(findings, config.findings_limit),
        ),
    )
    try:
        parsed = extract_json(raw)
    except (ValueError, json.JSONDecodeError) as e:
        return Err(error=str(e), context="evaluate_progress: failed to parse LLM response")

    if parsed.get("action") == "search":
        decision = ContinueSearching(
            gaps=parsed.get("gaps", ""),
            suggested_queries=parsed.get("queries", []),
        )
    else:
        decision = ReadyToSynthesize(
            confidence=parsed.get("confidence", "medium"),
        )

    return Ok(EvalResult(decision=decision, logs=logs))


def synthesize_report(question, findings, config, llm):
    """Generate the final research report from accumulated findings."""
    banner("Synthesizing Report")
    log(">>", "Generating comprehensive report ...", C.CYAN)
    report = llm(
        SYNTHESIZE_PROMPT.format(
            question=question,
            findings=_join_findings(findings, config.findings_limit * 2),
        ),
        "You are an expert research analyst who writes clear, thorough reports.",
    )
    return strip_think(report)
