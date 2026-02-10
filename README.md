# DeepSearch

Local deep research agent that iteratively searches the web via DuckDuckGo, fetches pages, and uses a local LLM (via [Ollama](https://ollama.com)) to analyze findings, identify knowledge gaps, refine queries, and synthesize a report.

## How it works

1. **Plan** — the LLM generates diverse search queries for the research question
2. **Search & fetch** — queries are run against DuckDuckGo; top results are fetched and extracted
3. **Evaluate** — the LLM decides whether enough information has been gathered or more searching is needed
4. **Repeat** — steps 1-3 loop up to N iterations, with the LLM refining its approach each round
5. **Synthesize** — a final structured report is generated from all collected findings

## Prerequisites

- [Ollama](https://ollama.com) running locally with a model pulled (default: `deepseek-r1`)
- [Nix](https://nixos.org) (with flakes enabled) **or** Python 3.10+ with pip

## Usage

### With Nix

```sh
# Run directly
nix run github:hamidr/deepsearch -- "your research question"

# Or build and run
nix build
./result/bin/deepsearch "your research question"

# Dev shell with all dependencies
nix develop
```

### With pip

```sh
pip install -r requirements.txt
python deepsearch.py "your research question"
```

### Options

```
deepsearch [-h] [-m MODEL] [-n ITERATIONS] [question ...]

  question              Research question (or omit for interactive prompt)
  -m, --model MODEL     Ollama model name (default: deepseek-r1)
  -n, --iterations N    Max search iterations (default: 5)
```

## Example

```sh
deepsearch -m llama3 -n 3 "What are the trade-offs between SQLite and PostgreSQL for embedded analytics?"
```
