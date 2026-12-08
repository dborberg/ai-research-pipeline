"""Resolve the OpenAI key for the local command center without printing it."""

from __future__ import annotations

import os

from app.runtime_secrets import get_openai_api_key


def resolve_api_key() -> str:
    allow_gcp = os.getenv("AI_SIGNAL_DISABLE_GCP_SECRETS") != "1"
    return (get_openai_api_key(default="", allow_gcp_fallback=allow_gcp) or "").strip()


def explain_generation_failure(exc: BaseException) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    lowered = message.lower()
    if any(token in lowered for token in ("api key", "openai_api_key", "incorrect api key", "authentication", "invalid_api_key")) or "401" in lowered:
        return (
            "OpenAI rejected the API key. Check OPENAI_API_KEY in the environment or .env, then try again.\n"
            f"{message}"
        )
    if any(token in lowered for token in ("timeout", "timed out", "rate limit", "429", "503", "after 3 attempts", "after 2 attempts")):
        return f"OpenAI did not complete the request after retries. {message}"
    return message
