# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Forage is a single-file (~400 LOC) local deep research agent. It iteratively searches the web via DuckDuckGo, fetches and extracts page content, uses a local Ollama LLM to evaluate findings and refine queries, then synthesizes a structured markdown report.

## Build & Run

**Prerequisites:** Ollama running locally with a model pulled (default: `qwen2.5`).

```bash
# Nix (preferred)
nix build                  # build → ./result/bin/forage
nix develop                # dev shell with all Python deps
nix run . -- "question"    # build + run in one step

# pip (alternative)
pip install -r requirements.txt
python forage.py "question"
```

**CLI flags:** `-m MODEL` (Ollama model), `-n N` (max iterations, default 5).

There are no tests, linter, or formatter configured.

## Architecture

Everything lives in `forage.py` — a single module with clear section markers.

**Dependency injection pattern:** The core functions (`plan_queries`, `execute_searches`, `evaluate_progress`, `synthesize_report`) accept callable dependencies rather than calling I/O directly:
- `LlmFn = Callable[[str, str], str]` — (prompt, system_msg) → response
- `SearchFn = Callable[[str, int], list[dict]]` — (query, max_results) → results
- `FetchFn = Callable[[str], str | None]` — (url) → page_text | None

Default implementations (`llm_call`, `search_ddg`, `fetch_page`) are wired in the `forage()` orchestrator. To test or swap backends, pass alternative callables.

**Research loop** (`forage()` orchestrator):
1. `plan_queries()` — LLM generates diverse search queries
2. `execute_searches()` — runs queries via DuckDuckGo, fetches top URLs, collects findings
3. `evaluate_progress()` — LLM decides: continue searching or synthesize
4. Loop back to step 1 if gaps remain (up to `max_iterations`)
5. `synthesize_report()` — LLM produces final markdown report from all findings

**Config** is a frozen dataclass controlling model, iteration limits, results counts, and rate limiting.

**LLM output parsing:** `extract_json()` handles both fenced code blocks and raw JSON in LLM responses. `strip_think()` removes `<think>` blocks from deepseek-r1 style models.

## Nix Packaging

`flake.nix` uses flake-parts for multi-platform builds (x86_64/aarch64, linux/darwin). The `primp` dependency requires platform-specific pre-built wheels fetched by URL+hash — updating `primp` means updating all four platform entries.
