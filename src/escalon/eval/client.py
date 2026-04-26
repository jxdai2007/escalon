"""Shared OpenAI-compatible client wrapper.

DESIGN §5.3: "All routed through an OpenAI-compatible client interface — one
wrapper class, swap `base_url` + `model`."

Providers:
- anthropic: native Anthropic SDK (Opus meta-selector, Sonnet blocks)
- openrouter: OpenAI SDK with OpenRouter base URL (Sonnet, Deepseek, GPT-4.1-mini judges)
- gemini: OpenAI SDK with Google's OpenAI-compatible endpoint (Gemini 2.5 Flash judge)
- openai: OpenAI SDK direct (optional fallback)

The wrapper normalizes to chat-completions semantics. Anthropic branch translates.
Layer 7 additions: concurrency semaphore, exponential-backoff retry, CostMeter integration,
and configurable timeout. Spec §2, §6.
"""

from __future__ import annotations

import asyncio
import os
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from openai import AsyncOpenAI

if TYPE_CHECKING:
    from ..loop.cost_meter import CostMeter

Provider = Literal["anthropic", "openrouter", "gemini", "openai"]


@dataclass
class ToolCall:
    """A single tool call requested by the model."""

    id: str
    name: str
    arguments: dict


@dataclass
class ToolCallResult:
    """Result of a tool-calling chat completion: either text content or tool calls.

    `content` is None when the model emitted tool calls (and vice versa).
    """

    content: str | None
    tool_calls: list[ToolCall]
    tokens_in: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0


def _extract_reasoning_tokens(usage: Any) -> int:
    """Extract provider-specific reasoning/thinking tokens from a usage object.

    Handles:
    - OpenAI o1: usage.completion_tokens_details.reasoning_tokens
    - Gemini 2.5: usage.thoughts_token_count
    - Anthropic: not yet surfaced → returns 0
    """
    if usage is None:
        return 0
    # Gemini 2.5 Flash thinking
    thoughts = getattr(usage, "thoughts_token_count", None)
    if thoughts is not None:
        return int(thoughts)
    # OpenAI o1-style
    details = getattr(usage, "completion_tokens_details", None)
    if details is not None:
        rt = getattr(details, "reasoning_tokens", None)
        if rt is not None:
            return int(rt)
    return 0


_ANTHROPIC_BASE = "https://api.anthropic.com/v1"
_OPENROUTER_BASE = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"
_OPENAI_BASE = "https://api.openai.com/v1"


@dataclass(frozen=True)
class ModelSpec:
    """(provider, model_id) pair. Use ModelSpec.parse("openrouter/anthropic/claude-sonnet-4-5")."""

    provider: Provider
    model: str

    @classmethod
    def parse(cls, spec: str) -> ModelSpec:
        """Parse a 'provider/model' string.

        Examples:
            "anthropic/claude-opus-4-7" -> ModelSpec("anthropic", "claude-opus-4-7")
            "openrouter/google/gemini-2.5-flash" -> ModelSpec("openrouter", "google/gemini-2.5-flash")
            "gemini/gemini-2.5-flash" -> ModelSpec("gemini", "gemini-2.5-flash")
        """
        provider, _, model = spec.partition("/")
        if provider not in ("anthropic", "openrouter", "gemini", "openai"):
            raise ValueError(
                f"unknown provider '{provider}' in '{spec}' — "
                "expected anthropic/openrouter/gemini/openai"
            )
        if not model:
            raise ValueError(f"missing model id in '{spec}'")
        return cls(provider=provider, model=model)  # type: ignore[arg-type]


def _api_key_for(provider: Provider) -> str:
    env = {
        "anthropic": "ANTHROPIC_API_KEY",
        "openrouter": "OPENROUTER_API_KEY",
        "gemini": "GOOGLE_API_KEY",
        "openai": "OPENAI_API_KEY",
    }[provider]
    key = os.getenv(env)
    if not key:
        raise RuntimeError(f"{env} not set — required for provider '{provider}'")
    return key


def _base_url_for(provider: Provider) -> str:
    return {
        "anthropic": _ANTHROPIC_BASE,
        "openrouter": _OPENROUTER_BASE,
        "gemini": _GEMINI_BASE,
        "openai": _OPENAI_BASE,
    }[provider]


