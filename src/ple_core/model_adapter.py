"""Single-model gateway adapter for PLE-Core.

Reads `MODEL_NAME`, `OPENAI_BASE_URL`, and `OPENAI_API_KEY` from the evaluator
environment (`docs/models.md`). Supports user-configurable `thinking_level`
(`low`, `medium`, `high`, `xhigh`) for Gemini 4 Neon/Hydrogen with silent
fallback if an endpoint rejects `xhigh` or `reasoning_effort`, plus
model-agnostic prompt formatting (including Claude ephemeral cache breakpoints).
"""

from __future__ import annotations

import asyncio
import dataclasses
import os
import random
import re
from typing import Any

import openai

VALID_THINKING_LEVELS: tuple[str, ...] = ("low", "medium", "high", "xhigh")
RETRY_WAITS: tuple[int, ...] = (2, 4, 8, 16, 32, 60)
TRANSIENT_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
CONTEXT_FULL_RE = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
CACHE_MARKER = {"type": "ephemeral"}


@dataclasses.dataclass
class ModelResponse:
    """Normalized response from a single chat completion call."""

    content: str
    tool_calls: list[dict[str, Any]]
    finish_reason: str | None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    thinking_level_used: str | None = None
    raw_message: dict[str, Any] = dataclasses.field(default_factory=dict)


def format_messages_for_model(
    messages: list[dict[str, Any]], model_name: str
) -> list[dict[str, Any]]:
    """Applies model-agnostic formatting (e.g., Claude prompt cache markers)."""
    if "claude" not in model_name.lower() or not messages:
        return messages
    out = list(messages)
    for idx in {0, len(out) - 1}:
        content = out[idx].get("content")
        if isinstance(content, str) and content:
            out[idx] = {
                **out[idx],
                "content": [
                    {"type": "text", "text": content, "cache_control": CACHE_MARKER}
                ],
            }
    return out


class ModelAdapter:
    """Single-model OpenAI-compatible gateway client with thinking-level modulation."""

    def __init__(
        self,
        model_name: str | None = None,
        max_output_tokens: int | None = None,
        timeout: float = 1800.0,
        client: openai.AsyncOpenAI | None = None,
    ) -> None:
        self.model_name = model_name or os.environ.get("MODEL_NAME", "gemini-4-neon")
        self.max_output_tokens = max_output_tokens or int(
            os.environ.get("MAX_OUTPUT_TOKENS", "32000")
        )
        self.default_thinking_level = os.environ.get(
            "DEFAULT_THINKING_LEVEL", "medium"
        ).lower()
        if self.default_thinking_level not in VALID_THINKING_LEVELS:
            self.default_thinking_level = "medium"
        self._client = client
        self._timeout = timeout
        self._reasoning_supported: bool = True
        self._xhigh_supported: bool = True

    @property
    def client(self) -> openai.AsyncOpenAI:
        if self._client is None:
            self._client = openai.AsyncOpenAI(max_retries=5, timeout=self._timeout)
        return self._client

    def _normalize_thinking_level(self, level: str | None) -> str | None:
        if not self._reasoning_supported:
            return None
        chosen = (level or self.default_thinking_level).lower()
        if chosen not in VALID_THINKING_LEVELS:
            chosen = self.default_thinking_level
        if chosen == "xhigh" and not self._xhigh_supported:
            return "high"
        return chosen

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        thinking_level: str | None = None,
        max_tokens: int | None = None,
    ) -> ModelResponse:
        """Calls the single declared model with silent thinking-level fallback."""
        formatted = format_messages_for_model(messages, self.model_name)
        effort = self._normalize_thinking_level(thinking_level)
        tokens_limit = max_tokens if max_tokens is not None else self.max_output_tokens

        for attempt in range(len(RETRY_WAITS) + 1):
            kwargs: dict[str, Any] = {
                "model": self.model_name,
                "messages": formatted,
                "max_tokens": tokens_limit,
            }
            if tools:
                kwargs["tools"] = tools
            if effort is not None:
                kwargs["reasoning_effort"] = effort

            try:
                resp = await self.client.chat.completions.create(**kwargs)
                return self._parse_response(resp, effort)
            except openai.BadRequestError as exc:
                err_text = str(exc)
                if CONTEXT_FULL_RE.search(err_text):
                    raise
                # Silent fallback if gateway rejects xhigh or reasoning_effort
                if effort == "xhigh":
                    self._xhigh_supported = False
                    effort = "high"
                    continue
                if effort is not None:
                    self._reasoning_supported = False
                    effort = None
                    continue
                raise
            except (
                openai.RateLimitError,
                openai.APIConnectionError,
                openai.APITimeoutError,
                openai.InternalServerError,
            ):
                if attempt >= len(RETRY_WAITS):
                    raise
                delay = RETRY_WAITS[attempt] + random.uniform(0.0, 1.0)
                await asyncio.sleep(delay)
            except openai.APIStatusError as exc:
                if (
                    getattr(exc, "status_code", None) in TRANSIENT_STATUS_CODES
                    and attempt < len(RETRY_WAITS)
                ):
                    delay = RETRY_WAITS[attempt] + random.uniform(0.0, 1.0)
                    await asyncio.sleep(delay)
                    continue
                raise

        raise RuntimeError("Unreachable retry loop exit in ModelAdapter.complete")

    @staticmethod
    def _parse_response(resp: Any, effort_used: str | None) -> ModelResponse:
        choice = resp.choices[0]
        msg = choice.message
        content = msg.content or ""
        tool_calls: list[dict[str, Any]] = []
        if getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                tool_calls.append(
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                )
        usage = getattr(resp, "usage", None)
        prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage, "completion_tokens", 0) or 0
        raw_message: dict[str, Any] = {"role": "assistant", "content": content}
        if tool_calls:
            raw_message["tool_calls"] = tool_calls
        return ModelResponse(
            content=content,
            tool_calls=tool_calls,
            finish_reason=getattr(choice, "finish_reason", None),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            thinking_level_used=effort_used,
            raw_message=raw_message,
        )
