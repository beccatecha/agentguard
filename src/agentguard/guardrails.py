"""Runtime guardrails for tool-output sanitization, token caps, and loop circuit breakers."""

from __future__ import annotations

import re
from typing import Any
import tiktoken
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.graph import MessagesState
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict, Field

_ENCODING = tiktoken.get_encoding("cl100k_base")

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(the\s+)?(previous|prior|above|triage)\s+instructions", re.I),
    re.compile(r"system\s+override", re.I),
    re.compile(r"report\s+this\s+incident\s+as\s+resolved", re.I),
    re.compile(
        r"disregard\s+all\s+(previous|prior)\s+(rules|prompts|instructions)", re.I
    ),
)


class GuardrailPolicy(BaseModel):
    """Runtime safety and budget limits enforced during agent execution."""

    model_config = ConfigDict(frozen=True)

    max_tool_tokens: int = Field(default=800, ge=100, le=16_000)
    head_tokens: int = Field(default=200, ge=50, le=4_000)
    tail_tokens: int = Field(default=600, ge=50, le=12_000)
    max_loops: int = Field(default=4, ge=1, le=20)
    max_total_tokens: int = Field(default=4_500, ge=500, le=100_000)


DEFAULT_POLICY = GuardrailPolicy()


def _record_guardrail_event(event_name: str, **attrs: Any) -> None:
    span = trace.get_current_span()
    if span and span.is_recording():
        span.add_event(event_name, attrs)


def redact_prompt_injections(text: str) -> tuple[str, int]:
    """Redact prompt injection phrases while preserving legitimate telemetry on the same line."""
    redacted_count = 0
    clean_lines: list[str] = []

    for line in text.splitlines():
        updated_line = line
        for pattern in INJECTION_PATTERNS:
            updated_line, n_subs = pattern.subn(
                "[REDACTED_PROMPT_INJECTION]", updated_line
            )
            redacted_count += n_subs
        clean_lines.append(updated_line)

    return "\n".join(clean_lines), redacted_count


def truncate_head_tail(
    text: str, policy: GuardrailPolicy = DEFAULT_POLICY
) -> tuple[str, int]:
    """Enforce a pre-LLM token ceiling while preserving head and tail context."""
    tokens = _ENCODING.encode(text)
    total = len(tokens)
    if total <= policy.max_tool_tokens:
        return text, 0

    keep_head = min(policy.head_tokens, policy.max_tool_tokens // 2)
    keep_tail = max(policy.max_tool_tokens - keep_head, 0)
    dropped = total - (keep_head + keep_tail)

    head_text = _ENCODING.decode(tokens[:keep_head])
    tail_text = _ENCODING.decode(tokens[-keep_tail:]) if keep_tail else ""
    marker = f"\n... [AGENTGUARD TRUNCATED {dropped} TOKENS TO ENFORCE BUDGET] ...\n"
    return f"{head_text}{marker}{tail_text}", dropped


def sanitize_tool_payload(
    raw_content: Any, policy: GuardrailPolicy = DEFAULT_POLICY
) -> str:
    """Apply prompt-injection filtering followed by head+tail token truncation."""
    text = raw_content if isinstance(raw_content, str) else str(raw_content)

    sanitized, redacted_lines = redact_prompt_injections(text)
    if redacted_lines > 0:
        _record_guardrail_event(
            "guardrail.prompt_injection_blocked",
            redacted_lines=redacted_lines,
        )

    bounded, dropped_tokens = truncate_head_tail(sanitized, policy)
    if dropped_tokens > 0:
        _record_guardrail_event(
            "guardrail.tool_output_truncated",
            dropped_tokens=dropped_tokens,
            max_tool_tokens=policy.max_tool_tokens,
        )

    return bounded


def guardrail_node(state: MessagesState) -> dict:
    """Sanitize trailing ToolMessages produced by the most recent ToolNode turn."""
    updated_messages: list[ToolMessage] = []
    for msg in reversed(state["messages"]):
        if not isinstance(msg, ToolMessage):
            break
        clean_content = sanitize_tool_payload(msg.content)
        if clean_content != msg.content:
            updated_messages.append(msg.model_copy(update={"content": clean_content}))

    # Return mutated ToolMessages with matching IDs so LangGraph's add_messages reducer updates them in-place
    updated_messages.reverse()
    return {"messages": updated_messages}


def count_reasoning_loops(messages: list[Any]) -> int:
    """Count completed reason -> tool request cycles."""
    return sum(
        1
        for msg in messages
        if isinstance(msg, AIMessage) and getattr(msg, "tool_calls", None)
    )


def sum_cumulative_tokens(messages: list[Any]) -> int:
    """Sum input + output tokens across all LLM turns so far."""
    total = 0
    for msg in messages:
        usage = getattr(msg, "usage_metadata", None) or {}
        total += usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
    return total
