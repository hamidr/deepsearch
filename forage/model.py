"""Model resolution: detect or validate an Ollama model.

Pure logic in resolve_model(). I/O boundary in resolve_model_or_exit().
"""

import sys

import ollama

from .domain import Err, LogEvent, Ok
from .terminal import C, log


PREFERRED_MODELS = ["qwen2.5", "llama3"]


def _match_model(name, model_names):
    """Match a model name allowing prefix matches (e.g. 'qwen2.5' -> 'qwen2.5:latest')."""
    return next((n for n in model_names if n == name or n.startswith(f"{name}:")), None)


def resolve_model(model_names, preferred=None):
    """Pure: pick a model from available names. Returns Ok((model, logs)) or Err."""
    if not model_names:
        return Err("No models available in Ollama. Pull one first: ollama pull <model>")

    if preferred:
        match = _match_model(preferred, model_names)
        if match:
            return Ok((match, []))
        return Err(
            error=f"Model '{preferred}' not found in Ollama.",
            context=f"Available models: {', '.join(model_names)}",
        )

    for candidate in PREFERRED_MODELS:
        match = _match_model(candidate, model_names)
        if match:
            return Ok((match, [LogEvent("*", f"No model specified — using '{match}'", C.YELLOW)]))

    chosen = model_names[0]
    return Ok((chosen, [LogEvent("*", f"No model specified — using '{chosen}'", C.YELLOW)]))


def resolve_model_or_exit(preferred=None):
    """I/O boundary: query Ollama, resolve model, or exit on error."""
    try:
        response = ollama.list()
    except Exception as e:
        log("!", f"Cannot connect to Ollama: {e}", C.RED)
        sys.exit(1)

    model_names = [m.model for m in response.models]
    result = resolve_model(model_names, preferred)

    match result:
        case Ok(value=(model, logs)):
            for evt in logs:
                log(evt.icon, evt.message, evt.color)
            return model
        case Err(error=error, context=context):
            log("!", error, C.RED)
            if context:
                log(" ", context, C.DIM)
            sys.exit(1)
