#!/usr/bin/env python3
"""
Forage — Local deep research agent using DuckDuckGo + Ollama.

Iteratively searches the web, fetches pages, and uses a local LLM to analyze
findings, identify knowledge gaps, refine queries, and synthesize a report.
"""

import argparse
import json
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
import ollama
from bs4 import BeautifulSoup
from ddgs import DDGS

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


# ── Terminal formatting ──────────────────────────────────────────────────────


class C:
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    MAGENTA = "\033[35m"
    RESET = "\033[0m"


def log(icon, msg, color=C.RESET):
    print(f"{color}{icon} {msg}{C.RESET}", flush=True)


def banner(title):
    rule = "\u2500" * 60
    print(f"\n{C.BOLD}{C.CYAN}{rule}\n  {title}\n{rule}{C.RESET}\n", flush=True)


# ── Pure helpers ─────────────────────────────────────────────────────────────


def strip_think(text):
    """Remove <think>…</think> blocks produced by deepseek-r1."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def extract_json(text):
    """Pull the first JSON object out of an LLM response."""
    text = strip_think(text)
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        return json.loads(m.group(0))
    raise ValueError(f"No JSON found in: {text[:300]}")


def truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[... truncated ...]"


def extract_text(html, limit):
    """Pure: HTML string → cleaned plain text, truncated to limit."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "svg"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:limit]


# ── Model resolution ────────────────────────────────────────────────────────


PREFERRED_MODELS = ["qwen2.5", "llama3"]


def _match_model(name, model_names):
    """Match a model name allowing prefix matches (e.g. 'qwen2.5' -> 'qwen2.5:latest')."""
    return next((n for n in model_names if n == name or n.startswith(f"{name}:")), None)


def resolve_model(preferred=None):
    """Return an explicit Ollama model name, or exit with an error."""
    try:
        response = ollama.list()
    except Exception as e:
        log("!", f"Cannot connect to Ollama: {e}", C.RED)
        sys.exit(1)

    model_names = [m.model for m in response.models]

    if not model_names:
        log("!", "No models available in Ollama. Pull one first: ollama pull <model>", C.RED)
        sys.exit(1)

    if preferred:
        match = _match_model(preferred, model_names)
        if match:
            return match
        log("!", f"Model '{preferred}' not found in Ollama.", C.RED)
        log(" ", f"Available models: {', '.join(model_names)}", C.DIM)
        sys.exit(1)

    for candidate in PREFERRED_MODELS:
        match = _match_model(candidate, model_names)
        if match:
            log("*", f"No model specified — using '{match}'", C.YELLOW)
            return match

    chosen = model_names[0]
    log("*", f"No model specified — using '{chosen}'", C.YELLOW)
    return chosen


# ── Default I/O implementations ─────────────────────────────────────────────


def llm_call(prompt, system="You are a research assistant.", *, model):
    resp = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    return resp["message"]["content"]


def search_ddg(query, max_results=5):
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=max_results))
    except Exception as e:
        log("!", f"Search failed for '{query}': {e}", C.RED)
        return []


def fetch_page(url, timeout=10, *, page_char_limit=3000):
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            )
        }
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            r = client.get(url, headers=headers)
            r.raise_for_status()
        return extract_text(r.text, page_char_limit)
    except Exception:
        return None


# ── Agent prompts ────────────────────────────────────────────────────────────

PLAN_PROMPT = """\
You are a research agent. Given a research question (and optionally prior \
knowledge), produce {n} diverse, targeted search queries that cover different \
angles of the topic.

{context}

Research question: {question}

Respond with ONLY a JSON object:
{{
  "queries": ["query 1", "query 2", ...],
  "strategy": "one-line explanation of approach"
}}"""

DECIDE_PROMPT = """\
You are a research agent evaluating progress.

Research question: {question}
Iteration: {iteration}/{max_iter}

Accumulated findings (summarised):
{findings}

Decide: do you have enough information for a thorough answer, or do you need \
more searching?

Respond with ONLY a JSON object — pick ONE format:

If MORE searching needed:
{{
  "action": "search",
  "queries": ["new query 1", "new query 2"],
  "gaps": "what is still missing"
}}

If READY to write the final report:
{{
  "action": "synthesize",
  "confidence": "high | medium | low"
}}"""

SYNTHESIZE_PROMPT = """\
You are an expert research analyst. Using ONLY the findings below, write a \
comprehensive, well-structured report that answers the research question.

Research question: {question}

Findings:
{findings}

Requirements:
- Start with a concise executive summary (3-5 sentences)
- Organise key findings by theme with clear headings
- Include specific facts, numbers, and details from the sources
- Note any conflicting information or gaps
- End with conclusions and key takeaways
- Use markdown formatting
- Cite the source URLs inline where relevant"""


# ── Step functions ───────────────────────────────────────────────────────────


def _join_findings(findings, limit):
    joined = "\n\n---\n\n".join(findings)
    return truncate(joined, limit)


def plan_queries(question, findings, config, llm):
    """Ask LLM for search queries based on the question and findings so far."""
    log(">>", "Planning search queries ...", C.CYAN)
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
    except (ValueError, json.JSONDecodeError):
        queries = [question]

    for q in queries:
        log("  ->", q, C.DIM)
    return queries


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
    """Ask LLM whether to continue searching or synthesize."""
    log("?", "Evaluating progress ...", C.CYAN)
    raw = llm(
        DECIDE_PROMPT.format(
            question=question,
            iteration=iteration,
            max_iter=config.max_iterations,
            findings=_join_findings(findings, config.findings_limit),
        ),
    )
    try:
        return extract_json(raw)
    except (ValueError, json.JSONDecodeError):
        return {"action": "synthesize"}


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


# ── Orchestrator ─────────────────────────────────────────────────────────────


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

            queries = plan_queries(question, all_findings, config, llm)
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
                decision = evaluate_progress(question, all_findings, iteration, config, llm)
                if decision.get("action") == "search":
                    log("<>", f"Gaps identified: {decision.get('gaps', '')}", C.YELLOW)
                    continue
                else:
                    conf = decision.get("confidence", "medium")
                    log("*", f"Sufficient information gathered (confidence: {conf})", C.GREEN)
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


# ── CLI ──────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="Forage — local deep research with DuckDuckGo + Ollama")
    parser.add_argument("question", nargs="*", help="Research question")
    parser.add_argument("-m", "--model", default=None, help="Ollama model name (auto-detected if omitted)")
    parser.add_argument(
        "-n",
        "--iterations",
        type=int,
        default=5,
        help="Max search iterations",
    )
    args = parser.parse_args()

    question = " ".join(args.question) if args.question else ""
    if not question:
        print(f"{C.BOLD}Forage{C.RESET} — local deep research with DuckDuckGo + Ollama\n")
        question = input(f"{C.CYAN}Enter research question:{C.RESET} ").strip()
        if not question:
            print("No question provided.")
            sys.exit(1)

    model = resolve_model(args.model)
    config = Config(model=model, max_iterations=args.iterations)
    forage(question, config=config)


if __name__ == "__main__":
    main()
