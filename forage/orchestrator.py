"""Orchestrator: wires I/O implementations and drives the research loop."""

from .domain import Config, ContinueSearching, Err, Ok, ReadyToSynthesize
from .io import fetch_page, llm_call, search_ddg
from .model import resolve_model
from .steps import (
    evaluate_progress,
    execute_searches,
    plan_queries,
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


def forage(
    question,
    config=None,
    llm=None,
    search=None,
    fetch=None,
):
    if config is None:
        config = Config(model=resolve_model())

    # Build default callables that close over config
    if llm is None:
        llm = lambda prompt, system="You are a research assistant.": llm_call(prompt, system, model=config.model)
    if search is None:
        search = search_ddg
    if fetch is None:
        fetch = lambda url: fetch_page(url, page_char_limit=config.page_char_limit)

    banner(f"Forage: {question}")

    all_findings = []
    visited_urls = set()

    try:
        for iteration in range(1, config.max_iterations + 1):
            banner(f"Iteration {iteration} / {config.max_iterations}")

            result = plan_queries(question, all_findings, config, llm)
            match result:
                case Ok(value=plan):
                    _emit_logs(plan.logs)
                    queries = plan.queries
                case Err(error=error):
                    log("!", f"Query planning failed: {error}", C.YELLOW)
                    queries = [question]

            round_findings = execute_searches(queries, visited_urls, config, search, fetch)
            all_findings.extend(round_findings)

            log(
                "#",
                f"{len(round_findings)} new findings  |  "
                f"{len(all_findings)} total  |  "
                f"{len(visited_urls)} pages fetched",
                C.MAGENTA,
            )

            if iteration < config.max_iterations:
                eval_result = evaluate_progress(question, all_findings, iteration, config, llm)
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

    report = synthesize_report(question, all_findings, config, llm)

    banner("Final Report")
    print(report)

    return report
