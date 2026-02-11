"""Orchestrator: wires I/O implementations and drives the research loop."""

import time as _time
from collections.abc import Callable

from .domain import (
    Config,
    ContinueSearching,
    Err,
    Finding,
    LogEvent,
    Ok,
    ReadyToSynthesize,
    ResearchState,
)
from .io import fetch_page, llm_call, search_ddg
from .model import resolve_model_or_exit
from .steps import (
    evaluate_progress,
    plan_queries,
    process_search_results,
    synthesize_report,
)
from .terminal import C, banner, log


def _default_emit(event: LogEvent) -> None:
    """Default emit: route LogEvents to terminal."""
    if event.kind == "banner":
        banner(event.message)
    else:
        log(event.icon, event.message, event.color)


def _emit_all(events: list[LogEvent], emit: Callable[[LogEvent], None]) -> None:
    for evt in events:
        emit(evt)


def execute_search_round(queries, visited_urls, config, search, fetch, emit, sleep=_time.sleep):
    """I/O boundary: run queries, fetch pages, return new findings.

    Calls the pure process_search_results for each query's results,
    then performs the I/O (fetch, sleep) here at the boundary.
    Returns (round_findings, newly_visited).
    """
    round_findings = []
    newly_visited = set()

    for query in queries:
        emit(LogEvent("o", f"Searching: {query}", C.YELLOW))
        raw_results = search(query, config.results_per_query)

        if not raw_results:
            emit(LogEvent("  !", "No results", C.RED))
            continue

        snippet_findings, urls_to_fetch, logs = process_search_results(
            raw_results, visited_urls | newly_visited, config.pages_per_query,
        )
        _emit_all(logs, emit)
        round_findings.extend(snippet_findings)

        for url in urls_to_fetch:
            newly_visited.add(url)
            emit(LogEvent("  @", f"Fetching {url[:72]} ...", C.DIM))
            content = fetch(url)
            if content:
                round_findings.append(Finding(
                    source_url=url,
                    title="",
                    content=content,
                    kind="page_content",
                ))

        sleep(config.search_delay)

    return round_findings, newly_visited


def forage(
    question,
    config=None,
    llm=None,
    search=None,
    fetch=None,
    emit=None,
):
    if emit is None:
        emit = _default_emit

    if config is None:
        config = Config(model=resolve_model_or_exit())

    # Build default callables that close over config
    if llm is None:
        llm = lambda prompt, system="You are a research assistant.": llm_call(prompt, system, model=config.model)
    if search is None:
        search = search_ddg
    if fetch is None:
        fetch = lambda url: fetch_page(url, page_char_limit=config.page_char_limit)

    emit(LogEvent(icon="", message=f"Forage: {question}", kind="banner"))

    state = ResearchState(question=question)

    try:
        for iteration in range(1, config.max_iterations + 1):
            state = state.next_iteration()
            emit(LogEvent(icon="", message=f"Iteration {iteration} / {config.max_iterations}", kind="banner"))

            rendered = state.render_findings(config.findings_limit)
            rendered_list = [rendered] if rendered else []

            result = plan_queries(question, rendered_list, config, llm)
            match result:
                case Ok(value=plan):
                    _emit_all(plan.logs, emit)
                    queries = plan.queries
                case Err(error=error):
                    emit(LogEvent("!", f"Query planning failed: {error}", C.YELLOW))
                    queries = [question]

            round_findings, newly_visited = execute_search_round(
                queries, state.visited_urls, config, search, fetch, emit,
            )
            state = state.add_findings(round_findings, newly_visited)

            emit(LogEvent(
                "#",
                f"{len(round_findings)} new findings  |  "
                f"{len(state.findings)} total  |  "
                f"{len(state.visited_urls)} pages fetched",
                C.MAGENTA,
            ))

            if iteration < config.max_iterations:
                findings_for_eval = [f.render() for f in state.findings]
                eval_result = evaluate_progress(
                    question, findings_for_eval, iteration, config, llm,
                )
                match eval_result:
                    case Ok(value=ev):
                        _emit_all(ev.logs, emit)
                        match ev.decision:
                            case ContinueSearching(gaps=gaps):
                                emit(LogEvent("<>", f"Gaps identified: {gaps}", C.YELLOW))
                                continue
                            case ReadyToSynthesize(confidence=conf):
                                emit(LogEvent("*", f"Sufficient information gathered (confidence: {conf})", C.GREEN))
                                break
                    case Err(error=error):
                        emit(LogEvent("!", f"Progress evaluation failed: {error}", C.YELLOW))
                        emit(LogEvent("*", "Falling back to synthesize", C.YELLOW))
                        break

    except KeyboardInterrupt:
        emit(LogEvent("\n!", "Interrupted — synthesizing with what we have so far ...", C.YELLOW))

    if not state.findings:
        emit(LogEvent("!", "No findings collected. Cannot generate report.", C.RED))
        return ""

    findings_rendered = [f.render() for f in state.findings]
    report, synth_logs = synthesize_report(question, findings_rendered, config, llm)
    _emit_all(synth_logs, emit)

    emit(LogEvent(icon="", message="Final Report", kind="banner"))
    print(report)

    return report
