"""Shared fixtures for Forage BDD tests."""

from types import SimpleNamespace

import pytest


def _fake_list_response(model_names):
    """Build a mock that mimics ``ollama.ListResponse``."""
    models = [SimpleNamespace(model=n) for n in model_names]
    return SimpleNamespace(models=models)


@pytest.fixture()
def mock_ollama(monkeypatch):
    """Return a helper that patches ``ollama.list()`` with a controlled model list.

    Usage in steps::

        mock_ollama(["qwen2.5:latest", "llama3:latest"])
    """

    def _setup(model_names):
        monkeypatch.setattr("ollama.list", lambda: _fake_list_response(model_names))

    return _setup


@pytest.fixture()
def mock_ollama_unreachable(monkeypatch):
    """Patch ``ollama.list()`` so it raises a connection error."""

    def _raise():
        raise ConnectionError("Ollama is not running")

    monkeypatch.setattr("ollama.list", _raise)