class LLMClient:
    """Unified async chat client across Anthropic / OpenRouter / Gemini / OpenAI.

    Caches one AsyncOpenAI (or Anthropic) instance per provider per process.
    Layer 7: concurrency semaphore (ESCALON_LLM_CONCURRENCY), exponential-backoff
    retry (ESCALON_LLM_RETRY_MAX), CostMeter integration, and timeout
    (ESCALON_LLM_TIMEOUT_SEC).
    """

    _pool: dict[Provider, Any] = {}

    def __init__(
        self,
        cost_meter: CostMeter | None = None,
        max_concurrency: int | None = None,
    ) -> None:
        if cost_meter is None:
            from ..loop.cost_meter import CostMeter as _CostMeter

            cost_meter = _CostMeter()
        self._cost_meter = cost_meter
        conc = max_concurrency or int(os.environ.get("ESCALON_LLM_CONCURRENCY", "10"))
        self._sem = asyncio.Semaphore(conc)
        self._retry_max = int(os.environ.get("ESCALON_LLM_RETRY_MAX", "3"))
        self._timeout = float(os.environ.get("ESCALON_LLM_TIMEOUT_SEC", "60"))
        # Subclasses or tests can override to add more exception types.
        self._rate_limit_exc_types: tuple[type[Exception], ...] = ()
        # Stash metadata from the most recent call; note: not concurrency-safe.
        self._last_call_meta: dict[str, int] = {}

    @classmethod
    def _openai_client(cls, provider: Provider) -> AsyncOpenAI:
        if provider not in cls._pool:
            cls._pool[provider] = AsyncOpenAI(
                api_key=_api_key_for(provider),
                base_url=_base_url_for(provider),
            )
        return cls._pool[provider]

    @classmethod
    def _anthropic_client(cls) -> Any:
        if "anthropic" not in cls._pool:
            from anthropic import AsyncAnthropic

            cls._pool["anthropic"] = AsyncAnthropic(api_key=_api_key_for("anthropic"))
        return cls._pool["anthropic"]

    async def complete(
        self,
        model: ModelSpec | str,
        messages: list[dict[str, str]],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        system: str | None = None,
    ) -> str:
        """Return assistant text with concurrency limiting, retry, and cost tracking.

        `messages` uses OpenAI chat format. `model` accepts 'provider/model' strings
        or a ModelSpec instance (backward-compatible with the old `spec` parameter).
        """
        async with self._sem:
            for attempt in range(self._retry_max):
                try:
                    t0 = time.perf_counter()
                    resp = await self._raw_call(
                        model,
                        messages,
                        timeout=self._timeout,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        system=system,
                    )
                    latency_ms = int((time.perf_counter() - t0) * 1000)
                    # Extract token counts — try Anthropic-style then OpenAI-style.
                    u = getattr(resp, "usage", None)
                    tokens_in = 0
                    tokens_out = 0
                    if u is not None:
                        tokens_in = (
                            getattr(u, "input_tokens", None)
                            or getattr(u, "prompt_tokens", 0)
                            or 0
                        )
                        tokens_out = (
                            getattr(u, "output_tokens", None)
                            or getattr(u, "completion_tokens", 0)
                            or 0
                        )
                    reasoning_tokens = _extract_reasoning_tokens(u)
                    self._last_call_meta = {
                        "latency_ms": latency_ms,
                        "reasoning_tokens": reasoning_tokens,
                    }
                    self._cost_meter.record(
                        provider=str(model),
                        tokens_in=int(tokens_in),
                        tokens_out=int(tokens_out),
                    )
                    # Extract text from raw response.
                    return self._extract_text(resp)
                except self._rate_limit_exc_types:
                    if attempt == self._retry_max - 1:
                        raise
                    await asyncio.sleep(2**attempt)
        # Should be unreachable; satisfy type-checker.
        raise RuntimeError("complete() exhausted retry loop without returning")  # pragma: no cover

    async def complete_with_tools(
        self,
        model: ModelSpec | str,
        messages: list[dict],
        *,
        tools: list[dict],
        tool_choice: str | dict = "auto",
        max_tokens: int = 4000,
        temperature: float = 0.0,
        system: str | None = None,
    ) -> ToolCallResult:
        """Tool-using chat completion. Returns either content text OR tool_calls.

        OpenAI/OpenRouter tool-calling spec. Reasoning_effort=high is auto-applied
        for gpt-5* models per the existing _openai_raw wiring.
        Anthropic provider is not supported — raise NotImplementedError.
        """
        import json as _json

        m = model if isinstance(model, ModelSpec) else ModelSpec.parse(model)
        if m.provider == "anthropic":
            raise NotImplementedError(
                "complete_with_tools requires an OpenAI-compatible provider "
                "(openrouter/openai/gemini); anthropic is not supported"
            )

        # Build gpt-5 reasoning extra_body here so it travels through _raw_call.
        gpt5_extra_body: dict | None = None
        _m = model if isinstance(model, ModelSpec) else ModelSpec.parse(model)
        if "gpt-5" in _m.model:
            gpt5_extra_body = {"reasoning": {"effort": "high"}}

        async with self._sem:
            for attempt in range(self._retry_max):
                try:
                    resp = await self._raw_call(
                        model,
                        messages,
                        timeout=self._timeout,
                        max_tokens=max_tokens,
                        temperature=temperature,
                        system=system,
                        tools=tools,
                        tool_choice=tool_choice,
                        extra_body=gpt5_extra_body,
                    )

                    msg = resp.choices[0].message
                    raw_calls = getattr(msg, "tool_calls", None) or []
                    parsed_calls: list[ToolCall] = []
                    for tc in raw_calls:
                        try:
                            args = (
                                _json.loads(tc.function.arguments)
                                if tc.function.arguments
                                else {}
                            )
                        except Exception:
                            args = {}
                        parsed_calls.append(
                            ToolCall(id=tc.id, name=tc.function.name, arguments=args)
                        )

                    u = getattr(resp, "usage", None)
                    tokens_in = getattr(u, "prompt_tokens", 0) if u else 0
                    tokens_out = getattr(u, "completion_tokens", 0) if u else 0
                    reasoning_tokens = _extract_reasoning_tokens(u)

                    self._cost_meter.record(
                        provider=str(model),
                        tokens_in=int(tokens_in),
                        tokens_out=int(tokens_out),
                    )

                    return ToolCallResult(
                        content=msg.content,
                        tool_calls=parsed_calls,
                        tokens_in=int(tokens_in),
                        tokens_out=int(tokens_out),
                        reasoning_tokens=reasoning_tokens,
                    )
                except self._rate_limit_exc_types:
                    if attempt == self._retry_max - 1:
                        raise
                    await asyncio.sleep(2**attempt)
        raise RuntimeError(  # pragma: no cover
            "complete_with_tools() exhausted retries without returning"
        )

    def _extract_text(self, resp: Any) -> str:
        """Extract text string from a raw provider response."""
        # Anthropic SDK: resp.content is list of ContentBlock
        content = getattr(resp, "content", None)
        if content is not None and not isinstance(content, str):
            # Anthropic-style list of blocks
            try:
                return content[0].text
            except (IndexError, AttributeError):
                pass
        # OpenAI-style: resp.choices[0].message.content
        choices = getattr(resp, "choices", None)
        if choices is not None:
            try:
                return choices[0].message.content or ""
            except (IndexError, AttributeError):
                pass
        # Fallback: if resp.content is already a string
        if isinstance(content, str):
            return content
        return ""

    async def _raw_call(
        self,
        model: ModelSpec | str,
        messages: list[dict[str, str]],
        *,
        timeout: float,
        max_tokens: int = 1024,
        temperature: float = 0.0,
        system: str | None = None,
        **extra: Any,
    ) -> Any:
        """Execute the raw HTTP call and return the provider response object."""
        m = model if isinstance(model, ModelSpec) else ModelSpec.parse(model)
        if m.provider == "anthropic":
            if extra.get("tools"):
                raise NotImplementedError(
                    "complete_with_tools requires an OpenAI-compatible provider "
                    "(openrouter/openai/gemini); anthropic is not supported"
                )
            return await self._anthropic_raw(m.model, messages, max_tokens, temperature, system, timeout)
        return await self._openai_raw(m, messages, max_tokens, temperature, system, timeout, **extra)

    async def _anthropic_raw(
        self,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
        system: str | None,
        timeout: float,
    ) -> Any:
        """Raw Anthropic SDK call — returns the messages.create response."""
        client = self._anthropic_client()
        anth_messages = [m for m in messages if m.get("role") != "system"]
        sys_msgs = [m["content"] for m in messages if m.get("role") == "system"]
        sys_prompt = system or ("\n\n".join(sys_msgs) if sys_msgs else None)
        return await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            messages=anth_messages,
            **({"system": sys_prompt} if sys_prompt else {}),
        )

    async def _openai_raw(
        self,
        spec: ModelSpec,
        messages: list[dict[str, str]],
        max_tokens: int,
        temperature: float,
        system: str | None,
        timeout: float,
        *,
        tools: list[dict] | None = None,
        tool_choice: str | dict | None = None,
        extra_body: dict | None = None,
    ) -> Any:
        """Raw OpenAI-compatible SDK call — returns the chat.completions.create response."""
        client = self._openai_client(spec.provider)
        msgs = list(messages)
        if system:
            msgs = [{"role": "system", "content": system}, *msgs]
        kwargs: dict[str, Any] = {
            "model": spec.model,
            "messages": msgs,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        # Tier A orchestration: GPT-5+ models get reasoning_effort=high via OpenRouter.
        # spec.model is e.g. "openai/gpt-5.5" when provider="openrouter".
        # Caller-supplied extra_body takes precedence; fall back to the gpt-5 default.
        if extra_body is not None:
            kwargs["extra_body"] = extra_body
        elif "gpt-5" in spec.model:
            kwargs["extra_body"] = {"reasoning": {"effort": "high"}}
        if tools is not None:
            kwargs["tools"] = tools
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
        return await client.chat.completions.create(**kwargs)  # type: ignore[arg-type]
