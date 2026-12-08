"""Central xAI client for the AI Signal Command Center.

Calls the Responses API at https://api.x.ai/v1/responses with the requests
library. That avoids the openai package and an extra SDK, and it is the
endpoint xAI recommends for current Grok models. The client also exposes
chat.completions.create and responses.create so existing report and clustering
call sites can pass it in without speaking HTTP themselves.
"""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any

import requests

from app.runtime_secrets import get_xai_api_key


XAI_API_URL = "https://api.x.ai/v1/responses"
DEFAULT_REASONING_MODEL = "grok-4.7"
DEFAULT_FAST_MODEL = "grok-4.3"
DEFAULT_TIMEOUT_SECONDS = 90.0
DEFAULT_REPORT_TIMEOUT_SECONDS = 300.0


def report_timeout_seconds() -> float:
    """Per-call timeout for long reasoning-model report generation.

    ``XAI_TIMEOUT_SECONDS`` overrides the default. Other callers keep the
    shorter ``DEFAULT_TIMEOUT_SECONDS`` unless they opt in here.
    """
    raw = (os.getenv("XAI_TIMEOUT_SECONDS") or "").strip()
    if not raw:
        return DEFAULT_REPORT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_REPORT_TIMEOUT_SECONDS
    if value <= 0:
        return DEFAULT_REPORT_TIMEOUT_SECONDS
    return value


class XAIError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class XAITimeoutError(XAIError):
    pass


class XAIAuthError(XAIError):
    pass


def reasoning_model_name() -> str:
    return (os.getenv("XAI_REASONING_MODEL") or DEFAULT_REASONING_MODEL).strip()


def fast_model_name() -> str:
    return (os.getenv("XAI_FAST_MODEL") or DEFAULT_FAST_MODEL).strip()


def _message_text(payload: dict[str, Any]) -> str:
    chunks: list[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if isinstance(content, str) and content.strip():
            chunks.append(content.strip())
            continue
        if not isinstance(content, list):
            text_value = item.get("text")
            if isinstance(text_value, str) and text_value.strip():
                chunks.append(text_value.strip())
            continue
        for part in content:
            if isinstance(part, str) and part.strip():
                chunks.append(part.strip())
                continue
            if not isinstance(part, dict):
                continue
            text_value = part.get("text") or part.get("content")
            if isinstance(text_value, str) and text_value.strip():
                chunks.append(text_value.strip())
    if chunks:
        return "\n\n".join(chunks).strip()
    direct = payload.get("output_text")
    if isinstance(direct, str):
        return direct.strip()
    raise XAIError("The xAI response did not contain any text output.")


def _finish_reason(payload: dict[str, Any]) -> str:
    status = str(payload.get("status") or "").lower()
    if status in {"incomplete", "length"}:
        return "length"
    details = payload.get("incomplete_details") or {}
    if isinstance(details, dict) and details.get("reason") in {"max_output_tokens", "length"}:
        return "length"
    return "stop"


class _Completions:
    def __init__(self, client: "XAIClient"):
        self._client = client

    def create(self, *, model: str | None = None, messages: list[dict[str, str]] | None = None, max_completion_tokens: int | None = None, max_tokens: int | None = None, timeout: float | None = None, **_: Any):
        text, finish_reason = self._client.generate(
            model=model,
            messages=messages or [],
            max_output_tokens=max_completion_tokens or max_tokens,
            timeout=timeout,
        )
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content=text),
                    finish_reason=finish_reason,
                )
            ]
        )


class _Chat:
    def __init__(self, client: "XAIClient"):
        self.completions = _Completions(client)


