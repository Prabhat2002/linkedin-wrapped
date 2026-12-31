"""Minimal OpenAI-compatible chat client (Groq by default).

The API key is passed in explicitly, never logged, and never part of error text.
The LLM is used only for narrative/interpretation; all numbers come from code.
"""
from __future__ import annotations

import json
import re

import requests

from config.settings import Settings
from utils.privacy import get_logger

log = get_logger()


class LLMError(Exception):
    """Failure talking to the LLM provider (message is safe to display)."""


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 45, http=requests):
        self.base_url, self.model, self.timeout, self._http = base_url.rstrip("/"), model, timeout, http
        self._key = api_key

    @classmethod
    def from_settings(cls, s: Settings, http=requests) -> "LLMClient | None":
        if not s.llm_configured:
            return None
        return cls(s.llm_base_url, s.llm_api_key, s.llm_model, s.llm_timeout, http)

    def __repr__(self) -> str:
        return f"LLMClient(base_url={self.base_url!r}, model={self.model!r})"

    def chat_json(self, system: str, user: str, max_tokens: int = 4096, attempts: int = 2) -> dict:
        """Ask for a JSON object. Retries once on a provider-side JSON failure (HTTP 400)."""
        last: LLMError | None = None
        for _ in range(max(1, attempts)):
            try:
                return self._chat_json_once(system, user, max_tokens)
            except LLMError as exc:
                last = exc
                if "HTTP 400" not in str(exc) and "JSON" not in str(exc):
                    break  # network / auth / quota errors will not improve on retry
        assert last is not None
        raise last

    def _chat_json_once(self, system: str, user: str, max_tokens: int) -> dict:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0.2,
            # Reasoning models (e.g. gpt-oss) spend part of this budget on hidden reasoning;
            # too small a budget truncates the JSON answer.
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if "gpt-oss" in self.model.lower():
            payload["reasoning_effort"] = "low"
        try:
            resp = self._http.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"},
                json=payload, timeout=self.timeout,
            )
        except requests.RequestException as exc:
            log.warning("LLM network error: %s", type(exc).__name__)
            raise LLMError("The AI provider could not be reached.") from exc
        if resp.status_code != 200:
            log.warning("LLM HTTP %s", resp.status_code)
            detail = ""
            try:  # provider error text describes the request, never contains our key
                detail = str((resp.json().get("error") or {}).get("message", ""))[:160]
            except Exception:  # noqa: BLE001
                pass
            raise LLMError(f"The AI provider returned HTTP {resp.status_code}" + (f": {detail}" if detail else "."))
        try:
            content = resp.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError("Unexpected response from the AI provider.") from exc
        return _parse_json(content)


def _parse_json(text: str) -> dict:
    try:
        obj = json.loads(text)
    except ValueError:
        mo = re.search(r"\{.*\}", text or "", re.S)
        if not mo:
            raise LLMError("The AI provider did not return JSON.") from None
        try:
            obj = json.loads(mo.group(0))
        except ValueError as exc:
            raise LLMError("The AI provider returned malformed JSON.") from exc
    if not isinstance(obj, dict):
        raise LLMError("The AI provider returned an unexpected JSON shape.")
    return obj
