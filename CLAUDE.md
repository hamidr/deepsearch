# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Forage is a local deep research agent. It iteratively searches the web via DuckDuckGo, fetches and extracts page content, uses a local Ollama LLM to evaluate findings and refine queries, then synthesizes a structured markdown report.

## Build & Run

**Prerequisites:** Ollama running locally with a model pulled (default: `qwen2.5`).

```bash
# Nix (preferred)
nix build                  # build → ./result/bin/forage
nix develop                # dev shell with all Python deps
nix run . -- "question"    # build + run in one step

# pip (alternative)
pip install -r requirements.txt
python -m forage "question"
```

**CLI flags:** `-m MODEL` (Ollama model), `-n N` (max iterations, default 5).

**Tests:** `pytest tests/` — requires `pytest` and `pytest-bdd` (see `requirements-dev.txt`).

## Module Structure

```
forage/
  __init__.py          # Re-exports: forage(), Config, resolve_model, main
  domain.py            # Value Objects, Result type, DI type aliases
  prompts.py           # PLAN_PROMPT, DECIDE_PROMPT, SYNTHESIZE_PROMPT
  parsing.py           # strip_think, extract_json, truncate, extract_text
  model.py             # resolve_model (pure) + resolve_model_or_exit (I/O boundary)
  io.py                # llm_call, search_ddg, fetch_page
  terminal.py          # class C, log(), banner()
  steps.py             # plan_queries, process_search_results, evaluate_progress, synthesize_report (pure)
  orchestrator.py      # forage() — wires I/O, handles errors, emits logs
  cli.py               # main(), argparse
```

**Dependency direction:** `domain.py` imports nothing from the project. `steps.py` imports `domain`, `prompts`, `parsing`. `orchestrator.py` imports everything. No cycles.

## Architecture

**Domain types (`domain.py`):** `Finding`, `SearchResult`, `ContinueSearching`/`ReadyToSynthesize` (search decisions), `LogEvent`, `ResearchState` (immutable state with transition methods), and step result types (`PlanResult`, `EvalResult`). A simple `Result = Ok[T] | Err` type is used for explicit error handling.

**Pure step functions (`steps.py`):** `plan_queries`, `evaluate_progress`, and `synthesize_report` return `Result` types with accumulated `LogEvent` lists instead of performing I/O. `process_search_results` converts raw DDG dicts into `Finding` value objects.

**Orchestrator (`orchestrator.py`):** The `forage()` function wires I/O implementations, drives the research loop using immutable `ResearchState`, and pattern-matches `Ok`/`Err` results from step functions. All terminal output goes through an injectable `emit: Callable[[LogEvent], None]` callback.

**Dependency injection:** Core functions accept callable dependencies:
- `LlmFn = Callable[[str, str], str]` — (prompt, system_msg) → response
- `SearchFn = Callable[[str, int], list[dict]]` — (query, max_results) → results
- `FetchFn = Callable[[str], str | None]` — (url) → page_text | None

Default implementations (`llm_call`, `search_ddg`, `fetch_page`) live in `io.py`.

**Research loop** (`forage()` orchestrator):
1. `plan_queries()` — LLM generates diverse search queries
2. `execute_search_round()` — runs queries via DuckDuckGo, fetches top URLs, collects `Finding` objects
3. `evaluate_progress()` — LLM decides: `ContinueSearching` or `ReadyToSynthesize`
4. Loop back to step 1 if gaps remain (up to `max_iterations`)
5. `synthesize_report()` — LLM produces final markdown report from all findings

**Error handling:** Step functions return `Err` on parse failures. The orchestrator logs errors and applies explicit fallbacks (same decisions as before, but visible).

**Model resolution (`model.py`):** `resolve_model()` is pure (takes model name list, returns `Result`). `resolve_model_or_exit()` handles Ollama I/O and `sys.exit`. The package re-exports `resolve_model_or_exit` as `resolve_model` for backward compatibility.

**Config** is a frozen dataclass controlling model, iteration limits, results counts, and rate limiting.

**LLM output parsing:** `extract_json()` handles both fenced code blocks and raw JSON in LLM responses. `strip_think()` removes `<think>` blocks from deepseek-r1 style models.

## Nix Packaging

`flake.nix` uses flake-parts for multi-platform builds (x86_64/aarch64, linux/darwin). The `primp` dependency requires platform-specific pre-built wheels fetched by URL+hash — updating `primp` means updating all four platform entries.
