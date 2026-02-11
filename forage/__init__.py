"""Forage — Local deep research agent using DuckDuckGo + Ollama."""

from .cli import main
from .domain import Config
from .model import resolve_model_or_exit as resolve_model
from .orchestrator import forage

__all__ = ["Config", "forage", "main", "resolve_model"]
