"""Groq LLM provider abstraction (`openai/gpt-oss-20b`) with strict honesty and fallback support.

Never exposes API keys in logs, exceptions, or responses.
Never pretends a deterministic fallback is an LLM.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


@dataclass(frozen=True)
class LlmJsonResponse:
    ok: bool
    data: dict[str, Any] | None
    provider_label: str  # e.g. "groq:openai/gpt-oss-20b" or "deterministic_fallback"
    is_llm: bool
    error: str | None = None


def get_groq_config() -> tuple[str | None, str]:
    """Read Groq API key and model from environment variables."""
    api_key = (os.environ.get("GROQ_API_KEY") or "").strip() or None
    model = (os.environ.get("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL
    return api_key, model


def is_groq_configured() -> bool:
    """Return True if GROQ_API_KEY is configured in the environment."""
    key, _ = get_groq_config()
    return bool(key)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse JSON from an LLM response, gracefully stripping markdown code fences if present."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        first_brace = cleaned.find("{")
        last_brace = cleaned.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            cleaned = cleaned[first_brace : last_brace + 1]
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object from LLM response.")
    return parsed


class GroqProvider:
    """Minimal HTTP client for Groq OpenAI-compatible chat completions (`openai/gpt-oss-20b`)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
        session: requests.Session | None = None,
    ) -> None:
        env_key, env_model = get_groq_config()
        self._api_key = (api_key if api_key is not None else env_key) or None
        self.model = (model if model is not None else env_model) or DEFAULT_GROQ_MODEL
        self.timeout = timeout
        self._session = session or requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self._api_key)

    @property
    def provider_label(self) -> str:
        return f"groq:{self.model}"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> LlmJsonResponse:
        """Call Groq chat completions requesting structured JSON output."""
        if not self._api_key:
            return LlmJsonResponse(
                ok=False,
                data=None,
                provider_label="deterministic_fallback",
                is_llm=False,
                error="GROQ_API_KEY is not configured.",
            )

        is_gpt_oss = "gpt-oss" in self.model.lower()
        effective_max_tokens = max(max_tokens, 6144) if is_gpt_oss else max_tokens

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_completion_tokens": effective_max_tokens,
            "response_format": {"type": "json_object"},
        }
        if is_gpt_oss:
            # GPT-OSS is a reasoning model whose internal reasoning tokens share the
            # completion budget; keep reasoning_effort low so JSON output is never starved.
            payload["reasoning_effort"] = "low"

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            resp = self._session.post(
                GROQ_API_URL,
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )
            # If Groq's strict JSON validator rejects with HTTP 400 json_validate_failed,
            # retry once without response_format and rely on _extract_json_object + Pydantic.
            if resp.status_code == 400 and "json_validate_failed" in (resp.text or ""):
                retry_payload = {k: v for k, v in payload.items() if k != "response_format"}
                resp = self._session.post(
                    GROQ_API_URL,
                    headers=headers,
                    json=retry_payload,
                    timeout=self.timeout,
                )

            if resp.status_code != 200:
                # Never echo headers or API keys in error messages
                return LlmJsonResponse(
                    ok=False,
                    data=None,
                    provider_label="deterministic_fallback",
                    is_llm=False,
                    error=f"Groq API returned HTTP {resp.status_code}.",
                )
            body = resp.json()
            content = body["choices"][0]["message"]["content"]
            parsed = _extract_json_object(content)
            return LlmJsonResponse(
                ok=True,
                data=parsed,
                provider_label=self.provider_label,
                is_llm=True,
            )
        except (requests.RequestException, KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
            return LlmJsonResponse(
                ok=False,
                data=None,
                provider_label="deterministic_fallback",
                is_llm=False,
                error=f"Groq structured JSON request failed ({type(exc).__name__}).",
            )
