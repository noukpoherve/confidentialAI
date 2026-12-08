"""Per-model request tweaks for OpenAI-compatible chat-completions providers."""

from __future__ import annotations


def chat_model_extra_params(model: str) -> dict:
    """
    Extra body fields needed by some models.

    gpt-oss models (e.g. Groq's openai/gpt-oss-20b) reason before answering; a low
    reasoning effort keeps latency inside the classifier's fail-open timeout.
    """
    if "gpt-oss" in model:
        return {"reasoning_effort": "low"}
    return {}


def error_snippet(text: str | None, limit: int = 300) -> str:
    """Truncated upstream error body: provider error codes (model_decommissioned...)."""
    return (text or "")[:limit].replace("\n", " ")
