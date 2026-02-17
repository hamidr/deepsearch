# Forage

[![GitHub release](https://img.shields.io/github/v/release/hamidr/forage)](https://github.com/hamidr/forage/releases)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Nix](https://img.shields.io/badge/Nix-flake-5277C3?logo=nixos)](https://nixos.org)
[![Ollama](https://img.shields.io/badge/Ollama-local%20LLM-black)](https://ollama.com)

Local deep research agent that iteratively searches the web via DuckDuckGo, fetches pages, and uses a local LLM (via [Ollama](https://ollama.com)) to analyze findings, identify knowledge gaps, refine queries, and synthesize a report.

## How it works

1. **Plan** — the LLM generates diverse search queries for the research question
2. **Search & fetch** — queries are run against DuckDuckGo; top results are fetched and extracted
3. **Evaluate** — the LLM decides whether enough information has been gathered or more searching is needed
4. **Repeat** — steps 1-3 loop up to N iterations, with the LLM refining its approach each round
5. **Synthesize** — a final structured report is generated from all collected findings

## Prerequisites

- [Ollama](https://ollama.com) running locally with a model pulled (default: `qwen2.5`)
- [Nix](https://nixos.org) (with flakes enabled) **or** Python 3.10+ with pip

## Usage

### With Nix

```sh
# Run directly
nix run github:hamidr/forage -- "your research question"

# Or build and run
nix build
./result/bin/forage "your research question"

# Dev shell with all dependencies
nix develop
```

### With pip

```sh
pip install -r requirements.txt
python forage.py "your research question"
```

### Options

```
forage [-h] [-m MODEL] [-n ITERATIONS] [question ...]

  question              Research question (or omit for interactive prompt)
  -m, --model MODEL     Ollama model name (default: qwen2.5)
  -n, --iterations N    Max search iterations (default: 5)
```

## Example

```sh
forage -m llama3 -n 3 "What are the trade-offs between SQLite and PostgreSQL for embedded analytics?"
```
