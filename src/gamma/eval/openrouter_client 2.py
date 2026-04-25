from __future__ import annotations

import asyncio
import os
import random
from dataclasses import dataclass
from typing import Any

import httpx


OPENROUTER_BASE = "https://openrouter.ai/api/v1"


class OpenRouterError(Exception):
    pass


class RateLimitError(OpenRouterError):
    pass


@dataclass
class ChatResult:
    content: str
    tokens_in: int
    tokens_out: int
    model: str
    cost_usd: float = 0.0
    raw: dict[str, Any] | None = None


@dataclass
class ModelInfo:
    id: str
    context_length: int
    prompt_price_per_token: float


class OpenRouterClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        max_retries: int = 3,
        base_backoff_ms: int = 250,
        timeout_s: float = 30.0,
    ):
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        if not self.api_key:
            raise OpenRouterError("OPENROUTER_API_KEY missing")
        self.max_retries = max_retries
        self.base_backoff_ms = base_backoff_ms
        self.timeout_s = timeout_s

    async def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> ChatResult:
        url = f"{OPENROUTER_BASE}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }

        async with httpx.AsyncClient(timeout=self.timeout_s) as http:
            for attempt in range(self.max_retries + 1):
                resp = await http.post(url, headers=headers, json=payload)
                if resp.status_code == 429:
                    if attempt == self.max_retries:
                        raise RateLimitError(f"429 after {self.max_retries} retries")
                    backoff = (self.base_backoff_ms / 1000) * (2 ** attempt) + random.random() * 0.05
                    await asyncio.sleep(backoff)
                    continue
                if resp.status_code >= 400:
                    raise OpenRouterError(f"HTTP {resp.status_code}: {resp.text}")
                data = resp.json()
                usage = data.get("usage", {})
                return ChatResult(
                    content=data["choices"][0]["message"]["content"],
                    tokens_in=usage.get("prompt_tokens", 0),
                    tokens_out=usage.get("completion_tokens", 0),
                    model=model,
                    raw=data,
                )
        raise OpenRouterError("unreachable")

    async def list_models(self) -> list[ModelInfo]:
        url = f"{OPENROUTER_BASE}/models"
        async with httpx.AsyncClient(timeout=self.timeout_s) as http:
            resp = await http.get(url, headers={"Authorization": f"Bearer {self.api_key}"})
            resp.raise_for_status()
            data = resp.json()
        return [
            ModelInfo(
                id=m["id"],
                context_length=m.get("context_length", 0),
                prompt_price_per_token=float(m.get("pricing", {}).get("prompt", "0") or 0),
            )
            for m in data.get("data", [])
        ]
