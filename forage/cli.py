"""CLI entry point for Forage."""

import argparse
import sys

from .domain import Config
from .model import resolve_model_or_exit
from .orchestrator import forage
from .terminal import C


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

    model = resolve_model_or_exit(args.model)
    config = Config(model=model, max_iterations=args.iterations)
    forage(question, config=config)


if __name__ == "__main__":
    main()
