Feature: Model resolution
  Forage auto-detects an Ollama model when none is specified,
  respecting a priority list of preferred models.

  # ── Explicit model ────────────────────────────────────────────

  Scenario: Use explicitly specified model that exists
    Given Ollama has models "qwen2.5:latest,llama3:latest"
    When I resolve the model with preferred "qwen2.5:latest"
    Then the resolved model is "qwen2.5:latest"

  Scenario: Error when explicitly specified model not found
    Given Ollama has models "llama3:latest"
    When I resolve the model with preferred "mistral"
    Then it exits with an error

  # ── Prefix matching ──────────────────────────────────────────

  Scenario: Match model by prefix
    Given Ollama has models "qwen2.5:latest,llama3:8b"
    When I resolve the model with preferred "qwen2.5"
    Then the resolved model is "qwen2.5:latest"

  # ── Auto-detection with priority list ────────────────────────

  Scenario: Pick first preferred model when available
    Given Ollama has models "llama3:latest,qwen2.5:latest,gemma:7b"
    When I resolve the model without a preference
    Then the resolved model is "qwen2.5:latest"

  Scenario: Fall back to second preferred model when first is absent
    Given Ollama has models "gemma:7b,llama3:latest"
    When I resolve the model without a preference
    Then the resolved model is "llama3:latest"

  Scenario: Fall back to first available model when no preferred models exist
    Given Ollama has models "gemma:7b,phi3:latest"
    When I resolve the model without a preference
    Then the resolved model is "gemma:7b"

  # ── Error cases ──────────────────────────────────────────────

  Scenario: Error when Ollama has no models
    Given Ollama has no models
    When I resolve the model without a preference
    Then it exits with an error

  Scenario: Error when Ollama is unreachable
    Given Ollama is unreachable
    When I resolve the model without a preference
    Then it exits with an error
