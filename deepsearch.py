#!/usr/bin/env python3
"""
DeepSearch — Local deep research agent using DuckDuckGo + Ollama (deepseek-r1).

Iteratively searches the web, fetches pages, and uses a local LLM to analyze
findings, identify knowledge gaps, refine queries, and synthesize a report.
"""

import argparse
import json
import re
import sys
import time

import httpx
import ollama
from bs4 import BeautifulSoup
from ddgs import DDGS

# ── Configuration ────────────────────────────────────────────────────────────

DEFAULT_MODEL = "deepseek-r1"
MAX_ITERATIONS = 5
QUERIES_PER_ROUND = 3
RESULTS_PER_QUERY = 5
PAGES_TO_FETCH_PER_QUERY = 2
PAGE_CHAR_LIMIT = 3000
SEARCH_DELAY_SEC = 1.0
FINDINGS_CONTEXT_LIMIT = 12000  # max chars of findings sent to LLM per call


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


# ── LLM helpers ──────────────────────────────────────────────────────────────

def llm(prompt, system="You are a research assistant.", model=DEFAULT_MODEL):
    resp = ollama.chat(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    )
    return resp["message"]["content"]


def strip_think(text):
    """Remove <think>…</think> blocks produced by deepseek-r1."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def extract_json(text):
    """Pull the first JSON object out of an LLM response."""
    text = strip_think(text)
    # fenced code block
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if m:
        return json.loads(m.group(1))
    # bare JSON
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        return json.loads(m.group(0))
    raise ValueError(f"No JSON found in: {text[:300]}")


def truncate(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit] + "\n\n[... truncated ...]"


# ── Web helpers ──────────────────────────────────────────────────────────────

def search_ddg(query, max_results=RESULTS_PER_QUERY):
    try:
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=max_results))
    except Exception as e:
        log("!", f"Search failed for '{query}': {e}", C.RED)
        return []


def fetch_page(url, timeout=10):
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

        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "svg"]):
            tag.decompose()

        text = soup.get_text(separator="\n", strip=True)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text[:PAGE_CHAR_LIMIT]
    except Exception as e:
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


# ── Core agent loop ──────────────────────────────────────────────────────────

def deepsearch(question, model=DEFAULT_MODEL, max_iter=MAX_ITERATIONS):
    banner(f"DeepSearch: {question}")

    all_findings = []   # list of short text blocks
    visited_urls = set()

    def findings_text(limit=FINDINGS_CONTEXT_LIMIT):
        joined = "\n\n---\n\n".join(all_findings)
        return truncate(joined, limit)

    try:
        for iteration in range(1, max_iter + 1):
            banner(f"Iteration {iteration} / {max_iter}")

            # ── 1. Plan queries ──────────────────────────────────────────
            log(">>", "Planning search queries ...", C.CYAN)
            ctx = ""
            if all_findings:
                ctx = f"Knowledge so far (abbreviated):\n{truncate(findings_text(), 4000)}"

            raw = llm(
                PLAN_PROMPT.format(
                    n=QUERIES_PER_ROUND, context=ctx, question=question
                ),
                model=model,
            )
            try:
                plan = extract_json(raw)
                queries = plan.get("queries", [question])[:QUERIES_PER_ROUND]
            except (ValueError, json.JSONDecodeError):
                queries = [question]

            for q in queries:
                log("  ->", q, C.DIM)

            # ── 2. Execute searches & fetch pages ────────────────────────
            round_findings = []
            for query in queries:
                log("o", f"Searching: {query}", C.YELLOW)
                results = search_ddg(query)

                if not results:
                    log("  !", "No results", C.RED)
                    continue

                for r in results:
                    title = r.get("title", "")
                    url = r.get("href", "")
                    snippet = r.get("body", "")
                    round_findings.append(f"[{title}]({url})\n{snippet}")
                    log("  +", title[:70], C.GREEN)

                # Fetch full page content for top N unseen URLs
                urls = [
                    r["href"]
                    for r in results[:PAGES_TO_FETCH_PER_QUERY]
                    if r.get("href") and r["href"] not in visited_urls
                ]
                for url in urls:
                    visited_urls.add(url)
                    log("  @", f"Fetching {url[:72]} ...", C.DIM)
                    content = fetch_page(url)
                    if content:
                        round_findings.append(
                            f"[Content from {url}]\n{content}"
                        )

                time.sleep(SEARCH_DELAY_SEC)

            all_findings.extend(round_findings)
            log(
                "#",
                f"{len(round_findings)} new findings  |  "
                f"{len(all_findings)} total  |  "
                f"{len(visited_urls)} pages fetched",
                C.MAGENTA,
            )

            # ── 3. Decide: continue or synthesize ────────────────────────
            if iteration < max_iter:
                log("?", "Evaluating progress ...", C.CYAN)
                raw = llm(
                    DECIDE_PROMPT.format(
                        question=question,
                        iteration=iteration,
                        max_iter=max_iter,
                        findings=findings_text(),
                    ),
                    model=model,
                )
                try:
                    decision = extract_json(raw)
                except (ValueError, json.JSONDecodeError):
                    decision = {"action": "synthesize"}

                if decision.get("action") == "search":
                    gaps = decision.get("gaps", "")
                    log("<>", f"Gaps identified: {gaps}", C.YELLOW)
                    # Suggested queries feed into next iteration's context
                    continue
                else:
                    conf = decision.get("confidence", "medium")
                    log("*", f"Sufficient information gathered (confidence: {conf})", C.GREEN)
                    break

    except KeyboardInterrupt:
        log("\n!", "Interrupted — synthesizing with what we have so far ...", C.YELLOW)

    # ── 4. Synthesize final report ───────────────────────────────────────
    if not all_findings:
        log("!", "No findings collected. Cannot generate report.", C.RED)
        return ""

    banner("Synthesizing Report")
    log(">>", "Generating comprehensive report ...", C.CYAN)

    report = llm(
        SYNTHESIZE_PROMPT.format(
            question=question,
            findings=findings_text(limit=FINDINGS_CONTEXT_LIMIT * 2),
        ),
        system="You are an expert research analyst who writes clear, thorough reports.",
        model=model,
    )
    report = strip_think(report)

    banner("Final Report")
    print(report)

    return report


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="DeepSearch — local deep research with DuckDuckGo + Ollama"
    )
    parser.add_argument("question", nargs="*", help="Research question")
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL, help="Ollama model name")
    parser.add_argument(
        "-n", "--iterations", type=int, default=MAX_ITERATIONS,
        help="Max search iterations",
    )
    args = parser.parse_args()

    question = " ".join(args.question) if args.question else ""
    if not question:
        print(f"{C.BOLD}DeepSearch{C.RESET} — local deep research with DuckDuckGo + Ollama\n")
        question = input(f"{C.CYAN}Enter research question:{C.RESET} ").strip()
        if not question:
            print("No question provided.")
            sys.exit(1)

    deepsearch(question, model=args.model, max_iter=args.iterations)


if __name__ == "__main__":
    main()
