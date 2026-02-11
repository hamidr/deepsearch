"""Pure parsing helpers for LLM output and HTML content."""

import json
import re

from bs4 import BeautifulSoup


def strip_think(text):
    """Remove <think>...</think> blocks produced by deepseek-r1."""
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
    """Pure: HTML string -> cleaned plain text, truncated to limit."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "svg"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:limit]
