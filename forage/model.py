"""Model resolution: detect or validate an Ollama model."""

import sys

import ollama

from .terminal import C, log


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
