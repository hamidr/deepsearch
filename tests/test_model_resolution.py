"""Step definitions for the model resolution feature."""

import pytest
from pytest_bdd import given, when, then, scenarios, parsers

from forage import resolve_model

scenarios("features/model_resolution.feature")


# ── Shared state ────────────────────────────────────────────────────────────


@pytest.fixture()
def context():
    """Mutable bag for passing data between steps."""
    return {}


# ── Given ───────────────────────────────────────────────────────────────────


@given(parsers.parse('Ollama has models "{model_csv}"'), target_fixture="context")
def ollama_has_models(mock_ollama, model_csv, context):
    mock_ollama(model_csv.split(","))
    return context


@given("Ollama has no models", target_fixture="context")
def ollama_has_no_models(mock_ollama, context):
    mock_ollama([])
    return context


@given("Ollama is unreachable", target_fixture="context")
def ollama_is_unreachable(mock_ollama_unreachable, context):
    return context


# ── When ────────────────────────────────────────────────────────────────────


@when(parsers.parse('I resolve the model with preferred "{preferred}"'))
def resolve_with_preferred(context, preferred):
    try:
        context["result"] = resolve_model(preferred=preferred)
    except SystemExit as exc:
        context["exit_code"] = exc.code


@when("I resolve the model without a preference")
def resolve_without_preference(context):
    try:
        context["result"] = resolve_model()
    except SystemExit as exc:
        context["exit_code"] = exc.code


# ── Then ────────────────────────────────────────────────────────────────────


@then(parsers.parse('the resolved model is "{expected}"'))
def check_resolved_model(context, expected):
    assert "result" in context, f"Expected a result but got exit code {context.get('exit_code')}"
    assert context["result"] == expected


@then("it exits with an error")
def check_exit_error(context):
    assert "exit_code" in context, "Expected SystemExit but resolve_model returned normally"
    assert context["exit_code"] != 0
