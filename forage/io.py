"""Side-effectful I/O implementations: LLM calls, web search, page fetching."""

import httpx
import ollama
from ddgs import DDGS

from .parsing import extract_text
from .terminal import C, log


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
