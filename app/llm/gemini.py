"""Resilient Gemini REST client with structured JSON output and fallback."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiClientError(RuntimeError):
    """Raised when Gemini fails after retries and fallback."""


@dataclass
class LLMCallResult:
    """Wrapper holding parsed structured output and usage telemetry."""

    parsed: BaseModel
    prompt_tokens: int
    output_tokens: int
    latency_ms: int
    model_used: str


class GeminiClient:
    """Async/sync Gemini REST client with retries, backoff, and model fallback."""

    def __init__(self, settings: Settings | None = None, timeout: float = 60.0) -> None:
        self.settings = settings or get_settings()
        self.timeout = timeout

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float = 0.1,
    ) -> LLMCallResult:
        """Call Gemini generateContent and validate JSON into response_model."""
        if not self.settings.gemini_api_key:
            raise GeminiClientError("GEMINI_API_KEY is not configured.")

        models_to_try = [self.settings.gemini_model]
        if (
            self.settings.gemini_fallback_model
            and self.settings.gemini_fallback_model != self.settings.gemini_model
        ):
            models_to_try.append(self.settings.gemini_fallback_model)

        last_error: Exception | None = None
        for model in models_to_try:
            for attempt in range(3):
                try:
                    return self._call_model(
                        model=model,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        response_model=response_model,
                        temperature=temperature,
                    )
                except httpx.HTTPStatusError as exc:
                    last_error = exc
                    status = exc.response.status_code
                    if status in (429, 500, 502, 503, 504):
                        time.sleep(min(2**attempt, 4))
                        continue
                    break
                except (httpx.RequestError, json.JSONDecodeError, ValueError) as exc:
                    last_error = exc
                    time.sleep(min(2**attempt, 4))
                    continue

        raise GeminiClientError(f"Gemini request failed across models {models_to_try}: {last_error}")

    def _call_model(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        temperature: float,
    ) -> LLMCallResult:
        url = f"{GEMINI_API_BASE}/{model}:generateContent"
        schema_hint = json.dumps(response_model.model_json_schema(), indent=2)
        combined_system = (
            f"{system_prompt}\n\n"
            "You MUST return valid JSON matching this exact JSON Schema:\n"
            f"{schema_hint}"
        )

        payload = {
            "systemInstruction": {"parts": [{"text": combined_system}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }

        start = time.perf_counter()
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                url,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.settings.gemini_api_key,
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        latency_ms = int((time.perf_counter() - start) * 1000)
        candidates = data.get("candidates") or []
        if not candidates:
            raise ValueError(f"Empty candidates from Gemini: {data}")

        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "".join(p.get("text", "") for p in parts).strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").removeprefix("json").strip()

        parsed = response_model.model_validate_json(raw_text)
        usage = data.get("usageMetadata", {})
        return LLMCallResult(
            parsed=parsed,
            prompt_tokens=int(usage.get("promptTokenCount", 0)),
            output_tokens=int(usage.get("candidatesTokenCount", 0)),
            latency_ms=latency_ms,
            model_used=model,
        )
