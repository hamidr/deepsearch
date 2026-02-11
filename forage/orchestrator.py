"""Orchestrator: wires I/O implementations and drives the research loop."""

import time as _time

from .domain import Config, ContinueSearching, Err, Finding, Ok, ReadyToSynthesize
from .io import fetch_page, llm_call, search_ddg
from .model import resolve_model_or_exit
from .steps import (
    evaluate_progress,
    plan_queries,
    process_search_results,
    synthesize_report,
)
from .terminal import C, banner, log


def _emit_logs(events):
    """Emit a list of LogEvents to the terminal."""
    for evt in events:
        if evt.kind == "banner":
            banner(evt.message)
        else:
            log(evt.icon, evt.message, evt.color)


def execute_search_round(queries, visited_urls, config, search, fetch, sleep=_time.sleep):
    """I/O boundary: run queries, fetch pages, return new findings.

    Calls the pure process_search_results for each query's results,
    then performs the I/O (fetch, sleep) here at the boundary.
    Returns (round_findings, newly_visited).
    """
    round_findings = []
    newly_visited = set()

    for query in queries:
        log("o", f"Searching: {query}", C.YELLOW)
        raw_results = search(query, config.results_per_query)

        if not raw_results:
            log("  !", "No results", C.RED)
            continue

        snippet_findings, urls_to_fetch, logs = process_search_results(
            raw_results, visited_urls | newly_visited, config.pages_per_query,
        )
        _emit_logs(logs)
        round_findings.extend(snippet_findings)

        for url in urls_to_fetch:
            newly_visited.add(url)
            log("  @", f"Fetching {url[:72]} ...", C.DIM)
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
):
    if config is None:
        config = Config(model=resolve_model_or_exit())

    # Build default callables that close over config
    if llm is None:
        llm = lambda prompt, system="You are a research assistant.": llm_call(prompt, system, model=config.model)
    if search is None:
        search = search_ddg
    if fetch is None:
        fetch = lambda url: fetch_page(url, page_char_limit=config.page_char_limit)

    banner(f"Forage: {question}")

    all_findings = []
    all_findings_rendered = []
    visited_urls = set()

    try:
        for iteration in range(1, config.max_iterations + 1):
            banner(f"Iteration {iteration} / {config.max_iterations}")

            result = plan_queries(question, all_findings_rendered, config, llm)
            match result:
                case Ok(value=plan):
                    _emit_logs(plan.logs)
                    queries = plan.queries
                case Err(error=error):
                    log("!", f"Query planning failed: {error}", C.YELLOW)
                    queries = [question]

            round_findings, newly_visited = execute_search_round(
                queries, visited_urls, config, search, fetch,
            )
            all_findings.extend(round_findings)
            all_findings_rendered.extend(f.render() for f in round_findings)
            visited_urls |= newly_visited

            log(
                "#",
                f"{len(round_findings)} new findings  |  "
                f"{len(all_findings)} total  |  "
                f"{len(visited_urls)} pages fetched",
                C.MAGENTA,
            )

            if iteration < config.max_iterations:
                eval_result = evaluate_progress(
                    question, all_findings_rendered, iteration, config, llm,
                )
                match eval_result:
                    case Ok(value=ev):
                        _emit_logs(ev.logs)
                        match ev.decision:
                            case ContinueSearching(gaps=gaps):
                                log("<>", f"Gaps identified: {gaps}", C.YELLOW)
                                continue
                            case ReadyToSynthesize(confidence=conf):
                                log("*", f"Sufficient information gathered (confidence: {conf})", C.GREEN)
                                break
                    case Err(error=error):
                        log("!", f"Progress evaluation failed: {error}", C.YELLOW)
                        log("*", "Falling back to synthesize", C.YELLOW)
                        break

    except KeyboardInterrupt:
        log("\n!", "Interrupted — synthesizing with what we have so far ...", C.YELLOW)

    if not all_findings:
        log("!", "No findings collected. Cannot generate report.", C.RED)
        return ""

    report, synth_logs = synthesize_report(question, all_findings_rendered, config, llm)
    _emit_logs(synth_logs)

    banner("Final Report")
    print(report)

    return report