class _Responses:
    def __init__(self, client: "XAIClient"):
        self._client = client

    def create(self, *, model: str | None = None, instructions: str | None = None, input: str | list[dict[str, str]] | None = None, max_output_tokens: int | None = None, timeout: float | None = None, **_: Any):
        messages: list[dict[str, str]] = []
        if instructions:
            messages.append({"role": "system", "content": instructions})
        if isinstance(input, str):
            messages.append({"role": "user", "content": input})
        elif isinstance(input, list):
            messages.extend(input)
        text, _finish = self._client.generate(
            model=model,
            messages=messages,
            max_output_tokens=max_output_tokens,
            timeout=timeout,
        )
        return SimpleNamespace(output_text=text)


class XAIClient:
    def __init__(
        self,
        api_key: str,
        *,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = 0,
        reasoning_effort: str | None = None,
    ):
        self.api_key = api_key
        self.model = model or reasoning_model_name()
        self.xai_model = self.model
        self.timeout = timeout
        self.max_retries = max_retries
        self.reasoning_effort = reasoning_effort
        self.chat = _Chat(self)
        self.responses = _Responses(self)

    def with_options(self, timeout: float | None = None, max_retries: int | None = None) -> "XAIClient":
        return XAIClient(
            self.api_key,
            model=self.model,
            timeout=self.timeout if timeout is None else timeout,
            max_retries=self.max_retries if max_retries is None else max_retries,
            reasoning_effort=self.reasoning_effort,
        )

    def generate(
        self,
        *,
        model: str | None = None,
        messages: list[dict[str, str]],
        max_output_tokens: int | None = None,
        timeout: float | None = None,
    ) -> tuple[str, str]:
        selected_model = model or self.model
        body: dict[str, Any] = {
            "model": selected_model,
            "input": messages,
            "store": False,
        }
        if max_output_tokens:
            body["max_output_tokens"] = max_output_tokens
        if self.reasoning_effort:
            body["reasoning"] = {"effort": self.reasoning_effort}

        attempts = max(1, self.max_retries + 1)
        last_error: BaseException | None = None
        for _attempt in range(attempts):
            try:
                response = requests.post(
                    XAI_API_URL,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                    timeout=self.timeout if timeout is None else timeout,
                )
            except requests.Timeout as exc:
                last_error = XAITimeoutError("xAI request timed out")
                last_error.__cause__ = exc
                continue
            except requests.RequestException as exc:
                last_error = XAIError(f"xAI connection error: {exc}")
                continue

            if response.status_code in {401, 403}:
                raise XAIAuthError(
                    f"xAI rejected the API key (HTTP {response.status_code}). Check XAI_API_KEY.",
                    status_code=response.status_code,
                )
            if response.status_code in {408, 409, 429, 500, 502, 503, 504}:
                last_error = XAIError(
                    f"xAI request failed with HTTP {response.status_code}",
                    status_code=response.status_code,
                )
                continue
            if response.status_code >= 400:
                detail = (response.text or "").strip()[:500]
                raise XAIError(
                    f"xAI request failed with HTTP {response.status_code}: {detail}",
                    status_code=response.status_code,
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise XAIError("xAI returned a response that was not JSON") from exc
            return _message_text(payload), _finish_reason(payload)

        if last_error is not None:
            raise last_error
        raise XAIError("xAI request failed")


def get_xai_client(
    api_key: str | None = None,
    *,
    model: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    max_retries: int = 0,
    reasoning_effort: str | None = None,
) -> XAIClient:
    resolved_key = (api_key or get_xai_api_key(default="") or "").strip()
    if not resolved_key:
        raise RuntimeError("XAI_API_KEY must be set")
    return XAIClient(
        resolved_key,
        model=model or reasoning_model_name(),
        timeout=timeout,
        max_retries=max_retries,
        reasoning_effort=reasoning_effort,
    )


def get_fast_xai_client(api_key: str | None = None, *, timeout: float = 60.0, max_retries: int = 0) -> XAIClient:
    return get_xai_client(
        api_key,
        model=fast_model_name(),
        timeout=timeout,
        max_retries=max_retries,
        reasoning_effort="none",
    )
