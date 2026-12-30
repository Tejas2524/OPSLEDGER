"""OpenAI-compatible chat client: Gemini first, Groq as fallback.

Used only for wording and tool choice. Rules, amounts and safety do not depend on it.
"""
from __future__ import annotations

import time

import httpx

from app import config

_last_call_at = 0.0


def providers() -> list[dict]:
    """Configured providers, primary first. Empty when no key is set."""
    out: list[dict] = []
    gemini_key = config.env("GEMINI_API_KEY")
    if gemini_key:
        out.append(
            {
                "name": "gemini",
                "key": gemini_key,
                "base_url": config.env("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/").rstrip("/"),
                "model": config.env("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            }
        )
    groq_key = config.env("GROQ_API_KEY")
    if groq_key:
        out.append(
            {
                "name": "groq",
                "key": groq_key,
                "base_url": config.env("GROQ_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
                "model": config.env("GROQ_MODEL", "llama-3.3-70b-versatile"),
            }
        )
    return out


def is_configured() -> bool:
    """True when at least one provider has a key."""
    return bool(providers())


def _pace() -> None:
    """Keep a minimum gap between requests to protect free-tier limits."""
    global _last_call_at
    gap = config.env_float("LLM_MIN_INTERVAL_SECONDS", 2.0)
    wait = gap - (time.monotonic() - _last_call_at)
    if wait > 0:
        time.sleep(wait)
    _last_call_at = time.monotonic()


def chat(messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 350) -> tuple[dict | None, str]:
    """Ask the first working provider. Returns (assistant message, provider name).

    Returns (None, note) when every provider fails or none is configured.
    """
    timeout = config.env_float("LLM_TIMEOUT_SECONDS", 20.0)
    notes: list[str] = []
    for provider in providers():
        body: dict = {
            "model": provider["model"],
            "messages": messages,
            "temperature": 0.1,
            "max_tokens": max_tokens,
        }
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        for attempt in range(2):
            _pace()
            try:
                response = httpx.post(
                    provider["base_url"] + "/chat/completions",
                    headers={
                        "Authorization": f"Bearer {provider['key']}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                    timeout=timeout,
                )
            except httpx.HTTPError as exc:
                notes.append(f"{provider['name']}: network error {type(exc).__name__}")
                break
            if response.status_code == 200:
                try:
                    payload = response.json()
                except ValueError:
                    notes.append(f"{provider['name']}: response was not JSON")
                    break
                choices = payload.get("choices") or []
                message = choices[0].get("message") if choices else None
                if isinstance(message, dict):
                    return message, provider["name"]
                notes.append(f"{provider['name']}: empty response")
                break
            if response.status_code == 429 or response.status_code >= 500:
                notes.append(f"{provider['name']}: HTTP {response.status_code}")
                if attempt == 0:
                    retry_after = response.headers.get("Retry-After", "")
                    try:
                        wait = min(max(float(retry_after), 0.0), 10.0)
                    except ValueError:
                        wait = 1.5
                    time.sleep(max(wait, 1.0))
                    continue
                break
            notes.append(f"{provider['name']}: HTTP {response.status_code}")
            break
    return None, "; ".join(notes) or "no provider configured"
